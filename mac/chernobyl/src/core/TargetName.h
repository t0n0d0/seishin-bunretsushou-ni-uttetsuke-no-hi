#pragma once
// ═══════════════════════════════════════════════════════════════════════════
// 대상 칸의 글(이름 · '@이름' · 주소)에서 이름만 꺼낸다 — 수집기와 '한 자리 한 판'(collectPlace)이 함께 쓴다.
//
//   ★ 저마다 읽었더니(검토 19회차) 브라우저가 주는 주소를 거절하거나(https://이름.fanbox.cc/) 엉뚱한 대상으로 읽었고
//     (https://www.tumblr.com/이름 → 'www'), 이름으로 한 번 · 주소로 한 번 넣은 같은 대상을 두 판이 한 폴더에 나란히 받았다.
//   화면의 _targetFromText(index.html)도 같은 규칙이다 — 시험이 같은 표(akashi/tests/fixtures/targets.json)로 둘을 본다.
//   화면 · 네트워크를 모르므로 단위 시험이 그대로 쓴다.
// ═══════════════════════════════════════════════════════════════════════════
#include <QDir>
#include <QHash>
#include <QJsonArray>
#include <QJsonObject>
#include <QRegularExpression>
#include <QString>
#include <QStringList>

// 그 사이트의 주소인데 이름이 없으면(첫 화면 · 글 하나의 주소) 빈 글 — 부르는 쪽이 대상을 넣으라고 말한다.
//   픽시브는 번호라 여기서 읽지 않는다(작품 · 소설의 주소는 수집기가 따로 읽는다). 모르는 사이트의 주소는 그대로 돌려준다.
inline QString targetName(const QString &platform, const QString &text)
{
    QString t = text.trimmed();
    if (platform == QLatin1String("pixiv") || platform == QLatin1String("discord")) return t;
    // 1 = 호스트 · 2 = 그 뒤의 길. 'https://' 없이 넣은 것은 아래에서 그 사이트의 호스트일 때만 주소로 본다(블루스카이 핸들 · 이름에도 점이 든다)
    static const QRegularExpression address(QStringLiteral("^(https?://)?([a-z0-9_.-]+\\.[a-z]+)(?:/([^?#]*))?(?:[?#].*)?$"),
                                            QRegularExpression::CaseInsensitiveOption);
    if (const auto m = address.match(t); m.hasMatch()) {
        const bool web = !m.captured(1).isEmpty();
        QString host = m.captured(2).toLower();
        for (const char *front : {"www.", "m.", "mobile."})
            if (host.startsWith(QLatin1String(front))) { host.remove(0, int(qstrlen(front))); break; }
        QStringList path = m.captured(3).split(QLatin1Char('/'), Qt::SkipEmptyParts);
        for (QString &part : path) part.replace(QLatin1String("%40"), QLatin1String("@"));
        const auto first = [&path]() { return path.value(0).toLower(); };

        if (platform == QLatin1String("fanbox") || platform == QLatin1String("tumblr")) {
            const QString site = platform == QLatin1String("fanbox") ? QStringLiteral("fanbox.cc") : QStringLiteral("tumblr.com");
            if (host == site || host == "api." + site) {
                while (platform == QLatin1String("tumblr") && QStringList{"dashboard", "blog", "view"}.contains(first())) path.removeFirst();
                t = path.value(0);
            } else if (host.endsWith("." + site)) {
                t = host.chopped(site.size() + 1);            // 이름.fanbox.cc · 이름.tumblr.com
            }
        } else if (platform == QLatin1String("bluesky")) {
            // ★ 'bsky.app' 은 블루스카이 공식 계정의 핸들이기도 하다 — 'https://' 나 '/profile/' 이 있어야 주소다
            if (first() == QLatin1String("profile")) t = path.value(1);
            else if (web) t.clear();
        } else {
            static const QHash<QString, QString> sites = {{"x.com", "twitter"}, {"twitter.com", "twitter"}, {"instagram.com", "instagram"},
                                                          {"spin-spin.com", "spinspin"}, {"asked.kr", "asked"}};
            // 이름이 아닌 첫 칸 — 글 하나 · 찾기 · 설정의 주소다
            static const QStringList notNames[] = {{"i", "home", "search", "hashtag", "explore", "intent"},
                                                   {"p", "reel", "reels", "tv", "explore", "accounts", "direct"}};
            const bool twitter = platform == QLatin1String("twitter"), instagram = platform == QLatin1String("instagram");
            // 트위터 · 인스타그램은 주소를 바꿔 주는 사이트(fxtwitter.com …)도 길이 같다
            if (sites.value(host) == platform || (web && (twitter || instagram))) {
                if (instagram && first() == QLatin1String("stories")) path.removeFirst();
                else if ((twitter && notNames[0].contains(first())) || (instagram && notNames[1].contains(first()))) path.clear();
                t = path.value(0);
            }
        }
    }
    while (t.startsWith(QLatin1Char('@'))) t.remove(0, 1);
    while (t.endsWith(QLatin1Char('/'))) t.chop(1);
    return t.trimmed();
}

// 이 판이 쓰는 자리 — 플랫폼 · 저장 경로 · 대상. 같은 자리를 두 판이 함께 받지 않게 한다(HanishikiBackend.cpp 의 PlaceTurn).
//   '@a' · 'a.bsky.social' · 프로필 주소는 같은 계정이다. 대상이 없는 종류(북마크 · 차단 목록)는 종류로 가린다. dir — '~' 를 푼 저장 경로
inline QString collectPlace(const QString &p, const QJsonObject &config, const QString &dir)
{
    const QString type = config["type"].toString();
    QString t = config["target"].toString().trimmed();
    if (t.isEmpty()) t = config["username"].toString().trimmed();
    if (p == QLatin1String("discord")) {
        t = config["server"].toString().trimmed() + QLatin1Char('/') + config["channel"].toString().trimmed();
    } else if (p == QLatin1String("pixiv")) {
        static const QRegularExpression user(QStringLiteral("users/(\\d+)"));
        if (const auto m = user.match(t); m.hasMatch()) t = m.captured(1);
    } else if (p == QLatin1String("twitter") && QStringList{"favoriters", "retweeters", "list", "community"}.contains(type)) {
        // 글 · 리스트 · 커뮤니티의 번호 — 그 번호의 폴더에 받는다(TwitterCollector::collect 와 같은 규칙)
        static const QRegularExpression no(QStringLiteral("/(?:status|lists|communities)/(\\d+)")), other(QStringLiteral("[^0-9]"));
        const auto m = no.match(t);
        t = type + QLatin1Char('_') + (m.hasMatch() ? m.captured(1) : t.remove(other));
    } else {
        t = targetName(p, t);
    }
    if (p == QLatin1String("bluesky")) {
        if (t.isEmpty()) t = targetName(p, config["accounts"].toArray().at(0).toObject()["handle"].toString());   // 빈 칸 = 첫 계정의 것(BlueskyCollector::collect)
        t = t.toLower();
        if (t.endsWith(QLatin1String(".bsky.social"))) t.chop(12);
    }
    if (t.isEmpty()) t = QStringLiteral("· ") + type;
    return p + QLatin1Char('\n') + QDir::cleanPath(dir).normalized(QString::NormalizationForm_C) + QLatin1Char('\n') + t.toLower();
}
