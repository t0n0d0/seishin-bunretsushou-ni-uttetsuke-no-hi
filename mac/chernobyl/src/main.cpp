#include <QApplication>
#include <csignal>
#include <cstdio>
#include <QLockFile>
#include <QStandardPaths>
#include <QMenu>
#include <QSystemTrayIcon>
#include <QProcess>
#include <QFile>
#include <QDir>
#include <QFileInfo>
#include <QStringList>
#include "core/MainWindow.h"
#include "core/Common.h"
#include <QSslSocket>
#include <QSslConfiguration>
#include <QTimer>
#include "utils/SelfRepair.h"   // ★ 자가진단·자가복구 + 로컬 LLM 진단
#include <QThread>                 // 스레드 친화성 경고에 '낸 스레드' 이름을 붙이려고

#ifdef Q_OS_MACOS
#include <objc/objc.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <mach-o/dyld.h>   // _NSGetExecutablePath — QApplication 생성 전 실행경로 획득용
#endif

#ifdef Q_OS_WIN
#include <windows.h>
#endif

#ifdef Q_OS_LINUX
#include <QIcon>
#include <QOffscreenSurface>
#include <QOpenGLContext>
#include <QOpenGLFunctions>
#include <QSocketNotifier>
#include <unistd.h>
#include "core/LinuxDesktop.h"
#include "core/LinuxInstance.h"
#endif

// ── macOS: Dock 클릭 시 창 다시 열기 ──
#ifdef Q_OS_MACOS
static MainWindow *g_mainWindow = nullptr;

// applicationShouldHandleReopen:hasVisibleWindows: — Dock 아이콘 클릭 이벤트
static BOOL appShouldHandleReopen(id self, SEL _cmd, id app, BOOL hasVisibleWindows) {
    if (g_mainWindow) {
        g_mainWindow->show();
        g_mainWindow->raise();
        g_mainWindow->activateWindow();
    }
    return YES;
}
#endif

// ── 로그 줄 모양: 날짜 + (스레드 경고면) 낸 스레드 이름 ──
//   ★ 맥에는 로그 처리기가 없어서 Qt 기본 모양(날짜 없음)으로 stderr/통합 로그에 나갔다.
//     이 앱은 30분마다 폴링하며 몇 달을 내리 도는 물건이라, 표준출력을 파일로 받아 볼 때
//     어제 22:56 줄과 오늘 22:56 줄을 구분할 수 없다(윈도우 판에서 실제로 헷갈렸다 — 5a38a2c).
//     줄 모양은 qSetMessagePattern 으로 정하고, 내보내기는 Qt 기본 처리기에 그대로 맡긴다
//     (통합 로그·stderr 갈래를 우리가 다시 만들면 한쪽이 빠진다).
//   ★ 스레드 친화성 경고는 "누가 냈는지" 를 모르면 쫓을 수가 없다. Qt 는 주소만 찍어 주고,
//     주소는 매번 달라서 아무것도 알려주지 않는다(윈도우에서 30분마다 NAM 이 새던 것을
//     이걸로 쫓았다 — e0f1b3d). 그래서 이름을 붙여 둔 스레드면 이름을 같이 적는다.
static QtMessageHandler g_prevLogHandler = nullptr;
static void hanishikiLogHandler(QtMsgType type, const QMessageLogContext &ctx, const QString &msg)
{
    QString extra;
    if (msg.startsWith(QLatin1String("QObject::moveToThread"))
        || msg.startsWith(QLatin1String("QObject::setParent"))
        || msg.startsWith(QLatin1String("QObject::~QObject"))
        || msg.startsWith(QLatin1String("QObject::killTimer"))
        || msg.startsWith(QLatin1String("QObject::startTimer"))) {
        QThread *cur = QThread::currentThread();
        const QString nm = cur ? cur->objectName() : QString();
        extra = QStringLiteral("  [낸 스레드: %1]")
                    .arg(nm.isEmpty() ? QStringLiteral("(이름없음)") : nm);
    }
    if (g_prevLogHandler) g_prevLogHandler(type, ctx, extra.isEmpty() ? msg : msg + extra);
}

int main(int argc, char *argv[])
{
    // ★ 로그 줄 모양부터 정한다 — 이 아래에서 나는 첫 줄(플러그인 적재 경고 등)부터 날짜가 붙게.
    //   한 줄에 날짜 11자가 늘지만, 날짜 없는 로그보다는 낫다.
    //   QT_MESSAGE_PATTERN 환경변수가 있으면 Qt 가 그쪽을 우선한다(시험할 때 바꿔 볼 수 있다).
    qSetMessagePattern(QStringLiteral(
        "%{time yyyy-MM-dd HH:mm:ss.zzz} "
        "[%{if-debug}D%{endif}%{if-info}I%{endif}%{if-warning}W%{endif}"
        "%{if-critical}C%{endif}%{if-fatal}F%{endif}] "
        "%{if-category}%{category}: %{endif}%{message}"));
    // 앞 처리기(=Qt 기본)를 받아 두고 끝에 그대로 넘긴다 — 출력 갈래는 Qt 가 고른다.
    g_prevLogHandler = qInstallMessageHandler(hanishikiLogHandler);

    // ★ WebEngine — 메모리 절약 + Site isolation 유지 (보안)
#ifdef Q_OS_LINUX
    // 우분투판: 밖에서 정해 준 값이 있으면 그것을 쓴다 — 그래픽이 기계마다 달라, 다시 빌드하지 않고 견줘 볼 길을 둔다
    if (qEnvironmentVariableIsEmpty("QTWEBENGINE_CHROMIUM_FLAGS"))
#endif
    qputenv("QTWEBENGINE_CHROMIUM_FLAGS",
        "--disable-gpu "
        "--disable-gpu-compositing "
        "--disable-software-rasterizer "
        "--disable-accelerated-2d-canvas "
        "--disable-accelerated-video-decode "
        "--site-per-process "                      // ★ 보안 격리 유지
        // ★ memory-pressure-off 는 '메모리가 빠듯해도 비우지 말라' 는 뜻이라
        //   저용량 기계에서 켤 설정이 아니었다(정확히 반대다). 뺀다.
        //   힙 상한도 384MB 는 너무 좁아 화면이 무거워지면 그대로 죽는다.
        "--js-flags=--max-old-space-size=768 "
        "--disk-cache-size=10485760 "
        "--media-cache-size=5242880 "
        "--aggressive-cache-discard "
        "--num-raster-threads=2");

#ifdef Q_OS_MACOS
    // ★ 플러그인 경로 결정 — 번들(macdeployqt) 우선, 없으면 Homebrew fallback.
    //   번들 PlugIns 가 있는데 homebrew 를 QT_PLUGIN_PATH 로 강제하면 homebrew QtCore/QtGui 가
    //   같이 로드돼 "two sets of Qt" → SIGABRT 로 죽는다. (Pen 에는 있던 처리가 Chernobyl 엔 빠져 있었음)
    //   번들 cocoa 플러그인이 존재하면 아무것도 안 건드리고 Qt 자동탐색(Contents/PlugIns)에 맡긴다.
    {
        // QApplication 생성 전이라 applicationDirPath() 는 빈 문자열 → _NSGetExecutablePath 로 직접 계산.
        QString exeDir;
        {
            char buf[4096]; uint32_t sz = sizeof(buf);
            if (_NSGetExecutablePath(buf, &sz) == 0)
                exeDir = QFileInfo(QString::fromLocal8Bit(buf)).canonicalPath();  // .../Contents/MacOS
        }
        const QString bundledPlugins = exeDir + "/../PlugIns";
        const bool hasBundledCocoa =
            !exeDir.isEmpty() && QFile::exists(bundledPlugins + "/platforms/libqcocoa.dylib");
        if (hasBundledCocoa) {
            // 배포 모드: 번들 플러그인만 사용 (homebrew 오염 차단)
            qputenv("QT_PLUGIN_PATH", QDir(bundledPlugins).absolutePath().toUtf8());
        } else if (qEnvironmentVariableIsEmpty("QT_PLUGIN_PATH")) {
            // 개발 모드: 번들 없음 → 시스템 Homebrew Qt 플러그인 fallback
            const QStringList candidates = {
                "/opt/homebrew/share/qt/plugins",
                "/usr/local/share/qt/plugins"
            };
            for (const QString &p : candidates) {
                if (QFile::exists(p + "/platforms/libqcocoa.dylib")) {
                    qputenv("QT_PLUGIN_PATH", p.toUtf8());
                    qputenv("QT_QPA_PLATFORM_PLUGIN_PATH", (p + "/platforms").toUtf8());
                    break;
                }
            }
        }
    }
#endif

#ifdef Q_OS_LINUX
    // ★ Wayland 로 그린다(그 화면이 없으면 X11). 밖에서 정했으면 그대로 둔다. 플러그인 자리는 실행 파일 옆의 qt.conf 가 정한다 —
    //   QT_PLUGIN_PATH 를 걸면 앱이 여는 다른 Qt 프로그램까지 우리 플러그인을 올리려다 죽는다.
    //   띄우개(/usr/bin/hanishiki)도 같은 값을 미리 걸어 준다 — 그것도 '우리가 정한 것' 으로 친다(사용자가 정한 값은 이 모양이 아니다).
    const QByteArray platformSet = qgetenv("QT_QPA_PLATFORM");
    const bool platformByUs = platformSet == "wayland;xcb" || (platformSet.isEmpty() && qEnvironmentVariableIsSet("WAYLAND_DISPLAY"));
    if (platformByUs) qputenv("QT_QPA_PLATFORM", "wayland;xcb");
    // 데스크톱 파일 · Wayland app_id 의 이름 — 독(Dock)의 아이콘과 창이 이것으로 이어진다. 데스크톱과 처음 말하기 전(app 보다 먼저)에.
    QGuiApplication::setDesktopFileName(QStringLiteral("com.hanishiki.app"));
#endif

    // ★ Qt 를 다 치운 '뒤' 에 한 줄 — 이 지역 변수는 app 보다 먼저 만들어지므로 app 의 소멸자가 끝난 다음에 소멸한다.
    //   이 줄이 기록에 없으면 앱은 끝나는 도중에 죽은 것이다(충돌 보고서는 몇 분 늦게 써지기도 한다 — 2026-10-06 3분).
    //   공작함 tests/quit_during_hotfix.py 가 이것으로 '깨끗이 끝났는가' 를 잰다.
    struct CleanExitMark { ~CleanExitMark() { std::fprintf(stderr, "[exit] 정상 종료\n"); std::fflush(stderr); } } cleanExitMark;
    // ★ 이 앱이 띄우는 파이썬은 어디서든 바이트코드(.pyc)를 쓰지 않는다 — 번들 파이썬이 번들 안에 .pyc 를 남기면 서명 봉인이 깨지고,
    //   켤 때마다 다시 서명하려 든다(인증서가 없거나 만료되면 그 서명은 ad-hoc 이 되어 macOS 권한이 초기화된다).
    //   예전엔 띄우는 곳마다 따로 넣어, 메일 감시 · 정리하기 · 끝까지 기록 · 압축 · 프록시 중계기가 빠져 있었다(2026-11-05 실제로 70개).
    qputenv("PYTHONDONTWRITEBYTECODE", "1");
#ifdef Q_OS_LINUX
    // ★ 데스크톱(독 · 앱 목록)이 앱을 띄우며 준 '앞으로 나와도 된다' 는 표 — QApplication 이 생기면서 GTK 테마가 두 변수를 지운다.
    //   먼저 집어 두었다가 돌려놓는다: 첫 창이 이 표로 앞에 서고(쓰고 나면 Qt 가 지운다), 두 번째로 켠 쪽은 켜진 앱에 건넨다.
    const QByteArray startToken = qEnvironmentVariableIsEmpty("XDG_ACTIVATION_TOKEN") ? qgetenv("DESKTOP_STARTUP_ID") : qgetenv("XDG_ACTIVATION_TOKEN");
#endif
    QApplication app(argc, argv);
#ifdef Q_OS_LINUX
    if (!startToken.isEmpty()) qputenv("XDG_ACTIVATION_TOKEN", startToken);
#endif
    // ★ 본 스레드에도 이름을 단다 — 스레드 경고에 '(이름없음)' 이 찍히면 본 스레드인지
    //   이름 안 단 작업 스레드인지 가를 수가 없다.
    app.thread()->setObjectName(QStringLiteral("main"));
#ifdef Q_OS_LINUX
    if (platformByUs) qunsetenv("QT_QPA_PLATFORM");   // 앱이 여는 다른 프로그램(동영상 재생기 …)까지 물려받지 않게
    app.setWindowIcon(QIcon::fromTheme(QStringLiteral("com.hanishiki.app")));
#endif
    // ★ 이름은 빌드에서 온다(APP_NAME_ASCII). 여기 박아 두면 CMake 의 이름과
    //   어긋나 데이터 폴더가 갈라진다 — 실제로 그렇게 갈라진 적이 있다.
    //   폴더 이름은 ASCII 로 둔다. 일본어 폴더는 NAS·백업 경로에서 NFC/NFD 로
    //   어긋나 사고가 나기 쉽다(사용자에게 보이는 이름은 번들이 따로 갖는다).
    app.setApplicationName(QStringLiteral(APP_NAME_ASCII));
    // ★ 조직 이름을 두지 않는다.
    //   두면 데이터가 …/Application Support/Miyo/<앱> 처럼 한 겹 더 들어간다.
    //   'Miyo' 는 이 앱이 카메라이던 시절의 흔적일 뿐 지금 이름과 아무 관계가 없어서,
    //   폴더를 열어 본 사람이 무엇인지 알 수 없었다.
    //   비워 두면 Qt 가 …/Application Support/<앱이름> 을 쓴다.
    //   ★ 옛 위치(Miyo/<앱>)의 데이터는 아래 이사 코드가 찾아서 그대로 옮겨 온다 —
    //     설정·토큰뿐 아니라 AI 모델 9GB·색인·크롬 프로필이 거기 있다.
    app.setOrganizationName(QString());

    // ★ 앱 이름이 바뀌면 사용자 데이터 폴더도 바뀐다 — 통째로 이어받는다.
    //
    //   AppDataLocation 은 .../Miyo/<앱이름> 이다. 이름을 바꾸는 순간 새 폴더가
    //   생기고, 예전 것은 그 자리에 남아 아무도 안 본다. 거기에는 설정만 있는 게
    //   아니라 AI 모델(약 9GB)·python_env·크롬 프로필·색인 DB 가 전부 들어 있다.
    //   그대로 두면 사용자는 AI 를 다시 받고 로그인을 다시 해야 한다.
    //
    //   ★ 옛 이름을 코드에 박으면 안 된다. 예전엔 "Chernobyl" 이 박혀 있었는데,
    //     이 앱은 이미 다섯 번째 이름이다(カメラ → チェルノブイリ → Chernobyl →
    //     Predormition → …). 박아 두면 다음 변경 때 또 같은 일이 난다.
    //     그래서 형제 폴더 중 '가장 최근에 쓰던 것' 을 찾아 이어받는다.
    //
    //   같은 디스크 안 rename 이라 9GB 라도 즉시 끝난다(복사가 아니다).
    {
        const QString mine = QStandardPaths::writableLocation(QStandardPaths::AppDataLocation);
        const QString base = QFileInfo(mine).absolutePath();   // 조직 이름을 뺐으므로 …/Application Support
        const bool mineEmpty = !QFileInfo::exists(mine)
                               || QDir(mine).isEmpty(QDir::AllEntries | QDir::NoDotAndDotDot);
        if (mineEmpty) {
            QFileInfo best;
            qint64 bestTime = 0;

            // 후보를 모은다.
            //   ① base 의 형제 폴더 — 앱 이름만 바뀐 경우(…/Application Support/<옛이름>)
            //   ② 옛 조직 폴더 안 — 조직 이름을 쓰던 시절(…/Application Support/Miyo/<앱>)
            //      ★ 이게 없으면 조직 이름을 뺀 순간 옛 데이터를 못 찾는다.
            //        거기엔 설정·토큰뿐 아니라 AI 모델 9GB·색인·크롬 프로필이 들어 있다.
            QList<QFileInfo> cands = QDir(base).entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot);
            for (const char *org : {"Miyo", "ABIWA"}) {
                const QString orgDir = base + "/" + QString::fromLatin1(org);
                if (QFileInfo::exists(orgDir))
                    cands += QDir(orgDir).entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot);
            }

            const auto dirs = cands;
            for (const QFileInfo &d : dirs) {
                if (d.absoluteFilePath() == QFileInfo(mine).absoluteFilePath()) continue;
                // 이 앱이 쓰던 폴더인지 판별한다.
                //
                //   ★ 반드시 '우리만 쓰는' 이름으로 봐야 한다.
                //     예전엔 llm / python_env_arm64 / script_overrides 같은 흔한 이름도
                //     표식에 넣고 '하나라도 맞으면' 우리 것으로 봤다. 조직 폴더를 쓰던
                //     시절엔 Miyo 아래만 훑어서 문제가 없었지만, 조직 폴더를 빼면서
                //     Application Support 전체(이 맥에서만 103개)를 훑게 됐다.
                //     그 상태로 두면 'llm' 폴더를 가진 다른 앱을 우리 것으로 오인해
                //     그 앱의 데이터 폴더를 통째로 우리 이름으로 rename 해 버린다.
                //     남의 앱을 부수는 사고다.
                //
                //   → 설정 파일이 있는 폴더만 인정한다. 이 이름은 우리만 쓴다.
                //     (앱이 한 번이라도 떴으면 반드시 있다. 없으면 가져올 것도 없다.)
                static const char *marks[] = {"hanishiki_config.json", "miyo_config.json"};
                bool ours = false;
                for (const char *m : marks)
                    if (QFileInfo::exists(d.absoluteFilePath() + "/" + QString::fromLatin1(m))) { ours = true; break; }
                if (!ours) continue;
                const qint64 t = d.lastModified().toMSecsSinceEpoch();
                if (t > bestTime) { bestTime = t; best = d; }
            }
            if (best.exists()) {
                QDir().mkpath(base);
                if (QFileInfo::exists(mine)) QDir(mine).removeRecursively();   // 비어 있는 새 폴더
                if (QDir().rename(best.absoluteFilePath(), mine))
                    qInfo() << "[startup] 사용자 데이터 이어받음:" << best.fileName() << "→" << QFileInfo(mine).fileName();
                else
                    qWarning() << "[startup] 데이터 이어받기 실패 — 옛 폴더는 그대로 둡니다:" << best.absoluteFilePath();
            }
        }
    }
    app.setQuitOnLastWindowClosed(false);

    // Single instance lock — setStaleLockTime(0) ensures stale locks are auto-removed
    QString tmpDir = QStandardPaths::writableLocation(QStandardPaths::TempLocation);
#ifdef Q_OS_LINUX
    // /tmp 는 이 컴퓨터의 모든 사용자가 함께 쓴다 — 다른 사용자의 잠금 파일은 지울 수도 없어 영영 '이미 켜짐' 이 된다.
    //   로그인한 사용자만의 자리(/run/user/<번호>)에 둔다.
    if (const QString mine = QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation); !mine.isEmpty()) tmpDir = mine;
#endif
    QLockFile lockFile(tmpDir + "/ABIWA.lock");
    lockFile.setStaleLockTime(0);  // Instantly detect dead process locks
#ifdef Q_OS_LINUX
    // 독의 아이콘을 오른쪽 누른 메뉴(데스크톱 파일의 Actions)가 이렇게 부른다 — 켜진 앱에 전하고 끝난다
    const QString askedAction = app.arguments().contains(QStringLiteral("--quit")) ? QStringLiteral("quit")
                              : app.arguments().contains(QStringLiteral("--stop")) ? QStringLiteral("stop") : QString();
#endif
    if (!lockFile.tryLock(100)) {
        // Already running — activate existing window
#ifdef Q_OS_MACOS
        // ★ 기존 인스턴스 활성화 — 실제 번들 ID 를 런타임에 읽어서 사용.
        //   하드코딩(com.chernobyl.app)은 -DAPP_ID 가 기본값(com.miyo.app)으로 빌드되면
        //   대상 없음으로 조용히 실패했음. NSBundle.bundleIdentifier 로 빌드와 무관하게 일치.
        id nsBundle = reinterpret_cast<id (*)(id, SEL)>(objc_msgSend)(
            reinterpret_cast<id>(objc_getClass("NSBundle")), sel_registerName("mainBundle"));
        id nsId = nsBundle ? reinterpret_cast<id (*)(id, SEL)>(objc_msgSend)(
            nsBundle, sel_registerName("bundleIdentifier")) : nullptr;
        const char *bidC = nsId ? reinterpret_cast<const char *(*)(id, SEL)>(objc_msgSend)(
            nsId, sel_registerName("UTF8String")) : nullptr;
        const QString bundleId = bidC ? QString::fromUtf8(bidC) : QString();
        if (!bundleId.isEmpty()) {
            // 셸 미경유(QProcess argv). 번들 ID 는 우리 Info.plist 값(ASCII)이라 안전.
            QProcess::startDetached("/usr/bin/osascript",
                {"-e", QStringLiteral("tell application id \"%1\" to activate").arg(bundleId)});
        }
#elif defined(Q_OS_WIN)
        // ★ 옛 이름(カメラ)으로 찾고 있었다 — 지금 창 제목은 "<앱이름> — <판>" 이라
        //   이 호출은 언제나 실패했다. 실제 표시 이름으로 찾는다.
        HWND hwnd = FindWindowW(nullptr,
                                reinterpret_cast<const wchar_t *>(
                                    QStringLiteral(APP_NAME_DISPLAY).utf16()));
        if (hwnd) {
            SetForegroundWindow(hwnd);
            if (IsIconic(hwnd)) ShowWindow(hwnd, SW_RESTORE);
        }
#elif defined(Q_OS_LINUX)
        if (!LinuxInstance::raiseOther(askedAction)) {
            LinuxDesktop::notify(QStringLiteral(APP_NAME_DISPLAY), QStringLiteral("이미 켜져 있습니다."));
            QThread::msleep(300);   // 알림이 나갈 틈 — 바로 끝나면 보내던 말이 함께 사라진다
        }
#endif
        return 0;
    }
#ifdef Q_OS_LINUX
    if (!askedAction.isEmpty()) return 0;      // 켜진 앱이 없다 — 끝내거나 멈출 것도 없다
#endif

    // ★ 종료 신호를 Qt 의 정상 종료로 바꾼다.
    //   SIGTERM 은 기본 동작이 '즉시 죽음' 이라 aboutToQuit 이 돌지 않는다.
    //   그러면 뒤에서 돌던 서명 복구가 한창일 때 잘려 번들이 무효로 남는다
    //   (실측: 재서명 시작 5초 뒤 SIGTERM → 2초 만에 프로세스가 끝나고 봉인은 깨진 채).
    //   사람이 ⌘Q 로 끄면 원래 정상 경로지만, 시스템이 재시동·로그아웃으로 보내는
    //   SIGTERM 도 같은 대접을 받아야 한다.
#ifdef Q_OS_LINUX
    // 우분투판은 관(pipe)으로 깨운다 — 처리기 안에서는 write 만 한다. 신호가 메모리를 잡던 순간에 오면 Qt 를 부르는 것만으로 멈출 수 있다.
    static int wake[2] = {-1, -1};
    if (::pipe(wake) == 0) {
        auto *bell = new QSocketNotifier(wake[0], QSocketNotifier::Read, &app);
        QObject::connect(bell, &QSocketNotifier::activated, &app, [bell]() {
            bell->setEnabled(false);
            QCoreApplication::quit();
        });
        auto onSignal = [](int) {
            MainWindow::quitWithoutAsking();   // 로그아웃 · 재시동이 보낸 신호다 — '수집 중인데 끌까요' 를 물으면 로그아웃이 거기서 멈춘다
            const char c = 1;
            if (::write(wake[1], &c, 1) < 0) std::signal(SIGTERM, SIG_DFL);      // 깨우지 못했다 — 다음 신호에는 그냥 끝난다
        };
        std::signal(SIGTERM, onSignal);
        std::signal(SIGINT,  onSignal);
        std::signal(SIGHUP,  onSignal);
    }
#else
    {
        auto onSignal = [](int) {
            // 신호 처리기 안에서는 Qt 를 직접 부르면 안 된다 — 안전한 방법으로 깨운다.
            QMetaObject::invokeMethod(QCoreApplication::instance(), "quit", Qt::QueuedConnection);
        };
        std::signal(SIGTERM, onSignal);
        std::signal(SIGINT,  onSignal);
    }
#endif

    // ★ 끌 때 SOCKS5 중계기를 반드시 거둔다.
    //   stopProxyRelay() 는 사용자가 프록시를 '끌 때' 만 불리고 있었다. 켠 채로
    //   앱을 끄면 중계기(socks_relay.py)가 그대로 남는다 — 인증 없는 로컬 프록시가
    //   계속 열려 있게 되고, 다음에 앱을 켜면 또 하나가 붙어 쌓인다.
    //   (실측: 8월 28일에 뜬 중계기가 9월 6일까지 살아 있었다.)
    //   위에서 SIGTERM 을 정상 종료로 바꿔 두었으므로 재시동·로그아웃도 여기를 탄다.
    QObject::connect(&app, &QCoreApplication::aboutToQuit,
                     []() { Common::markAppQuitting(); Common::stopProxyRelay(); });
    // ↑ 끝나는 중 표시를 맨 먼저 — 이 연결이 가장 먼저 걸리므로 다른 aboutToQuit 처리보다 앞선다(Common::appQuitting).

    // ★ TLS 를 주 스레드에서 미리 준비한다. 처음 쓰는 쪽이 뒷일 스레드면 그 스레드가 TLS 플러그인을 찾아 올리는데
    //   (QFactoryLoader), 그게 종료와 겹치면 치워지는 Qt 를 건드려 죽었다(2026-10-06 충돌 보고 — 고침 꾸러미 확인이
    //   켠 지 20초 뒤 첫 HTTPS 를 시작한 순간 앱이 끝나던 중). 이벤트 루프가 돌자마자 한 번.
    //   ★ 시스템 인증서까지 여기서 읽는다(defaultConfiguration → 키체인을 도는 긴 고리). 플러그인만 올려 두면 소용없다 —
    //     Qt 는 앱이 끝날 때 TLS 플러그인을 다시 치우고, 그 사이 뒷일 스레드가 인증서를 읽고 있으면 그 스레드가
    //     플러그인을 다시 찾다 죽는다(리뷰에서 잡힘). 인증서를 여기서 다 읽어 두면 뒷일 스레드의 TLS 준비는 순식간이다.
    QTimer::singleShot(0, &app, []() {
        const QString be = QSslSocket::activeBackend();
        const bool ok = QSslSocket::supportsSsl();
        const int cas = ok ? QSslConfiguration::defaultConfiguration().caCertificates().size() : 0;
        // 시험 전용(akashi/tests/fake_web.py) — 격리 사본이 이 맥 안의 가짜 서버와 TLS 로 말하게 인증서를 하나 더 믿는다.
        //   사본에만 주는 HANISHIKI_CAPTURE_PORT 가 함께 있을 때만 듣는다
        const QString testCa = qEnvironmentVariable("HANISHIKI_TEST_CA");
        if (ok && !testCa.isEmpty() && qEnvironmentVariableIsSet("HANISHIKI_CAPTURE_PORT")) {
            QSslConfiguration conf = QSslConfiguration::defaultConfiguration();
            const bool added = conf.addCaCertificates(testCa);
            if (added) QSslConfiguration::setDefaultConfiguration(conf);
            qInfo().noquote() << (added ? "[TLS] 시험용 인증서를 더했습니다" : "[TLS] 시험용 인증서를 읽지 못했습니다");
        }
        qInfo().noquote() << "[TLS] 주 스레드에서 미리 준비:" << (be.isEmpty() ? QStringLiteral("(없음)") : be)
                          << (ok ? QStringLiteral("· 인증서 %1개").arg(cas) : QStringLiteral("· 사용 불가"));
    });

#if (defined(Q_OS_MACOS) && defined(__x86_64__)) || defined(Q_OS_LINUX)
    // ★ 우분투판도 쓴다 — 같은 옛 맥북(Haswell Iris)이 대상이다. 화면이 검으면 HANISHIKI_SOFTWARE_RENDER=1 hanishiki 로 켜 본다.
    // ★ 인텔판에만 둔다(검토 L4) — 애플 실리콘판은 켤 때 아무것도 더 읽지 않는다(동작 그대로).
    // ★ GPU 없이 그리기(선택) — OpenCore Legacy Patcher 로 Ventura 를 올린 옛 인텔 맥(2014 MacBook Pro · Haswell Iris)용.
    //   웹 내용은 이미 GPU 를 끄고 그린다(위 QTWEBENGINE_CHROMIUM_FLAGS · 캡처 Chrome 도 --disable-gpu 계열이 기본).
    //   남는 것은 본 창이 그 그림을 화면에 합성하는 Qt Quick(Metal)이다 — 루트 패치가 덜 되면 여기서 창이 검게 나올 수 있다.
    //   켜면 그 합성도 소프트웨어로(QT_QUICK_BACKEND=software · Qt 6.11.3 x86_64 에서 웹 화면이 그려지는 것을 확인).
    //   기본은 그대로(끔) — 검증할 기계가 없으니 켜는 길만 둔다. 화면이 검으면 설정 칸에 손이 닿지 않으므로
    //   환경 변수 · 실행 인자 · 데이터 폴더의 표시 파일(터미널에서 touch) 셋 중 하나로 켠다. MainWindow(웹 화면) 전에.
    {
        const QString dataDir = QStandardPaths::writableLocation(QStandardPaths::AppDataLocation);
        const QString flagFile = dataDir + QStringLiteral("/software_render");
        QString why;
        if (qEnvironmentVariable("HANISHIKI_SOFTWARE_RENDER") == QLatin1String("1")) why = QStringLiteral("환경 변수");
        else if (app.arguments().contains(QStringLiteral("--software-render"))) why = QStringLiteral("실행 인자");
        else if (QFileInfo::exists(flagFile)) why = QStringLiteral("표시 파일");
#ifdef Q_OS_LINUX
        // ★ 흰 창 · 검은 창으로 남지 않게 스스로 물러선다.
        //   ① 그래픽 드라이버가 OpenGL 자리를 못 만들면 이번 판은 GPU 없이.
        //   ② 앞의 두 판이 잇달아 화면이 뜨기 전에 죽었으면(드라이버 안에서 죽으면 ①로는 모른다) 표시 파일을 만들어 계속 GPU 없이.
        //      앱 메뉴의 '그래픽 카드 없이 그리기' 로 되돌릴 수 있다. 세는 파일은 화면이 뜨면 지운다(아래 startTries).
        if (why.isEmpty()) {
            QOpenGLContext gl;
            QOffscreenSurface surface;
            surface.create();
            if (!gl.create() || !gl.makeCurrent(&surface)) {
                why = QStringLiteral("OpenGL 을 쓸 수 없음");
            } else {
                qInfo().noquote() << "[gpu]" << reinterpret_cast<const char *>(gl.functions()->glGetString(GL_RENDERER));
                gl.doneCurrent();
            }
        }
        QFile tries(dataDir + QStringLiteral("/start_tries"));
        const int before = tries.open(QIODevice::ReadOnly) ? tries.readAll().trimmed().toInt() : 0;
        tries.close();
        if (why.isEmpty() && before >= 2) {
            why = QStringLiteral("앞의 두 판이 화면을 띄우지 못함");
            QFile flag(flagFile);
            if (flag.open(QIODevice::WriteOnly)) flag.close();
            LinuxDesktop::notify(QStringLiteral(APP_NAME_DISPLAY), QStringLiteral("화면이 뜨지 않아 그래픽 카드 없이 그립니다. 앱 메뉴에서 되돌릴 수 있습니다."));
        }
        QDir().mkpath(dataDir);
        if (tries.open(QIODevice::WriteOnly)) { tries.write(QByteArray::number(before + 1)); tries.close(); }
#endif
        if (!why.isEmpty()) {
            if (qEnvironmentVariableIsEmpty("QT_QUICK_BACKEND")) qputenv("QT_QUICK_BACKEND", "software");
            // ★ 자식 프로세스에 표시 변수를 새로 걸지 않는다(검토 L3) — 읽는 곳이 없고, 캡처 Chrome 은 원래 --disable-gpu.
            qInfo().noquote() << QStringLiteral("[gpu] GPU 없이 그리기 켜짐(%1) — 본 창 합성 %2")
                                     .arg(why, QString::fromLocal8Bit(qgetenv("QT_QUICK_BACKEND")));
        }
#ifdef Q_OS_MACOS
        // OCLP 맥이면 한 줄 알린다(무엇을 바꾸지는 않는다). 흔적: Dortania 폴더 · 루트 패치 기록 · NVRAM 의 OCLP-Version.
        QString oclp;
        for (const char *p : {"/Library/Application Support/Dortania",
                              "/System/Library/CoreServices/OpenCore-Legacy-Patcher.plist"})
            if (QFileInfo::exists(QString::fromLatin1(p))) { oclp = QString::fromLatin1(p); break; }
        if (oclp.isEmpty()) {
            QProcess nv;
            nv.start(QStringLiteral("/usr/sbin/nvram"), {QStringLiteral("4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102:OCLP-Version")});
            if (nv.waitForFinished(1500) && nv.exitStatus() == QProcess::NormalExit && nv.exitCode() == 0) {
                const QString v = QString::fromUtf8(nv.readAllStandardOutput()).section(QLatin1Char('\t'), 1).trimmed();
                if (!v.isEmpty()) oclp = QStringLiteral("NVRAM OCLP-Version ") + v;
            } else if (nv.state() != QProcess::NotRunning) {
                nv.kill(); nv.waitForFinished(1000);
            }
        }
        if (!oclp.isEmpty())
            qInfo().noquote() << QStringLiteral("[gpu] OpenCore Legacy Patcher 맥(%1) — 본 창이 검거나 깜빡이면 '%2' 를 만들고 다시 켜면 GPU 없이 그립니다%3")
                                     .arg(oclp, flagFile, why.isEmpty() ? QString() : QStringLiteral(" (지금 켜짐)"));
#endif
    }
#endif

#ifdef Q_OS_LINUX
    LinuxDesktop::settleStyle();      // 첫 창보다 먼저 — 웹 화면은 열리는 순간의 스타일로 그려진다
#endif
    MainWindow window;
    window.show();
#ifdef Q_OS_LINUX
    // 두 번째로 켠 쪽이 부르면 이 창을 앞으로 — 창을 닫고 뒤에서 받는 중이어도 다시 나온다(맥의 Dock 클릭 몫)
    LinuxInstance instance;
    QObject::connect(&instance, &LinuxInstance::raiseAsked, &window, [&window]() {
        window.bringToFront();
    });
    QObject::connect(&instance, &LinuxInstance::quitAsked, &window, [&window]() { window.askQuit(); });
    QObject::connect(&instance, &LinuxInstance::stopAsked, &window, &MainWindow::stopEverything);
    instance.publish();
    // 화면이 뜨고 3초를 버텼으면 이 판은 무사하다 — 위의 '못 뜬 판' 세기를 지운다. 제대로 끝난 판도 센 것에서 뺀다: 켜자마자 두 번
    //   끈 것을 '드라이버 안에서 두 번 죽었다' 로 읽으면 멀쩡한 컴퓨터가 그 뒤로 내내 그래픽 카드 없이 그린다
    const auto startedFine = []() {
        QFile::remove(QStandardPaths::writableLocation(QStandardPaths::AppDataLocation) + QStringLiteral("/start_tries"));
    };
    QObject::connect(window.webView(), &QWebEngineView::loadFinished, &window, [&window, startedFine](bool ok) {
        if (ok) QTimer::singleShot(3000, &window, startedFine);
    });
    QObject::connect(&app, &QCoreApplication::aboutToQuit, &window, startedFine);
#endif

    // ★ 자가진단·자가복구 (백그라운드) — 번들 도구 검증→복구, stale lock 정리,
    //   복구 실패 항목은 로컬 LLM(Ollama/LM Studio/llama.cpp/번들 llm/)이 원인 진단.
    Common::recoverInterruptedPythonSwap();   // 지난번 파이썬 교체가 끊겼으면 옛 환경부터 제자리로(자가진단이 파이썬을 쓰기 전에)
    SelfRepair::runStartupMaintenanceAsync();

#ifdef Q_OS_MACOS
    // NSApplication delegate에 applicationShouldHandleReopen 메서드 추가
    // → Dock 아이콘 클릭 시 창이 다시 나타남
    g_mainWindow = &window;
    {
        id nsApp = reinterpret_cast<id (*)(id, SEL)>(objc_msgSend)(
            reinterpret_cast<id>(objc_getClass("NSApplication")),
            sel_registerName("sharedApplication"));
        id delegate = reinterpret_cast<id (*)(id, SEL)>(objc_msgSend)(nsApp, sel_registerName("delegate"));
        if (delegate) {
            Class delegateClass = object_getClass(delegate);
            SEL sel = sel_registerName("applicationShouldHandleReopen:hasVisibleWindows:");
            // ★ class_addMethod 는 그 클래스가 '이미 그 메서드를 갖고 있으면' 아무 일도
            //   하지 않고 NO 만 돌려준다. Qt 의 QCocoaApplicationDelegate 가 바로 이
            //   메서드를 이미 구현하고 있어서, 우리 처리기는 한 번도 설치된 적이 없었다.
            //   그래서 창을 닫으면 Dock 아이콘을 눌러도 창이 돌아오지 않았다 —
            //   앱은 살아 있는데 손이 닿지 않는 상태다. 사용자에겐 '튕긴 것' 으로 보인다.
            //   (실측: open -a 를 해도 CPU 가 0% 에서 꿈쩍하지 않았다)
            //   → class_replaceMethod 로 반드시 우리 것이 걸리게 한다.
            class_replaceMethod(delegateClass, sel, (IMP)appShouldHandleReopen, "B@:@B");
            const bool installed =
                class_getMethodImplementation(delegateClass, sel) == (IMP)appShouldHandleReopen;
            qInfo() << "[reopen] Dock 클릭 처리기 설치:" << (installed ? "성공" : "실패");
        } else {
            qWarning() << "[reopen] NSApplication delegate 없음 — Dock 클릭으로 창을 되살릴 수 없다";
        }
    }
#endif

#ifndef Q_OS_LINUX      // 우분투판은 LinuxInstance 가 한다. 여기 두면 창을 닫고 뒤에서 받는 중에 기록 창만 눌러도 본 창이 튀어나온다
    // Dock 클릭 시 창 다시 표시
    QObject::connect(&app, &QApplication::applicationStateChanged, [&window](Qt::ApplicationState state) {
        if (state == Qt::ApplicationActive) {
            if (!window.isVisible()) {
                window.show();
                window.raise();
                window.activateWindow();
            }
        }
    });
#endif

#ifdef Q_OS_MACOS
    // macOS Dock 우클릭 메뉴 등록 via NSApplication setDockMenu:
    {
        QMenu *dockMenu = window.createDockMenu();
        // QMenu::toNSMenu() returns native NSMenu*
        id nsMenu = reinterpret_cast<id>(dockMenu->toNSMenu());
        if (nsMenu) {
            id nsApp = reinterpret_cast<id (*)(id, SEL)>(objc_msgSend)(
                reinterpret_cast<id>(objc_getClass("NSApplication")),
                sel_registerName("sharedApplication"));
            // [NSApp setDockMenu:nsMenu]
            reinterpret_cast<void (*)(id, SEL, id)>(objc_msgSend)(
                nsApp, sel_registerName("setDockMenu:"), nsMenu);
        }
    }
#endif

    int ret = app.exec();
    lockFile.unlock();
    return ret;
}
