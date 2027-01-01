#include "LinuxDesktop.h"

#include <QDBusConnection>
#include <QDBusError>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QDBusPendingCallWatcher>
#include <QDBusReply>
#include <QDBusUnixFileDescriptor>
#include <QDBusVariant>
#include <QDebug>
#include <QDesktopServices>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QGuiApplication>
#include <QMutex>
#include <QRegularExpression>
#include <QSet>
#include <QStringList>
#include <QStyleHints>
#include <QThread>
#include <QTimer>
#include <QUrl>
#include <QVariantMap>
#include <QWindow>
#include <algorithm>
#include <dirent.h>
#include <functional>
#include <memory>
#include <utility>

#if defined(__linux__)
#include <sys/xattr.h>
#endif

// 창을 앞으로 낼 허락(아래 withToken)은 Qt 의 비공개 머리말에 있다 — CMake 가 Qt6::GuiPrivate 를 이어 주면 쓰고, 없으면 허락 없이 부른다.
#if defined(__linux__) && __has_include(<QtGui/qpa/qplatformwindow_p.h>)
#include <QtGui/qpa/qplatformwindow.h>
#include <QtGui/qpa/qplatformwindow_p.h>
#if QT_CONFIG(wayland)
#define HX_ACTIVATION_TOKEN 1
#endif
#endif

namespace {

const QString kAppId = QStringLiteral("com.hanishiki.app");   // 데스크톱 파일 · 아이콘 · Wayland app_id 와 같은 이름

QDBusMessage method(const char *service, const char *path, const char *iface, const char *name)
{
    return QDBusMessage::createMethodCall(QString::fromLatin1(service), QString::fromLatin1(path),
                                          QString::fromLatin1(iface), QString::fromLatin1(name));
}

bool onGuiThread() { return qApp && QThread::currentThread() == qApp->thread(); }

// 창 · 데스크톱을 부르는 일은 본 스레드에서 — 이미 본 스레드면 그 자리에서
void inGui(std::function<void()> f)
{
    if (onGuiThread()) f();
    else if (qApp) QMetaObject::invokeMethod(qApp, std::move(f), Qt::QueuedConnection);
}

QString expandHome(const QString &path)
{
    if (path == QLatin1String("~")) return QDir::homePath();
    return path.startsWith(QLatin1String("~/")) ? QDir::homePath() + path.mid(1) : path;
}

// ★ Wayland 에서는 다른 앱의 창이 스스로 앞으로 나오지 못한다 — 방금 누른 우리 창이 표(activation token)를 받아 건네야 한다.
//   표가 없으면 이미 떠 있는 파일 창은 뒤에 남고 '준비되었습니다' 알림만 뜬다. 여는 일(QDesktopServices)은 Qt 가 알아서 건네지만
//   파일 관리자에게 '이 파일을 골라 보여 달라' 는 부탁은 우리가 직접 하므로 여기서 받는다.
using UseToken = std::function<void(const QString &)>;
void withToken(UseToken use)
{
#ifdef HX_ACTIVATION_TOKEN
    if (QWindow *w = QGuiApplication::focusWindow()) {
        using Wl = QNativeInterface::Private::QWaylandWindow;
        auto *win = dynamic_cast<Wl *>(w->handle());
        auto *app = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
        if (win && app) {
            auto rest = std::make_shared<UseToken>(std::move(use));
            auto once = [rest](const QString &token) {      // 표가 와도, 안 와서 시간이 차도 한 번만
                if (!*rest) return;
                UseToken f;
                f.swap(*rest);
                f(token);
            };
            QObject::connect(win, &Wl::xdgActivationTokenCreated, qApp, once, Qt::SingleShotConnection);
            win->requestXdgActivationToken(app->lastInputSerial());
            QTimer::singleShot(700, qApp, [once]() { once(QString()); });
            return;
        }
    }
#endif
    use(QString());
}

// /proc/self/mountinfo 는 빈칸 · 탭 · 줄바꿈 · 역슬래시를 \040 처럼 적는다
QString unescapeMount(const QByteArray &f)
{
    QByteArray out;
    out.reserve(f.size());
    for (qsizetype i = 0; i < f.size(); ++i) {
        if (f.at(i) == '\\' && i + 3 < f.size()) {
            bool ok = false;
            const int c = f.mid(i + 1, 3).toInt(&ok, 8);
            if (ok) { out += char(c); i += 3; continue; }
        }
        out += f.at(i);
    }
    return QFile::decodeName(out);
}

bool networkType(const QString &type, const QString &from)
{
    static const QSet<QString> kinds{
        QStringLiteral("cifs"), QStringLiteral("smb3"), QStringLiteral("nfs"), QStringLiteral("nfs4"), QStringLiteral("davfs"),
        QStringLiteral("9p"), QStringLiteral("ceph"), QStringLiteral("glusterfs"), QStringLiteral("fuse.glusterfs"), QStringLiteral("afs"),
        QStringLiteral("fuse.sshfs"), QStringLiteral("fuse.rclone"), QStringLiteral("fuse.davfs2"), QStringLiteral("fuse.s3fs"),
        QStringLiteral("fuse.curlftpfs"), QStringLiteral("fuse.smbnetfs")};
    // davfs2 는 종류를 그냥 'fuse' 로 적고 받는 곳에 주소를 적는다
    return kinds.contains(type) || (type == QLatin1String("fuse") && from.contains(QLatin1String("://")));
}

bool attachedPlace(const QString &path)
{
    return path.startsWith(QLatin1String("/media/")) || path.startsWith(QLatin1String("/run/media/"))
        || path == QLatin1String("/mnt") || path.startsWith(QLatin1String("/mnt/"));
}

// 파일 앱(gvfs)이 붙인 서버의 폴더 이름은 'smb-share:server=nas.local,share=photo' 모양이다 → 'photo (nas.local)'
QString gvfsName(const QString &entry)
{
    QString host, share;
    const QStringList parts = entry.mid(entry.indexOf(QLatin1Char(':')) + 1).split(QLatin1Char(','));
    for (const QString &p : parts) {
        const qsizetype e = p.indexOf(QLatin1Char('='));
        if (e <= 0) continue;
        const QString k = p.left(e), v = QUrl::fromPercentEncoding(p.mid(e + 1).toUtf8());
        if (k == QLatin1String("server") || k == QLatin1String("host")) host = v;
        else if (k == QLatin1String("share") || k == QLatin1String("volume")) share = v;
    }
    if (share.isEmpty()) return host.isEmpty() ? entry : host;
    return host.isEmpty() ? share : share + QStringLiteral(" (") + host + QLatin1Char(')');
}

void addGvfs(const QString &root, QList<LinuxDesktop::Mount> &out)
{
    // ★ 이름만 읽는다. 하나하나 들여다보면(stat) 끊긴 서버에서 오래 멈춘다
    DIR *d = ::opendir(QFile::encodeName(root).constData());
    if (!d) return;
    while (const dirent *e = ::readdir(d)) {
        const QString name = QFile::decodeName(e->d_name);
        const QString kind = name.section(QLatin1Char(':'), 0, 0);
        if (!name.contains(QLatin1Char(':')) || kind == QLatin1String("archive") || kind == QLatin1String("burn")
            || kind == QLatin1String("cdda")) continue;
        const bool phone = kind == QLatin1String("mtp") || kind == QLatin1String("gphoto2") || kind == QLatin1String("afc");
        out.append({gvfsName(name), root + QLatin1Char('/') + name, kind, !phone});
    }
    ::closedir(d);
}

struct Awake {
    QMutex lock;
    QDBusUnixFileDescriptor fd;   // login1 이 준 손잡이 — 닫으면 풀린다
    uint cookie = 0;              // GNOME 세션의 표
    bool held = false, display = false;
};
Awake &awake() { static Awake a; return a; }

} // namespace

namespace LinuxDesktop {

bool notify(const QString &title, const QString &body)
{
    if (qEnvironmentVariableIsSet("HANISHIKI_NO_NOTIFICATION")) return true;
    QDBusMessage m = method("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                            "org.freedesktop.Notifications", "Notify");
    // desktop-entry — GNOME 이 이 이름으로 앱을 찾아 아이콘을 달고, 알림을 누르면 앱을 연다.
    // 본문은 <b> 같은 꾸밈을 읽는 자리라, 모은 글이 그대로 보이게 막아 적는다(제목은 원래 글자 그대로)
    m << QStringLiteral(APP_NAME_DISPLAY) << uint(0) << kAppId << title << body.toHtmlEscaped() << QStringList()
      << QVariantMap{{QStringLiteral("desktop-entry"), kAppId}} << int(-1);
    return QDBusConnection::sessionBus().send(m);
}

bool openPath(const QString &path)
{
    if (path.isEmpty()) return false;
    static const QRegularExpression address(QStringLiteral("^([A-Za-z][A-Za-z0-9+.-]*://|mailto:)"));
    QUrl url;
    if (address.match(path).hasMatch()) {
        url = QUrl(path);
    } else {
        url = QUrl::fromLocalFile(QFileInfo(expandHome(path)).absoluteFilePath());
    }
    if (url.isLocalFile() && !QFileInfo::exists(url.toLocalFile())) return false;
    if (onGuiThread()) return QDesktopServices::openUrl(url);
    inGui([url]() { QDesktopServices::openUrl(url); });
    return qApp != nullptr;
}

bool reveal(const QString &path)
{
    const QFileInfo fi(expandHome(path));
    if (path.isEmpty()) return false;
    if (!fi.exists()) {
        // 옮겨졌거나 지워졌다 — 남아 있는 가장 가까운 폴더라도 연다
        QString up = fi.absolutePath();
        while (up.size() > 1 && !QFileInfo::exists(up)) up = QFileInfo(up).absolutePath();
        return up.size() > 1 && openPath(up);
    }
    const QString uri = QUrl::fromLocalFile(fi.absoluteFilePath()).toString(QUrl::FullyEncoded);
    const QString folder = fi.absolutePath();
    inGui([uri, folder]() {
        withToken([uri, folder](const QString &token) {
            QDBusMessage m = method("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                                    "org.freedesktop.FileManager1", "ShowItems");
            m << QStringList{uri} << token;
            auto *w = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(m, 15000), qApp);
            QObject::connect(w, &QDBusPendingCallWatcher::finished, w, [folder](QDBusPendingCallWatcher *done) {
                if (done->isError()) openPath(folder);      // 그 기능이 없는 파일 관리자 — 폴더만이라도
                done->deleteLater();
            });
        });
    });
    return qApp != nullptr;
}

bool moveToTrash(const QString &path, QString *inTrash)
{
    return QFile::moveToTrash(expandHome(path), inTrash);
}

bool setFileOrigin(const QString &path, const QString &url, const QString &comment)
{
#if defined(__linux__)
    const QByteArray file = QFile::encodeName(path);
    // ext4 는 파일 하나의 속성을 다 합쳐 4KB 남짓만 받는다 — 긴 메모는 앞 1000바이트만(글자 가운데서 자르지 않는다)
    QByteArray memo = comment.toUtf8();
    if (memo.size() > 1000) {
        qsizetype n = 1000;
        while (n > 0 && (uchar(memo.at(n)) & 0xC0) == 0x80) --n;
        memo.truncate(n);
    }
    auto put = [&file](const char *name, const QByteArray &v) {
        return v.isEmpty() || ::setxattr(file.constData(), name, v.constData(), size_t(v.size()), 0) == 0;
    };
    const bool a = put("user.xdg.origin.url", url.toUtf8());
    const bool b = put("user.xdg.comment", memo);
    return a && b;
#else
    Q_UNUSED(path); Q_UNUSED(url); Q_UNUSED(comment);
    return false;
#endif
}

QList<Mount> mounts()
{
    // QStorageInfo 는 목록을 만들며 붙은 곳마다 용량을 묻는다(statvfs) — 끊긴 네트워크 폴더가 하나만 있어도 거기서 멈춘다. 커널의 표만 읽는다.
    QFile f(QStringLiteral("/proc/self/mountinfo"));
    if (!f.open(QIODevice::ReadOnly)) return {};
    QList<Mount> out;
    const QList<QByteArray> lines = f.readAll().split('\n');
    for (const QByteArray &line : lines) {
        const QList<QByteArray> c = line.split(' ');
        const qsizetype dash = c.indexOf("-");      // 앞 칸 수가 줄마다 다르다 — '-' 뒤가 종류 · 받는 곳
        if (c.size() < 7 || dash < 6 || dash + 2 >= c.size()) continue;
        const QString path = unescapeMount(c.at(4)), type = QString::fromUtf8(c.at(dash + 1)), from = unescapeMount(c.at(dash + 2));
        if (type == QLatin1String("fuse.gvfsd-fuse")) { addGvfs(path, out); continue; }
        // 우리가 찾는 것이 아닌 것 — snap 과 디스크 그림(loop · squashfs) · 메모리(tmpfs) · 자리만 잡은 것(autofs)
        if (type == QLatin1String("squashfs") || type == QLatin1String("tmpfs") || type == QLatin1String("autofs")
            || from.startsWith(QLatin1String("/dev/loop"))) continue;
        const bool net = networkType(type, from);
        if (!net && !attachedPlace(path)) continue;
        const QString name = path.section(QLatin1Char('/'), -1);
        const auto same = std::find_if(out.begin(), out.end(), [&path](const Mount &m) { return m.path == path; });
        if (same != out.end()) *same = {name, path, type, net};      // 같은 자리에 겹쳐 붙였으면 위의 것
        else out.append({name, path, type, net});
    }
    return out;
}

bool onRemovable(const QString &path)
{
    const QString p = QDir::cleanPath(expandHome(path));
    if (attachedPlace(p) && p != QLatin1String("/mnt")) return true;
    if (p.startsWith(QLatin1String("/run/user/")) && p.section(QLatin1Char('/'), 4, 4) == QLatin1String("gvfs")) return true;
    // 다른 자리에 붙인 네트워크 폴더(fstab)는 붙어 있는 동안만 안다. 파일마다 부르는 곳이 있어 5초에 한 번만 다시 읽는다
    static QMutex lock;
    static QElapsedTimer age;
    static QStringList others;
    QMutexLocker l(&lock);
    if (!age.isValid() || age.elapsed() > 5000) {
        others.clear();
        for (const Mount &m : mounts()) if (!attachedPlace(m.path)) others << m.path;
        age.start();
    }
    for (const QString &m : std::as_const(others))
        if (p == m || p.startsWith(m + QLatin1Char('/'))) return true;
    return false;
}

// ── 잠자기 막기 ──
//   둘을 함께 든다. 하나만으로는 모자란다.
//   · org.gnome.SessionManager — GNOME 의 전원 관리(gsd-power)가 보는 것. '배터리로 10분 쓰지 않으면 재우기' 와 '화면 끄기' 는
//     여기에 걸린 것이 있으면 하지 않는다. 4 = 재우기, 8 = 쉬는 중으로 치기(화면 끄기 · 잠금). 화면을 놓을 때는 4 만 든다.
//   · login1(systemd) — GNOME 밖에서 오는 '재우기' 와 logind 자신의 유휴 동작을 막는다. gsd-power 에는 듣지 않는다: 같은 사용자가
//     부르는 재우기는 logind 가 그 사용자의 잠금을 보지 않고 받아들인다. 돌려받은 fd 를 닫으면 풀린다(앱이 죽어도 저절로).
//   ★ 덮개를 닫으면 그대로 잔다(맥의 caffeinate 와 같게) — 덮개(handle-lid-switch)는 막지 않고, logind 는 덮개에 한해 sleep 잠금을
//     보지 않는다(LidSwitchIgnoreInhibited 의 기본값 yes).
bool holdAwake(const QString &why, bool display)
{
    Awake &a = awake();
    QMutexLocker l(&a.lock);
    if (a.held && a.display == display) return true;

    if (!a.fd.isValid()) {
        QDBusMessage m = method("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "Inhibit");
        m << QStringLiteral("sleep:idle") << QStringLiteral(APP_NAME_DISPLAY) << why << QStringLiteral("block");
        const QDBusReply<QDBusUnixFileDescriptor> r = QDBusConnection::systemBus().call(m, QDBus::Block, 3000);
        if (r.isValid()) a.fd = r.value();
        else qWarning().noquote() << "[잠자기 막기] login1:" << r.error().message();
    }

    QDBusMessage m = method("org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager", "Inhibit");
    m << kAppId << uint(0) << why << uint(display ? 4 | 8 : 4);
    const QDBusReply<uint> r = QDBusConnection::sessionBus().call(m, QDBus::Block, 3000);
    const bool noGnome = !r.isValid() && r.error().type() == QDBusError::ServiceUnknown;
    if (r.isValid()) {
        const uint old = a.cookie;      // 새 표를 받은 뒤에 옛 표를 돌려준다 — 그 사이에 잠들 틈이 없게
        a.cookie = r.value();
        if (old) {
            QDBusMessage u = method("org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager", "Uninhibit");
            u << old;
            QDBusConnection::sessionBus().send(u);
        }
    } else if (!noGnome) {
        qWarning().noquote() << "[잠자기 막기] GNOME 세션:" << r.error().message();
    }
    // GNOME 이면 그쪽 표가 있어야 막은 것이다(위 설명). GNOME 이 아니면 login1 하나로 본다
    a.held = noGnome ? a.fd.isValid() : a.cookie != 0;
    a.display = display;
    return a.held;
}

void releaseAwake()
{
    Awake &a = awake();
    QMutexLocker l(&a.lock);
    if (a.cookie) {
        QDBusMessage u = method("org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager", "Uninhibit");
        u << a.cookie;
        QDBusConnection::sessionBus().send(u);
        a.cookie = 0;
    }
    a.fd = QDBusUnixFileDescriptor();
    a.held = a.display = false;
}

void settleStyle()
{
    // ★ Qt 6.10 이후의 GTK 테마는 이미 어두운 데스크톱을 켤 때 밝다고 알고, 뒤늦게 온 포털의 답을 다시 읽지 않는다(테마 이름에 dark 가 있을 때만 맞다).
    //   웹 화면은 열리는 순간 Qt 가 아는 값으로 그려지므로, 첫 창보다 먼저 우리가 포털에 묻고 다르면 그 값으로 잡아 둔다.
    QDBusMessage m = method("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Settings", "Read");
    m << QStringLiteral("org.freedesktop.appearance") << QStringLiteral("color-scheme");
    const QDBusMessage r = QDBusConnection::sessionBus().call(m, QDBus::Block, 3000);
    QVariant v = r.type() == QDBusMessage::ReplyMessage ? r.arguments().value(0) : QVariant();
    while (v.metaType() == QMetaType::fromType<QDBusVariant>()) v = v.value<QDBusVariant>().variant();   // Read 는 값을 두 겹으로 싸서 준다
    const uint said = v.toUInt();      // 0 정하지 않음 · 1 어둡게 · 2 밝게
    const Qt::ColorScheme want = said == 1 ? Qt::ColorScheme::Dark : said == 2 ? Qt::ColorScheme::Light : Qt::ColorScheme::Unknown;
    QStyleHints *hints = QGuiApplication::styleHints();
    const Qt::ColorScheme had = hints->colorScheme();
    qInfo().noquote() << QStringLiteral("[테마] 켤 때 — 포털 %1 · Qt %2")
        .arg(v.isValid() ? QString::number(said) : QStringLiteral("답 없음 %1").arg(r.errorName()),
             had == Qt::ColorScheme::Dark ? QStringLiteral("어둡게") : QStringLiteral("밝게"));
    if (want == Qt::ColorScheme::Unknown || want == had) return;
    hints->setColorScheme(want);
    // 잡아 둔 채로는 켜 둔 동안 스타일을 바꿔도 따라가지 않는다 — Qt 가 물은 답이 다 온 뒤에 놓으면, 놓는 순간 Qt 가 그 답을 다시 읽는다
    QTimer::singleShot(3000, hints, [hints]() {
        hints->unsetColorScheme();
        qInfo().noquote() << "[테마] 스타일을 Qt 에 돌려주었다 —" << (hints->colorScheme() == Qt::ColorScheme::Dark ? "어둡게" : "밝게");
    });
}

} // namespace LinuxDesktop
