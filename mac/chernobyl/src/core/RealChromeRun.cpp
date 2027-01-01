// ═════════════════════════════════════════════════════════════════════════
// 실제 Chrome 으로 받기 — 수집 방식 'chrome' 과 'web'(맥에서는 같은 일이다)
//   Chrome 을 띄워 페이지 하나를 끝까지 내려 보고, 그려진 그대로 captures/ 에, 그 그림 · 영상을 media/ 에 남긴다.
//
//   흐름은 이 판의 작업 스레드가 쥐고, 메인 스레드는 시킨 일을 하나씩만 한다(CDP 소켓이 메인 스레드의 것이다).
//   ★ 예전에는 흐름이 통째로 메인 스레드의 콜백 사슬이었고 Chrome 은 앱에 하나뿐인 변수에 있었다(2026-12-24). 줄 둘이 함께 돌면 뒤의 것이
//     앞의 Chrome 을 지웠고, 메인 스레드에서 물은 깃발은 줄의 것이 아니라 ⏹ 가 듣지 않았고, 그림을 받는 동안 화면이 굳었다.
//     'web' 은 맥에 없는 내장 브라우저를 찾다가 늘 실패했다 — Asked 는 그것이 처음 값이었다.
// ═════════════════════════════════════════════════════════════════════════
#include "core/Common.h"
#include "core/HanishikiBackend.h"
#include "platforms/RealChromeCrawler.h"
#include "utils/FileHelper.h"
#include "utils/HttpClient.h"

#include <QCryptographicHash>
#include <QDeadlineTimer>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QHash>
#include <QJsonArray>
#include <QJsonObject>
#include <QPointer>
#include <QProcess>
#include <QRegularExpression>
#include <QSemaphore>
#include <QSet>
#include <QStandardPaths>
#include <QThread>
#include <QUrl>
#include <atomic>
#include <functional>
#include <memory>

namespace {

constexpr qint64 kLimitMs = 30 * 60 * 1000;   // 한 판의 상한
constexpr int kGraceMs = 8000;                // 멈춘 뒤, 이미 열린 페이지를 저장하는 데 쓸 수 있는 시간

// ── 어디를 열고 무슨 이름으로 남기나 ─────────────────────────────────────
struct Plan {
    QUrl url;
    QString name;          // 폴더 · 파일 이름의 바탕 — 대상 칸의 글 그대로(예전과 같은 자리에 쌓이게)
    QString page;          // 프로필이 아닌 페이지면 파일 이름 끝에 붙는 말("_likes") — 같은 이름에 쓰면 프로필의 파일을 덮는다
    bool partly = false;   // 고른 종류를 페이지 하나로는 다 받을 수 없다
    QString trouble;       // 시작할 수 없는 까닭
};

Plan planFor(const QString &platform, const QJsonObject &config)
{
    Plan p;
    const QString type = config["type"].toString();
    p.name = config["target"].toString().trimmed();
    if (p.name.isEmpty() && platform == "instagram") p.name = config["username"].toString().trimmed();
    if (p.name.isEmpty() && platform == "discord") {
        p.name = config["server"].toString().trimmed();
        if (const QString channel = config["channel"].toString().trimmed(); !channel.isEmpty()) p.name += "/" + channel;
    }
    if (p.name.isEmpty()) {
        p.trouble = "대상이 비어 있습니다 — 받을 계정이나 주소를 넣고 다시 시작하십시오";
        return p;
    }

    const QString who = p.name.startsWith('@') ? p.name.mid(1) : p.name;
    QString host, path;
    QStringList sites;     // 이 이름의 주소를 통째로 넣었으면 그 주소를 연다
    if (platform == "twitter") {
        static const QHash<QString, QString> kTabs = {{"likes", "likes"}, {"following", "following"}, {"followers", "followers"},
                                                      {"media", "media"}, {"replies", "with_replies"}, {"highlights", "highlights"}};
        host = "x.com";
        sites << "x.com" << "twitter.com";
        path = who;
        if (kTabs.contains(type)) { path += "/" + kTabs.value(type); p.page = "_" + type; }
    } else if (platform == "bluesky") {
        host = "bsky.app";
        path = "profile/" + who;
    } else if (platform == "instagram") {
        host = "www.instagram.com";
        sites << "instagram.com";
        path = who + "/";
    } else if (platform == "pixiv") {
        host = "www.pixiv.net";
        sites << "pixiv.net";
        path = (type == "illust" ? "artworks/" : "users/") + who;
    } else if (platform == "discord") {
        host = "discord.com";
        path = "channels/" + (who.startsWith('/') ? "@me" + who : who);   // 서버 없이 채널만 — 개인 대화
    } else if (platform == "tumblr") {
        host = who.contains('.') ? who : who + ".tumblr.com";
        sites << "tumblr.com";
    } else if (platform == "spinspin") {
        host = "spin-spin.com";
        path = who;
    } else if (platform == "asked") {
        host = "asked.kr";
        path = who;
    }
    if (sites.isEmpty()) sites << host;

    const QString head = p.name.section('/', 0, 0).toLower();
    bool given = p.name.contains("://");
    for (const QString &s : sites)
        if (!given && p.name.contains('/') && !s.isEmpty() && (head == s || head.endsWith("." + s))) {
            given = true;                     // 'asked.kr/이름' 처럼 http 없이 넣었다
            p.url = QUrl("https://" + p.name);
        }
    if (given) {
        if (p.url.isEmpty()) p.url = QUrl(p.name);
        p.page.clear();
    } else {
        p.url.setScheme("https");
        p.url.setHost(host);
        p.url.setPath("/" + path, QUrl::DecodedMode);
    }
    if (!p.url.isValid() || p.url.host().isEmpty() || (p.url.scheme() != "https" && p.url.scheme() != "http"))
        p.trouble = QString("열 수 있는 주소가 아닙니다: %1").arg(p.name);
    static const QSet<QString> kWhole = {"", "posts", "tweets", "tweets_api", "profile", "messages", "user", "illust"};
    p.partly = p.page.isEmpty() && !kWhole.contains(type);
    return p;
}

// 계정의 로그인 쿠키(첫 계정의 것). 사이트의 이름에만 걸어, 다른 곳으로는 나가지 않는다
QJsonArray loginCookies(const QString &platform, const QJsonObject &config)
{
    QJsonArray out;
    const auto put = [&out](const QString &name, const QString &value, const QString &domain) {
        if (name.isEmpty() || value.isEmpty()) return;
        out.append(QJsonObject{{"name", name}, {"value", value}, {"domain", domain}, {"path", "/"}, {"secure", true}, {"httpOnly", false}});
    };
    const QJsonObject account = config["accounts"].toArray().first().toObject();
    const auto secret = [&](const QString &key) {
        const QString own = account[key].toString();
        return own.isEmpty() ? config[key].toString() : own;
    };
    if (platform == "twitter") {
        for (const QString &domain : {QStringLiteral(".x.com"), QStringLiteral(".twitter.com")}) {
            put("auth_token", account["auth_token"].toString(), domain);
            put("ct0", account["ct0"].toString(), domain);
        }
    } else if (platform == "instagram") {
        put("sessionid", secret("sessionId"), ".instagram.com");
    } else if (platform == "pixiv") {
        put("PHPSESSID", secret("sessionId"), ".pixiv.net");
    } else if (platform == "asked" || platform == "spinspin") {
        for (const QString &part : secret("cookie").split(';', Qt::SkipEmptyParts)) {
            const int eq = part.indexOf('=');
            if (eq > 0) put(part.left(eq).trimmed(), part.mid(eq + 1).trimmed(), platform == "asked" ? ".asked.kr" : ".spin-spin.com");
        }
    }
    return out;
}

// 폴더 · 페이지 파일의 이름. '.' · '..' 만은 그대로 두지 않는다(유닉스 이름을 쓰는 설정에서 저장 폴더 밖이 된다)
QString safeName(const QString &name, int most)
{
    const QString n = FileHelper::sanitizeFilename(name, most);
    return n == "." || n == ".." ? "_" + n : n;
}

QString shortHash(const QString &text, int digits)
{
    return QString::fromLatin1(QCryptographicHash::hash(text.toUtf8(), QCryptographicHash::Sha1).toHex().left(digits));
}

QString nameToday(const QUrl &url)   // 예전부터 쓰는 이름 — 주소의 마지막 토막
{
    const QString n = url.fileName();
    return n.isEmpty() || n.contains('.') ? n : n + ".jpg";
}

// 그림 · 영상의 파일 이름. 예전과 같아야 이미 받은 것을 다시 받지 않는다.
//   주소는 남의 페이지에서 온 글이다 — 풀어 놓은 '/' · 맨 앞의 '.' '-' · 보이지 않는 글자가 경로나 명령으로 새지 않게 한다.
//   ★ 이름으로 못 쓸 것(빈 것 · 너무 긴 것)은 주소에서 뽑아 짓는다. 예전의 'media_<순번>' 은 판마다 다른 그림을 가리켜, 다음 판의 새 그림이
//     '이미 있다' 로 빠졌다.
QString mediaName(const QUrl &url)
{
    static const QRegularExpression kExt("\\.[A-Za-z0-9]{1,5}$");
    QString n = nameToday(url);
    n.removeIf([](QChar c) { return c.category() == QChar::Other_Control || c.category() == QChar::Other_Format; });
    if (n.isEmpty() || n.size() > 104 || n.toUtf8().size() > 200) {
        const QString ext = kExt.match(n).captured();
        n = "media_" + shortHash(url.toString(QUrl::FullyEncoded), 16) + (ext.isEmpty() ? QStringLiteral(".jpg") : ext);
    }
    n = FileHelper::sanitizeFilename(n);
    return n.startsWith('.') || n.startsWith('-') ? "_" + n : n;
}

// 열려던 페이지 대신 로그인 화면으로 넘어갔나
bool sentToLogin(const QUrl &asked, const QString &now)
{
    static const QRegularExpression kLogin("(^|/)(login|log-in|signin|sign-in|sign_in)(/|\\.|$)", QRegularExpression::CaseInsensitiveOption);
    return kLogin.match(QUrl(now).path()).hasMatch() && !kLogin.match(asked.path()).hasMatch();
}

// ── 페이지에서 도는 것 ───────────────────────────────────────────────────
// 지금 붙어 있는 그림 · 영상의 주소. 조각으로 오는 영상(blob · m3u8)은 파일이 아니라 세기만 한다
const char kLook[] = R"JS(
    const urls = new Set();
    let streams = 0;
    const look = () => {
        const add = s => { try { const u = new URL(s, document.baseURI); if (/^https?:$/.test(u.protocol)) urls.add(u.href); } catch (e) {} };
        document.querySelectorAll('img').forEach(im => {
            const s = (im.src || im.dataset.src || '').replace(/&name=\w+/, '&name=orig').replace(/\?name=\w+/, '?name=orig');
            if (s && !s.startsWith('data:') && ((im.naturalWidth || im.width) > 100 || s.includes('media'))) add(s);
        });
        let n = 0;
        document.querySelectorAll('video source, video[src]').forEach(v => {
            if (/^blob:|\.m3u8(\?|$)/.test(v.src)) n++; else if (v.src) add(v.src);
        });
        streams = Math.max(streams, n);
    };
)JS";

// 한 화면씩 바닥까지(한 번에 스무 화면 남짓). ★ 예전에는 바닥으로 바로 뛰었다 — 화면에서 벗어난 글을 지우는 사이트(X)는 끝에 남은 몇 개의
//   그림만 받았다. 내리면서 그때그때 적는다. 최소화된 창은 그리지 않아 '보일 때 불러오기' 와 scroll 알림이 오지 않으므로 그것도 대신 한다
//   (RealChromeCrawler 의 __hkTickIO).
const char kWalk[] = R"JS(
    const sleep = ms => new Promise(r => setTimeout(r, ms));
    const root = document.scrollingElement || document.documentElement;
    const tick = async () => {
        let n = 0;
        try { if (typeof window.__hkTickIO === 'function') n = window.__hkTickIO({carousel: true}); } catch (e) {}
        if (n) await sleep(300);
    };
    await tick();
    look();
    let atEnd = false;
    for (let i = 0; i < 20 && !atEnd; i++) {
        const y = window.scrollY;
        window.scrollTo({top: y + Math.max(200, Math.floor(window.innerHeight * 0.9)), behavior: 'instant'});
        atEnd = Math.abs(window.scrollY - y) < 1;
        if (document.visibilityState === 'hidden') document.dispatchEvent(new Event('scroll', {bubbles: true}));
        await sleep(120);
        await tick();
        look();
    }
    return {height: root.scrollHeight, atEnd: atEnd && document.readyState === 'complete', href: location.href, urls: [...urls], streams};
)JS";

const char kPage[] = R"JS(
    look();
    const type = document.doctype, body = document.body;
    return {type: type ? new XMLSerializer().serializeToString(type) : '', html: document.documentElement.outerHTML,
            blank: !body || (!body.innerText.trim() && !document.querySelector('img, video, canvas, svg, iframe')),
            href: location.href, urls: [...urls], streams};
)JS";

const char kWhere[] = R"JS(
    const n = performance.getEntriesByType('navigation')[0];
    return {href: location.href, status: (n && n.responseStatus) || 0};
)JS";

QString script(const char *body, bool looks)
{
    return QStringLiteral("(async () => {\n") + (looks ? QString::fromUtf8(kLook) : QString()) + QString::fromUtf8(body) + QStringLiteral("\n})()");
}

// ── 이 판의 Chrome 에 말을 거는 창구(작업 스레드에서 쓴다) ────────────────
//   메인 스레드로 넘기는 것은 공유 포인터와 값뿐이다 — 늦게 불려도 없는 것을 만지지 않는다. 답은 물음마다 제 상자에 받는다. 기다리다 버린 물음의
//   늦은 답이 다음 물음의 답으로 섞이지 않게.
class ChromeLine
{
public:
    using Answer = std::function<void(const QJsonValue &)>;
    using Job = std::function<void(RealChromeCrawler *, const Answer &)>;

    ChromeLine(HanishikiBackend *backend, const QString &platform, const std::function<void(RealChromeCrawler *)> &setUp)
        : m_backend(backend), m_platform(platform), m_main(std::make_shared<Main>())
    {
        m_clock.start();
        QMetaObject::invokeMethod(backend, [backend, m = m_main, setUp]() {
            if (m->over) return;
            m->chrome = new RealChromeCrawler(backend, backend);
            setUp(m->chrome);
        }, Qt::QueuedConnection);
    }
    ~ChromeLine() { close(); }

    bool late() const { return m_clock.hasExpired(kLimitMs); }
    bool wanted() const { return m_backend->runWanted(m_platform) && !late(); }

    // 메인 스레드에 일 하나를 시키고 답을 기다린다. 답이 없으면(시간이 지났다 · 멈췄다) Undefined
    //   afterStop — 멈춘 뒤에도 잠깐은 기다린다(이미 열린 페이지를 저장하는 일)
    QJsonValue ask(int secs, const Job &job, bool afterStop = false)
    {
        struct Box { QSemaphore ready; QJsonValue value{QJsonValue::Undefined}; bool given = false; };
        const auto box = std::make_shared<Box>();
        if (!goOn(afterStop)) return QJsonValue::Undefined;
        QMetaObject::invokeMethod(m_backend, [m = m_main, box, job]() {
            const Answer give = [box](const QJsonValue &v) {
                if (box->given) return;
                box->given = true;
                box->value = v;
                box->ready.release();
            };
            if (m->over || !m->chrome) give(QJsonValue::Undefined); else job(m->chrome, give);
        }, Qt::QueuedConnection);
        for (const QDeadlineTimer end(secs * 1000); !box->ready.tryAcquire(1, 100); )
            if (end.hasExpired() || !goOn(afterStop)) return QJsonValue::Undefined;
        return box->value;
    }

    QJsonObject run(const QString &js, int secs, bool afterStop = false)   // 페이지에서 돌리고 돌려준 것을 받는다
    {
        return ask(secs, [js](RealChromeCrawler *c, const Answer &give) {
            c->ensureActive();
            c->evaluate(js, [c = QPointer<RealChromeCrawler>(c), give](const QJsonValue &v) {
                QJsonObject o = v.toObject();
                if (c && !o.isEmpty()) o["said"] = c->dialogText();
                give(o);
            });
        }, afterStop).toObject();
    }

    bool pause(int ms)   // 쉰다. 멈추면 바로 돌아온다(false)
    {
        for (const QDeadlineTimer end(ms); wanted() && !end.hasExpired(); ) QThread::msleep(50);
        return wanted();
    }

    // Chrome 을 끄고, 정말 끝날 때까지 여기서 기다린다 — 다음 차례의 Chrome 이 같은 포트 · 프로필을 쓴다. 메인 스레드는 세우지 않는다.
    //   돌아온 뒤에는 이 판의 어떤 것도 메인 스레드에서 돌지 않는다.
    void close()
    {
        if (m_main->over.exchange(true)) return;      // 아직 줄 서 있는 일은 이제 아무것도 하지 않는다
        const auto gone = std::make_shared<QSemaphore>(0);
        QMetaObject::invokeMethod(m_backend, [m = m_main, gone]() {
            RealChromeCrawler *c = m->chrome;
            if (!c) { gone->release(); return; }
            c->stop([gone]() { gone->release(); });
            c->deleteLater();
        }, Qt::QueuedConnection);
        // 앱이 끝나는 중이면 메인 스레드가 이 일을 하지 않는다 — Chrome 은 백엔드가 지워질 때 함께 꺼진다
        for (int i = 0; i < 60 && !Common::appQuitting(); ++i)
            if (gone->tryAcquire(1, 100)) return;
    }

private:
    struct Main {
        QPointer<RealChromeCrawler> chrome;           // 메인 스레드에서만 만진다
        std::atomic<bool> over{false};
    };
    bool goOn(bool afterStop)
    {
        if (Common::appQuitting()) return false;
        if (wanted()) return true;
        if (m_grace.isForever()) m_grace.setRemainingTime(kGraceMs);
        return afterStop && !m_grace.hasExpired();
    }

    HanishikiBackend *m_backend;
    const QString m_platform;
    const std::shared_ptr<Main> m_main;
    QElapsedTimer m_clock;
    QDeadlineTimer m_grace{QDeadlineTimer::Forever};
};

} // namespace

// 부르는 쪽이 이 플랫폼의 자리를 이미 쥐고 있다. 멈춘 판은 끝 상태를 알리지 않고 돌아간다('중단됨' 은 판의 끝 처리가 보낸다)
void HanishikiBackend::runRealChromeCollection(const QJsonObject &config)
{
    const QString platform = config["platform"].toString();
    const auto fail = [&](const QString &why) {
        log(why, "error", platform);
        updateStats(0, 0, "오류", platform);
    };
    const Plan plan = planFor(platform, config);
    if (!plan.trouble.isEmpty()) { fail(plan.trouble); return; }

    // 차례 — 한 번에 하나. 포트와 프로필 폴더가 하나이고, 긴 페이지는 메모리를 1GB 넘게 쓴다
    struct Turn {
        QSemaphore &slot;
        bool held = false;
        bool take(int ms) { return held = slot.tryAcquire(1, ms); }
        ~Turn() { if (held) slot.release(); }
    } turn{m_realChromeSlot};
    if (!turn.take(0)) {
        log("다른 대상이 실제 Chrome 을 쓰고 있어 차례를 기다립니다", "info", platform);
        updateStats(0, 0, "차례 기다리는 중", platform);
        while (runWanted(platform) && !turn.take(200)) {}
    }
    if (!turn.held || !runWanted(platform)) {
        noteRunNeverStarted();
        return;
    }

    QString root = config["path"].toString();
    if (root.startsWith('~')) root.replace(0, 1, QDir::homePath());
    const QString dir = root + "/" + platform + "/" + safeName(plan.name, 50);
    log("═══ 실제 Chrome 모드 ═══", "success", platform);
    if (config["method"].toString() == "web")
#ifdef Q_OS_LINUX
        log("이 판에서는 '브라우저 · 웹 크롤' 방식도 실제 Chrome 으로 받습니다", "info", platform);
#else
        log("맥에서는 '브라우저 · 웹 크롤' 방식도 실제 Chrome 으로 받습니다", "info", platform);
#endif
    log("URL: " + plan.url.toDisplayString(), "info", platform);
    log("저장: " + dir, "info", platform);
    if (platform == "asked")
        log("이 방식은 페이지와 그 그림만 저장합니다 — 질문 · 답의 장부(엑셀)는 'API' 방식이 만듭니다", "info", platform);
    else if (plan.partly)
        log("이 방식은 페이지 하나만 저장합니다 — 고른 종류를 모두 받으려면 'API' 방식을 쓰십시오", "warning", platform);

    // 1) 띄우기
    bool ownProfile = config["useUserProfile"].toBool(false);
#ifdef Q_OS_MACOS
    // ★ 사용자의 Chrome 이 이미 떠 있으면 같은 프로필을 둘이 쓸 수 없어 CDP 가 답하지 않는다 → 전용 프로필로 한다
    if (ownProfile) {
        QProcess pgrep;
        pgrep.start("/usr/bin/pgrep", {"-f", "Google Chrome.app/Contents/MacOS/Google Chrome"});
        if (pgrep.waitForFinished(2000) && !pgrep.readAllStandardOutput().trimmed().isEmpty()) {
            log("⚠ 사용자 Chrome 이미 실행 중 — 락 충돌 회피 위해 전용 프로필로 자동 전환", "warning", platform);
            log("  (사용자 본인 프로필 쓰려면 Chrome 완전 종료 후 다시 시작)", "info", platform);
            ownProfile = false;
        }
    }
#elif defined(Q_OS_LINUX)
    // ★ 우분투 — 내 Chrome 의 프로필은 쓸 수 없다. Chrome 136 부터 기본 프로필의 원격 조종을 막아, 띄워도 CDP 가 답하지 않는다.
    //   화면에서는 감추지만 맥에서 옮겨 온 설정에 켜져 있을 수 있다
    if (ownProfile) {
        log("이 판에서는 내 Chrome 프로필로 받을 수 없습니다(Chrome 이 기본 프로필의 조종을 막습니다) — 전용 프로필로 받고, 로그인은 계정에 넣은 값으로 합니다",
            "warning", platform);
        ownProfile = false;
    }
#endif
    // 계정의 프록시는 이 스레드에만 걸려 있다 — 여기서 풀어 넘긴다. 있어야 하는데 못 구하면 Chrome 은 뜨지 않는다(직접 연결로 새지 않게)
    const bool proxied = Common::proxyEnabled();
    const QString relay = proxied ? Common::proxyLocalRelayUrl() : QString();
    if (!relay.isEmpty()) log("🔒 Chrome 도 계정의 프록시로 내보냅니다", "info", platform);
    // 캡처 Chrome 들과 다른 포트 · 다른 폴더. 이름의 앞부분은 같아야 한다 — 남은 Chrome 을 치우는 곳이 그것으로 찾는다
    const int port = capturePortFor("realchrome");
    const QString profile = QStandardPaths::writableLocation(QStandardPaths::AppDataLocation) + "/chrome_capture_profile_realchrome";
    QDir().mkpath(profile);
    updateStats(0, 0, "Chrome 여는 중", platform);
    ChromeLine chrome(this, platform, [=](RealChromeCrawler *c) {
        c->setUseUserProfile(ownProfile);
        c->setDebugPort(port);
        c->setUserDataDir(profile);
        c->setProxyServer(relay, proxied);
        c->setResponseSaveDir(dir + "/api_responses");
        c->setDismissDialogs(true);
    });
    using Answer = ChromeLine::Answer;
    const auto told = [](RealChromeCrawler *c, const Answer &give) {   // 됐나 · 안 됐으면 까닭
        return [c = QPointer<RealChromeCrawler>(c), give](bool ok) { give(QJsonObject{{"ok", ok}, {"why", c ? c->problem() : QString()}}); };
    };
    const auto reason = [](const QJsonObject &o, const QString &silent) {
        const QString why = o["why"].toString();
        return why.isEmpty() ? silent : why;
    };
    const QJsonObject up = chrome.ask(35, [told](RealChromeCrawler *c, const Answer &give) { c->start(told(c, give)); }).toObject();
    if (!up["ok"].toBool()) {
        if (runWanted(platform)) fail("실제 Chrome 시작 실패 — " + reason(up, "35초 동안 답이 없습니다"));
        return;
    }

    // 2) 로그인 쿠키 → 이동
    if (const QJsonArray cookies = loginCookies(platform, config); !cookies.isEmpty()) {
        log(QString("로그인 쿠키 주입 (%1개)").arg(cookies.size()), "info", platform);
        if (!chrome.ask(10, [cookies](RealChromeCrawler *c, const Answer &give) { c->setCookies(cookies, [give](bool ok) { give(ok); }); }).toBool()
            && runWanted(platform))
            log("로그인 쿠키를 넣지 못했습니다 — 로그인하지 않은 채로 이어 갑니다", "warning", platform);
    }
    updateStats(0, 0, "페이지 여는 중", platform);
    const QString address = plan.url.toString(QUrl::FullyEncoded);
    const QJsonObject open = chrome.ask(90, [told, address](RealChromeCrawler *c, const Answer &give) { c->navigate(address, told(c, give)); }).toObject();
    if (!open["ok"].toBool()) {
        if (runWanted(platform)) fail("페이지 이동 실패 — " + reason(open, "90초 동안 열리지 않습니다"));
        return;
    }
    log("페이지 로드 시작 — 5초 대기", "info", platform);
    chrome.pause(5000);

    // 3) 제대로 된 페이지인가. ★ 예전에는 보지 않았다 — 없는 페이지(404) · 로그인 화면이 '완료' 로 저장되고, 전에 받은 온전한 것을 덮었다
    QJsonObject at;
    for (int i = 0; i < 3 && at.isEmpty(); ++i) {     // 페이지가 스스로 옮겨 가는 순간이면 답이 없다 — 다시 묻는다
        if (i > 0) chrome.pause(1000);
        at = chrome.run(script(kWhere, false), 10, true);
    }
    QString spoken;                                   // 페이지가 알림 창으로 한 말
    const auto hear = [&](const QJsonObject &o) {
        const QString s = o["said"].toString().simplified().left(200);
        if (s.isEmpty() || s == spoken) return;
        spoken = s;
        log("페이지의 알림: " + s, "warning", platform);
    };
    hear(at);
    const auto wrongPage = [&](const QString &href) {
        if (!sentToLogin(plan.url, href)) return false;
        fail("로그인 화면으로 넘어가 저장하지 않았습니다 — 계정의 로그인 값을 새로 넣거나 'API' 방식을 쓰십시오");
        return true;
    };
    if (at.isEmpty()) {
        if (runWanted(platform)) fail("페이지가 답하지 않습니다 — 잠시 뒤 다시 시작해 보십시오");
        return;
    }
    if (const int status = at["status"].toInt(); status >= 400) {
        fail(QString("페이지를 열 수 없습니다 (HTTP %1)%2").arg(status).arg(status == 404 ? QStringLiteral(" — 대상의 이름을 확인하십시오") : QString()));
        return;
    }
    if (wrongPage(at["href"].toString())) return;

    // 4) 스크롤
    QStringList media;
    QSet<QString> known;
    int streams = 0;
    const auto gather = [&](const QJsonObject &o) {
        for (const QJsonValue &v : o["urls"].toArray())
            if (const QString u = v.toString(); !known.contains(u)) { known.insert(u); media << u; }
        streams = qMax(streams, o["streams"].toInt());
    };
    const int most = qMax(0, config["maxScrolls"].toInt(30));
    int scrolled = 0, still = 0, deaf = 0;
    double height = -1;
    QString href = at["href"].toString();
    while (scrolled < most && still < 4 && deaf < 3 && chrome.wanted()) {
        const QJsonObject step = chrome.run(script(kWalk, true), 30);
        if (step.isEmpty()) {
            ++deaf;
        } else {
            deaf = 0;
            ++scrolled;
            gather(step);
            hear(step);
            href = step["href"].toString();
            updateStats(0, 0, QString("스크롤 %1/%2").arg(scrolled).arg(most), platform);
            still = step["atEnd"].toBool() && step["height"].toDouble() == height ? still + 1 : 0;
            height = step["height"].toDouble();
        }
        chrome.pause(2000);
    }
    if (chrome.late()) log("30분이 지나 여기까지만 받습니다", "warning", platform);
    else if (deaf >= 3) log("페이지가 답하지 않아 스크롤을 그만둡니다", "warning", platform);
    bool whole = chrome.wanted() && deaf < 3;         // 끝까지(또는 정한 횟수만큼) 내려 보았나
    log(QString("스크롤 완료 (%1회)").arg(scrolled), "success", platform);

    // 5) 그려진 페이지
    const QJsonObject page = chrome.run(script(kPage, true), 20, true);
    whole = whole && chrome.wanted();
    chrome.close();                                   // 받는 동안은 Chrome 이 필요 없다 — 메모리를 먼저 돌려준다
    gather(page);
    hear(page);
    if (wrongPage(page["href"].toString(href))) return;
    const QString file = dir + "/captures/" + safeName(plan.name, 60) + plan.page + ".html";
    const QString fileName = QFileInfo(file).fileName();
    bool saved = false;
    if (page.isEmpty() || page["blank"].toBool()) {
        if (runWanted(platform)) log(page.isEmpty() ? "페이지의 내용을 받지 못했습니다" : "빈 페이지라 저장하지 않았습니다", "error", platform);
    } else if (!whole && QFile::exists(file)) {
        log(QString("끝까지 보지 못한 페이지라, 전에 받은 %1 을 그대로 둡니다").arg(fileName), "warning", platform);
    } else {
        // 문서 형식(doctype)을 함께 적는다 — 빠지면 브라우저가 옛 방식으로 그려 모양이 어긋난다
        QString from = address;
        from.replace("--", "%2D%2D");                 // 주석이 주소 안에서 닫히지 않게
        const QString html = page["type"].toString() + "\n<!-- source: " + from + " -->\n<!-- captured: "
                             + Common::jstNow().toString(Qt::ISODate) + " -->\n" + page["html"].toString();
        QString why;
        saved = Common::writeFileAtomic(file, html.toUtf8(), &why);
        if (saved) {
            FileHelper::setDownloadMeta(file, address);
            log(QString("✅ 페이지 캡쳐: %1 (%2KB)").arg(fileName).arg(html.size() / 1024), "success", platform);
        } else {
            log(QString("페이지를 저장하지 못했습니다: %1 — %2").arg(fileName, why), "error", platform);
        }
    }
    const int pages = saved ? 1 : 0;

    // 6) 그림 · 영상
    int got = 0, had = 0, lost = 0, left = 0;
    const bool wantMedia = config["downloadMedia"].toBool(true) && config["media"].toBool(true);
    if (!wantMedia) {
        log("'미디어 다운로드' 를 꺼 두어 페이지만 저장합니다", "info", platform);
    } else if (media.isEmpty()) {
        log("미디어 URL 없음", "warning", platform);
    } else {
        const QString folder = dir + "/media";
        const auto flag = runFlag(platform);
        HttpClient http;
        http.setRunFlag(flag.get());
        const QMap<QString, QString> headers = {{"Referer", plan.url.toString(QUrl::RemoveUserInfo | QUrl::RemovePath | QUrl::RemoveQuery
                                                                               | QUrl::RemoveFragment) + "/"}};
        QHash<QString, QString> used;                 // 이 판에서 쓴 이름 → 그 주소(물음표 앞까지)
        if (chrome.wanted()) QDir().mkpath(folder);
        for (int i = 0; i < media.size(); ++i) {
            if (!chrome.wanted()) { left = media.size() - i; break; }
            updateStats(pages, got, QString("다운로드 %1/%2").arg(i + 1).arg(media.size()), platform);
            const QUrl url(media[i]);
            const QString place = url.toString(QUrl::RemoveQuery | QUrl::RemoveFragment);
            QString name = mediaName(url);
            // ★ 다른 주소가 이 판에서 같은 이름을 썼으면 이름을 가른다 — 예전에는 뒤의 것이 '이미 있다' 로 빠졌다
            if (const auto it = used.constFind(name.toCaseFolded()); it != used.constEnd()) {
                const QString mark = "_" + shortHash(it.value() == place ? media[i] : place, 8);
                const int dot = name.lastIndexOf('.');
                name.insert(dot > 0 ? dot : name.size(), mark);
            }
            used.insert(name.toCaseFolded(), place);
            const QString path = folder + "/" + name, before = nameToday(url);
            const auto there = [](const QString &f) { const QFileInfo i(f); return i.isFile() && i.size() > 0; };
            if (there(path) || (!before.contains('/') && !before.isEmpty() && there(folder + "/" + before) && !used.contains(before.toCaseFolded()))) {
                ++had;
                continue;
            }
            const HttpClient::DownloadResult r = http.downloadFileEx(media[i], path, headers);
            // 그림 자리에 온 웹 페이지(로그인 · 오류 화면)는 그림이 아니다 — 남기면 다음 판이 '이미 있다' 로 넘긴다
            const bool isPage = r.success && r.contentType.startsWith("text/html", Qt::CaseInsensitive);
            if (isPage) QFile::remove(path);
            if (r.success && !isPage) { ++got; continue; }
            if (!chrome.wanted()) { left = media.size() - i; break; }
            const QString why = isPage ? QStringLiteral("그림이 아니라 웹 페이지가 왔다") : r.statusCode > 0 ? QString("HTTP %1").arg(r.statusCode)
                                                                                                            : QStringLiteral("연결 실패");
            if (++lost <= 5) log(QString("받지 못했습니다 (%1): %2").arg(why, media[i].left(200)), "warning", platform);
        }
    }
    if (streams > 0) log(QString("조각으로 오는 영상 %1개는 이 방식으로 받을 수 없습니다").arg(streams), "warning", platform);
    if (lost > 0) log(QString("미디어 %1개를 받지 못했습니다 — 다시 시작하면 그것만 받습니다").arg(lost), "warning", platform);
    if (left > 0) log(QString("미디어 %1개가 남았습니다 — 다시 시작하면 이어서 받습니다").arg(left), "warning", platform);
    if (!runWanted(platform)) { updateStats(pages, got, "마무리 중", platform); return; }
    if (saved)
        log(QString("✅ 실제 Chrome 완료: 페이지 1개 · 미디어 %1개%2").arg(got).arg(had > 0 ? QString(" (이미 있던 것 %1개)").arg(had) : QString()),
            "success", platform);
    updateStats(pages, got, saved ? "완료" : "오류", platform);
}
