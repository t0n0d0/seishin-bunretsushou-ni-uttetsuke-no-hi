// 공통 코드 단위 시험 — 빌드의 Common · FileHelper · HttpClient 오브젝트에 묶어 돌린다(앱 · 네트워크 없음). unit_common.py 가 빌드하고 부른다.
#include <QCoreApplication>
#include <QDateTime>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QMutex>
#include <QSemaphore>
#include <QTemporaryDir>
#include <QTcpServer>
#include <QTcpSocket>
#include <QThread>
#include <QTimeZone>
#include <QProcess>
#include <QXmlStreamReader>
#include <atomic>
#include <csignal>
#include <cstdio>
#include <sys/resource.h>
#include <QCryptographicHash>
#include "core/Common.h"
#include "core/RunTally.h"
#include "core/TargetName.h"
#include "utils/FileHelper.h"
#include "utils/HttpClient.h"
#include "utils/ExcelWriter.h"
#include "utils/SelfRepair.h"
#include "xlsxdocument.h"
#include "xlsxcellrange.h"
#include <algorithm>
#include <functional>
#include <memory>

static int g_fail = 0;
static void check(const char *name, bool ok, const QString &detail = QString())
{
    if (!ok) ++g_fail;
    std::printf("  %s %s%s\n", ok ? "✔" : "✘", name,
                detail.isEmpty() ? "" : qPrintable(QStringLiteral("  — ") + detail));
    std::fflush(stdout);
}

static QJsonObject readMark(const QString &dir, const QString &kind)
{
    QFile f(dir + "/.hanishiki_walk_" + kind + ".json");
    if (!f.open(QIODevice::ReadOnly)) return QJsonObject();
    return QJsonDocument::fromJson(f.readAll()).object();
}

static void writeMark(const QString &dir, const QString &kind, const QDateTime &full, int v, qint64 top = 0)
{
    QJsonObject o{{"at", full.toString(Qt::ISODate)}, {"full", full.toString(Qt::ISODate)}, {"v", v}};
    if (top) o["top"] = QString::number(top);
    QFile f(dir + "/.hanishiki_walk_" + kind + ".json");
    if (f.open(QIODevice::WriteOnly)) f.write(QJsonDocument(o).toJson(QJsonDocument::Compact));
}

// 다른 스레드에서 한 걸음을 돌린다 — 표시 기록은 걸음(스레드)마다 따로라 진짜 스레드가 필요하다
template <typename F> static void onThread(F fn)
{
    QThread *t = QThread::create(fn);
    t->start();
    t->wait();
    delete t;
}

static void testWalkMarks(const QString &root)
{
    // 형식 번호는 앱이 쓴 표시에서 읽는다
    const QString d0 = root + "/m0"; QDir().mkpath(d0);
    onThread([&]() { Common::takeCleanWalkMarks(d0, "k_"); Common::putCleanWalkMark(d0, "k_a"); });
    const QJsonObject first = readMark(d0, "k_a");
    const int v = first.value("v").toInt();
    const QDateTime now = QDateTime::currentDateTime();
    check("표시 없이 시작한 걸음 = 끝까지 본 걸음(full = 지금)", v > 0 && QDateTime::fromString(first.value("full").toString(), Qt::ISODate).secsTo(now) < 60, QString::number(v));

    const QDateTime old = now.addDays(-10);

    // 1) 같은 대상을 두 줄로 — 뒤에 시작한 걸음이 앞 걸음의 기록을 지우지 않는다
    {
        const QString d = root + "/m1"; QDir().mkpath(d);
        writeMark(d, "k_a", old, v);
        QSemaphore aTook, bDone;
        std::atomic<bool> armedA{false}, armedB{true};
        QThread *a = QThread::create([&]() {
            armedA = Common::takeCleanWalkMarks(d, "k_").contains("k_a");
            aTook.release();
            bDone.acquire();
            Common::putCleanWalkMark(d, "k_a");   // 일찍 멈춘 판이라 치자 — 앞 표시의 때를 물려받아야 한다
        });
        a->start();
        aTook.acquire();
        onThread([&]() { armedB = Common::takeCleanWalkMarks(d, "k_").contains("k_a"); });
        bDone.release();
        a->wait();
        delete a;
        const QDateTime full = QDateTime::fromString(readMark(d, "k_a").value("full").toString(), Qt::ISODate);
        check("앞 걸음은 표시로 시작 · 뒤 걸음은 표시 없이", armedA && !armedB);
        check("뒤 걸음이 시작해도 앞 걸음은 '끝까지 본 때' 를 물려받는다(지금으로 적지 않는다)",
              full.isValid() && qAbs(full.secsTo(old)) < 5, full.toString(Qt::ISODate));
    }

    // 2) 막힌(drop) 걸음은 다른 걸음이 시작해도 표시를 적지 못한다
    {
        const QString d = root + "/m2"; QDir().mkpath(d);
        writeMark(d, "k_a", old, v);
        QSemaphore aTook, go;
        QThread *a = QThread::create([&]() {
            Common::takeCleanWalkMarks(d, "k_");
            aTook.release();
            go.acquire();
            Common::putCleanWalkMark(d, "k_a");
        });
        a->start();
        aTook.acquire();
        Common::dropCleanWalkMarks(d, "k_");
        onThread([&]() { Common::takeCleanWalkMarks(d, "k_"); });   // 다른 걸음의 시작 — 예전엔 여기서 막힘이 풀렸다
        go.release();
        a->wait();
        delete a;
        check("막힌 걸음은 다른 걸음이 시작한 뒤에도 표시를 적지 않는다", readMark(d, "k_a").isEmpty());
    }

    // 3) 끊긴 판은 읽은 그대로 되돌린다(top 까지) · 다른 걸음은 그 기록을 보지 않는다
    {
        const QString d = root + "/m3"; QDir().mkpath(d);
        writeMark(d, "k_a", old, v, 1234567);
        onThread([&]() {
            check("믿을 만한 표시를 읽었다", Common::takeCleanWalkMark(d, "k_a"));
            check("이 걸음의 top 이 보인다", Common::takenWalkMark(d, "k_a").value("top").toString() == "1234567");
            onThread([&]() { check("다른 걸음에게는 보이지 않는다", Common::takenWalkMark(d, "k_a").isEmpty()); });
            check("끊긴 판은 되돌린다", Common::restoreWalkMark(d, "k_a"));
        });
        const QJsonObject back = readMark(d, "k_a");
        check("되돌린 표시 — top · 끝까지 본 때가 그대로", back.value("top").toString() == "1234567"
              && qAbs(QDateTime::fromString(back.value("full").toString(), Qt::ISODate).secsTo(old)) < 5);
    }

    // 4) 끊긴 걸음의 옛 기록을 다음 걸음이 물려받지 않는다
    {
        const QString d = root + "/m4"; QDir().mkpath(d);
        writeMark(d, "k_a", old, v);
        onThread([&]() { Common::takeCleanWalkMarks(d, "k_"); });      // 표시를 가져간 채 끊김(되돌리지 않음)
        onThread([&]() { Common::takeCleanWalkMarks(d, "k_"); Common::putCleanWalkMark(d, "k_a"); });
        const QDateTime full = QDateTime::fromString(readMark(d, "k_a").value("full").toString(), Qt::ISODate);
        check("끊긴 걸음 뒤 표시 없이 끝까지 본 걸음은 full = 지금", full.isValid() && full.secsTo(QDateTime::currentDateTime()) < 60, full.toString(Qt::ISODate));
    }

    // 5) 오래된 표시 · 다른 형식은 믿지 않는다
    {
        const QString d = root + "/m5"; QDir().mkpath(d);
        writeMark(d, "k_old", now.addDays(-40), v);
        writeMark(d, "k_ver", now.addDays(-1), v + 1);
        const QStringList got = Common::takeCleanWalkMarks(d, "k_");
        check("40일 지난 표시 · 다른 형식은 끝까지 본다", got.isEmpty(), got.join(','));
    }

    check("캡처가 한 판 내내 0개면 막힌 길로 본다", !Common::captureFailuresCount(0, 5) && Common::captureFailuresCount(1, 9) && Common::captureFailuresCount(0, 4));
    check("kind 의 캡처 설정", Common::captureKindCode(QJsonObject{}) == 1
          && Common::captureKindCode(QJsonObject{{"realCapture", false}}) == 0
          && Common::captureKindCode(QJsonObject{{"realCaptureMode", "off"}}) == 0
          && Common::captureKindCode(QJsonObject{{"realCaptureMode", "media"}}) == 2);
}

static void testNames(const QString &root)
{
    const QString parent = root + "/profiles";
    QDir().mkpath(parent + "/Foopa(@abc)");
    check("대소문자만 다른 이름 → 디스크의 이름", FileHelper::reuseExistingName(parent, "foopa(@abc)") == "Foopa(@abc)");
    check("정확히 같은 이름 → 그대로", FileHelper::reuseExistingName(parent, "Foopa(@abc)") == "Foopa(@abc)");
    check("없는 이름 → 그대로", FileHelper::reuseExistingName(parent, "NewOne") == "NewOne");
    check("같은 판에서 뒤에 온 변형 → 앞의 이름", FileHelper::reuseExistingName(parent, "newone") == "NewOne");
}

static void testIntegrity(const QString &root)
{
    const auto put = [&](const QString &name, const QByteArray &data) {
        const QString p = root + "/" + name;
        QFile f(p); if (f.open(QIODevice::WriteOnly)) { f.write(data); f.close(); }
        return p;
    };
    static const char kJpeg1x1[] =
        "/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRof"
        "Hh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAAB"
        "AAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AKp//2Q==";
    QByteArray avif = QByteArray::fromHex("0000001c") + "ftypavif" + QByteArray(240, '\x01');
    QString r = Common::checkFileIntegrity(put("ok.avif", avif));
    check("멀쩡한 AVIF 헤더 → 손상 아님", r.isEmpty(), r);
    r = Common::checkFileIntegrity(put("bad.avif", QByteArray(300, 'x')));
    check("AVIF 도 그림도 아닌 내용 → 손상", r.contains("AVIF"), r);
    r = Common::checkFileIntegrity(put("jpeg.avif", QByteArray::fromBase64(QByteArray(kJpeg1x1))));
    check("이름만 .avif 이고 내용은 JPEG → 손상 아님", r.isEmpty(), r);
    r = Common::checkFileIntegrity(put("bad.jpg", QByteArray(300, 'y')));
    check("깨진 JPEG → 디코딩 실패", r.contains("디코딩"), r);
}

static void testFileTimes(const QString &root)
{
    const QString p = root + "/t.bin";
    { QFile f(p); if (f.open(QIODevice::WriteOnly)) f.write("x"); }
    const qint64 epoch = 1556712000;   // 2019-05-01 12:00:00 UTC
    Common::setFileTimes(p, QDateTime::fromSecsSinceEpoch(epoch, QTimeZone::UTC));
    const QFileInfo fi(p);
    check("수정 날짜 = 글의 시각", fi.lastModified().toSecsSinceEpoch() == epoch);
#ifndef Q_OS_LINUX      // 리눅스에는 만든 날짜를 정하는 길이 없다 — 앱도 수정 날짜만 맞춘다
    check("만든 날짜 = 글의 시각(시간대와 무관 — TZ 를 뉴욕으로 두고 돌린다)", fi.birthTime().toSecsSinceEpoch() == epoch,
          QString::number(fi.birthTime().toSecsSinceEpoch()));
#endif
    // 만든 날짜를 앞으로 옮기는 것도 된다(utime 만으로는 뒤로만 간다)
    Common::setFileTimes(p, QDateTime::fromSecsSinceEpoch(epoch + 86400, QTimeZone::UTC));
#ifdef Q_OS_LINUX
    check("다시 받아 더 새 시각이 되어도 수정 날짜가 따라온다", QFileInfo(p).lastModified().toSecsSinceEpoch() == epoch + 86400);
#else
    check("다시 받아 더 새 시각이 되어도 만든 날짜가 따라온다", QFileInfo(p).birthTime().toSecsSinceEpoch() == epoch + 86400);
#endif
}

// 이 시험은 TZ 를 뉴욕으로 두고 돈다(unit_common.py) — 맥의 시간대와 무관하게 일본 시간인지 본다
static void testJst()
{
    // 2026-01-01 23:30 UTC = 2026-01-02 08:30 JST
    const qint64 e = 1767310200;
    const QString want = QStringLiteral("20260102_083000_");
    check("이름 앞 날짜 — 트위터 글 시각(UTC 로 읽음) → 일본 시간", FileHelper::uploadOrderPrefix(Common::parseISODate("Thu Jan 01 23:30:00 +0000 2026")) == want,
          FileHelper::uploadOrderPrefix(Common::parseISODate("Thu Jan 01 23:30:00 +0000 2026")));
    check("이름 앞 날짜 — 픽시브 글 시각(+09:00) → 그대로", FileHelper::uploadOrderPrefix(Common::parseISODate("2026-01-02T08:30:00+09:00")) == want);
    check("이름 앞 날짜 — 숫자 시각 → 맥의 시간대와 무관", FileHelper::uploadOrderPrefix(e) == want, FileHelper::uploadOrderPrefix(e));
    check("이름 앞 날짜 — 맥의 현지 시각 값이 들어와도 일본 시간", FileHelper::uploadOrderPrefix(QDateTime::fromSecsSinceEpoch(e)) == want);
    check("jstTime 은 같은 순간 · 일본 시간 표시", Common::jstTime(QDateTime::fromSecsSinceEpoch(e)).toSecsSinceEpoch() == e
          && Common::jstTime(QDateTime::fromSecsSinceEpoch(e)).toString("yyyy-MM-dd HH:mm:ss") == "2026-01-02 08:30:00");
    const QDateTime utcNow = QDateTime::currentDateTimeUtc();
    check("jstToday = UTC + 9시간의 날짜", Common::jstToday() == utcNow.addSecs(9 * 3600).date());
}

static void testCaptureName(const QString &root)
{
    // 2026-01-01 23:30 UTC = 2026-01-02 08:30 JST = 2026-01-01 18:30 뉴욕(이 시험의 맥 시간대)
    const QString dir = root + "/captures";
    QDir().mkpath(dir);
    const auto touch = [&](const QString &name) { QFile f(dir + "/" + name + ".html"); if (f.open(QIODevice::WriteOnly)) f.write("x"); };
    const QDateTime tw = Common::parseISODate("Thu Jan 01 23:30:00 +0000 2026");
    const QDateTime px = QDateTime::fromString("2026-01-01T23:30:00+00:00", Qt::ISODate);   // 픽시브의 실제 값(+00:00)
    const QDateTime jst = QDateTime::fromString("2026-01-02T08:30:00+09:00", Qt::ISODate);
    const QDateTime localDt = QDateTime::fromSecsSinceEpoch(1767310200);
    check("캡처 이름 — 처음 받는 글은 일본 시간", FileHelper::captureNameCompat(dir, px, "a1") == "20260102_083000_a1");
    touch("20260101_233000_b2");
    check("캡처 이름 — 픽시브의 예전 UTC 이름을 그대로 쓴다", FileHelper::captureNameCompat(dir, px, "b2") == "20260101_233000_b2");
    check("캡처 이름 — 트위터의 예전 UTC 이름을 그대로 쓴다", FileHelper::captureNameCompat(dir, tw, "b2") == "20260101_233000_b2");
    check("캡처 이름 — 값이 +09:00 이어도 예전 UTC 이름을 찾는다", FileHelper::captureNameCompat(dir, jst, "b2") == "20260101_233000_b2");
    touch("20260101_183000_c3");
    check("캡처 이름 — 맥의 현지 시각으로 적힌 예전 이름도 찾는다", FileHelper::captureNameCompat(dir, localDt, "c3") == "20260101_183000_c3");
    touch("20260102_083000_d4");
    touch("20260101_233000_d4");
    check("캡처 이름 — 새 이름이 이미 있으면 새 이름", FileHelper::captureNameCompat(dir, px, "d4") == "20260102_083000_d4");
    check("캡처 이름 — 시각을 모르면 id 만", FileHelper::captureNameCompat(dir, QDateTime(), "e5") == "e5");
}

// ★ r56 — 캡쳐 배달의 튼튼한 복사 · 저장 디스크 판정 · 합성 카드 표시
static void testRobustCopy(const QString &root)
{
    const QString d = root + "/robust";
    QDir().mkpath(d + "/src");
    const QString src = d + "/src/cap.html";
    QByteArray body;
    body.reserve(3 * 1024 * 1024 + 7);
    for (int i = 0; body.size() < 3 * 1024 * 1024 + 7; ++i) body.append(QByteArray::number(i)).append('\n');
    { QFile f(src); f.open(QIODevice::WriteOnly); f.write(body); }
    const auto readAll = [](const QString &p) { QFile f(p); return f.open(QIODevice::ReadOnly) ? f.readAll() : QByteArray(); };

    QString err;
    const QString dst = d + "/out/a/cap.html";   // 아직 없는 폴더 — 만들어 넣는다
    check("튼튼한 복사 — 없는 폴더를 만들어 같은 바이트로", Common::robustCopyFile(src, dst, &err) && readAll(dst) == body, err);
    check("튼튼한 복사 — .part 를 남기지 않는다", !QFileInfo::exists(dst + ".part"));
    { QFile f(dst); f.open(QIODevice::WriteOnly | QIODevice::Truncate); f.write("<html>card</html>"); }
    err.clear();
    check("튼튼한 복사 — 있던 카드를 진짜로 바꾼다", Common::robustCopyFile(src, dst, &err) && readAll(dst) == body, err);

    const QString ro = d + "/ro";
    QDir().mkpath(ro);
    QFile::setPermissions(ro, QFileDevice::ReadOwner | QFileDevice::ExeOwner | QFileDevice::ReadGroup | QFileDevice::ExeGroup
                                  | QFileDevice::ReadOther | QFileDevice::ExeOther);   // 555
    err.clear();
    const bool roOk = Common::robustCopyFile(src, ro + "/cap.html", &err);
    check("튼튼한 복사 — 쓸 수 없는 폴더면 실패하고 까닭을 준다", !roOk && !err.isEmpty(), err.left(160));
    check("튼튼한 복사 — 실패해도 원본은 그대로", readAll(src) == body);
    check("튼튼한 복사 — 실패하면 반쪽을 남기지 않는다", !QFileInfo::exists(ro + "/cap.html") && !QFileInfo::exists(ro + "/cap.html.part"));
    err.clear();
    check("튼튼한 복사 — 쓸 수 없는 폴더 아래 새 폴더도 실패", !Common::robustCopyFile(src, ro + "/new/cap.html", &err) && !err.isEmpty(), err.left(160));
    QFile::setPermissions(ro, QFileDevice::ReadOwner | QFileDevice::WriteOwner | QFileDevice::ExeOwner);
    err.clear();
    check("튼튼한 복사 — 원본이 없으면 실패", !Common::robustCopyFile(d + "/src/none.html", d + "/out/none.html", &err) && !err.isEmpty());

    // 저장 디스크 판정 — 내장 디스크의 임시 폴더는 '밖' 이 아니고 늘 붙어 있다. 빠진 외장 디스크 자리는 붙어 있지 않다.
    check("디스크 판정 — 내장 디스크의 폴더는 임시 디스크를 거치지 않는다", !Common::isOffLocalPath(d + "/out/a/cap.html"));
    check("디스크 판정 — 내장 디스크는 붙어 있다", Common::saveVolumePresent(d + "/out/a/cap.html"));
#ifdef Q_OS_LINUX
    check("디스크 판정 — /media 아래(꽂은 디스크)는 임시 디스크를 거친다",
          Common::isOffLocalPath("/media/" + qEnvironmentVariable("USER", "user") + "/hk-ut-no-such-disk/twitter/a/captures/x.html"));
#else
    check("디스크 판정 — /Volumes 아래는 임시 디스크를 거친다", Common::isOffLocalPath("/Volumes/hk-ut-no-such-disk/twitter/a/captures/x.html"));
    // 끊긴 NAS 연결(Mountain Duck 자리에 연결 폴더가 없다) — 시험의 HOME 은 작업 폴더다(unit_common.py). /Volumes 는 건드리지 않는다
    const QString duck = QDir::homePath() + "/Mountain Duck/hk-ut-nas";
    QString top;
    check("디스크 판정 — 끊긴 NAS 연결은 붙어 있지 않다",
          Common::isOffLocalPath(duck + "/twitter/x.html") && !Common::saveVolumePresent(duck + "/twitter/x.html", &top) && top == duck, top);
    QDir().mkpath(duck);
    check("디스크 판정 — 연결되면 붙어 있다", Common::saveVolumePresent(duck + "/twitter/x.html"));
    QDir(QDir::homePath() + "/Mountain Duck").removeRecursively();
    check("디스크 판정 — CloudStorage 연결 아래는 임시 디스크를 거친다",
          Common::isOffLocalPath(QDir::homePath() + "/Library/CloudStorage/hk-ut-nas/twitter/x.html"));
#endif

    // 합성 카드 — 붙인 미디어 수 / 있어야 할 수를 끝에 적고, 빠진 것은 글로 알린다
    const QString cdir = d + "/user/captures";
    QDir().mkpath(d + "/user/media/tweets/alice");
    { QFile f(d + "/user/media/tweets/alice/20260101_0900_hi-1234567890123(k1).jpg"); f.open(QIODevice::WriteOnly); f.write("jpg"); }
    QJsonObject meta;
    meta["authorName"] = "Alice"; meta["handle"] = "alice"; meta["tweetId"] = "1234567890123";
    // tweetUrl 은 넣지 않는다 — 넣으면 카드가 Finder 메모(osascript → Finder)를 달아, 서명 없는 시험 파일에서 자동화 권한 창이 뜨고
    //   부를 때마다 5초까지 막힌다. 아래에서 보는 것(표시 · 빠진 수 · hkMissing)은 주소와 상관없다.
    meta["tweetText"] = "hi";
    meta["mediaRelPaths"] = QJsonArray{QStringLiteral("../media/tweets/alice/20260101_0900_hi-1234567890123(k1).jpg")};
    meta["mediaExpected"] = 2;
    const QString card = FileHelper::generateTweetArchiveHtml(cdir, "c1", meta);
    int have = -1, want = -1;
    check("카드 — 붙인 수 / 있어야 할 수 표시", !card.isEmpty() && FileHelper::readTweetCardMark(card, &have, &want) && have == 1 && want == 2,
          QString("%1/%2").arg(have).arg(want));
    const QString html = QString::fromUtf8(readAll(card));
    check("카드 — 빠진 미디어를 글로 알린다", html.contains("2개 가운데 1개는 아직 받지 않아"));
    check("카드 — 불러오지 못한 그림 자리를 글로 바꾸는 처리가 있다", html.contains("onerror=\"hkMissing(this)\"") && html.contains("function hkMissing"));
    // 해시태그('#') · '%' 가 든 미디어 이름 — 주소에 그대로 넣으면 '#' 뒤가 조각 식별자로 읽혀 그림이 뜨지 않았다(r56 검토)
    {
        const QString odd = QString::fromUtf8("20260101_0900_#イラスト新作100%-1234567890124(k2).jpg");
        QJsonObject m2 = meta;
        m2["tweetId"] = "1234567890124";
        m2["mediaRelPaths"] = QJsonArray{QStringLiteral("../media/tweets/alice/") + odd};
        m2["mediaExpected"] = 1;
        const QString c2 = FileHelper::generateTweetArchiveHtml(cdir, "c2", m2);
        const QString h2 = QString::fromUtf8(readAll(c2));
        check("카드 — 미디어 주소의 '#' · '%' 를 인코딩한다", h2.contains("src=\"../media/tweets/alice/20260101_0900_%23")
                                                         && h2.contains("100%25-1234567890124(k2).jpg\"") && !h2.contains("_#"), c2);
        // 그 자리에 이미 무엇이 있으면 쓰지 않는다(진짜 캡쳐가 옮겨지기를 기다리는 자리)
        const QString again = FileHelper::generateTweetArchiveHtml(cdir, "c2", meta, true);
        check("카드 — noOverwrite 는 있는 파일을 덮지 않는다", again.isEmpty() && QString::fromUtf8(readAll(c2)) == h2);
    }
    { QFile f(cdir + "/real.html"); f.open(QIODevice::WriteOnly); f.write("<html><!--\n Page saved with SingleFile \n url: https://x.com/a/status/1 \n--></html>"); }
    check("카드 — 진짜 캡쳐 · 옛 카드에는 표시가 없다", !FileHelper::readTweetCardMark(cdir + "/real.html", &have, &want)
                                                    && !FileHelper::readTweetCardMark(cdir + "/none.html", &have, &want));
}

static void testJstText()
{
    // 2026-01-01 23:30 UTC = 2026-01-02 08:30 JST
    check("jstText — 디스코드 시각(+00:00 · 마이크로초)", Common::jstText("2026-01-01T23:30:00.123456+00:00", "yyyy-MM-dd HH:mm:ss") == "2026-01-02 08:30:00",
          Common::jstText("2026-01-01T23:30:00.123456+00:00", "yyyy-MM-dd HH:mm:ss"));
    check("jstText — 페이지의 시각(Z)", Common::jstText("2026-01-01T23:30:00.000Z", "yyyy/MM/dd HH:mm") == "2026/01/02 08:30");
    check("jstText — 비면 빈 그대로", Common::jstText("", "yyyy") == "");
    check("jstText — 못 읽으면 받은 그대로", Common::jstText("어제", "yyyy") == "어제");
}

static void testPickPython()
{
    const auto asset = [](const QString &ver, const QString &arch, const QString &kind) {
        return QString("{\"browser_download_url\": \"https://github.com/astral-sh/python-build-standalone/releases/download/20261101/cpython-%1+20261101-%2-%3.tar.gz\"}")
            .arg(ver, arch, kind);
    };
    const QString arm = "aarch64-apple-darwin";
    const QString json = "[" + QStringList{
        asset("3.14.2", arm, "install_only"), asset("3.14.5", arm, "install_only"), asset("3.15.1", arm, "install_only"),
        asset("3.14.6", "x86_64-apple-darwin", "install_only"), asset("3.14.7", arm, "freethreaded-install_only"),
        asset("3.14.8b1", arm, "install_only"), asset("3.14.9", arm, "install_only_stripped")}.join(",") + "]";
    QString url, ver;
    const bool ok = Common::pickPythonRelease(json, arm, 3, 14, &url, &ver);
    check("파이썬 고르기 — 같은 minor 의 가장 높은 안정판(다음 minor · 다른 arch · freethreaded · 베타 · stripped 는 빼고)",
          ok && ver == "3.14.5" && url.contains("cpython-3.14.5+"), ver + " " + url);
    QString url2, ver2;
    check("파이썬 고르기 — 그 minor 가 없으면 고르지 않는다", !Common::pickPythonRelease(json, arm, 3, 13, &url2, &ver2) && url2.isEmpty());
}

static void testOverrides(const QString &root)
{
    const QString dir = root + "/ov";
    QDir().mkpath(dir);
    const auto put = [](const QString &p, const QByteArray &b) { QFile f(p); if (f.open(QIODevice::WriteOnly)) f.write(b); };
    const QString bundled = dir + "/bundled.py", ov = dir + "/over.py";
    put(bundled, "print('원본')\n");
    put(ov, "print('고친 것')\n");
    put(ov + ".base", Common::fileSha256Hex(bundled).toLatin1());
    check("자가수리 사본 — 고칠 때의 원본 그대로면 쓴다", Common::scriptOverrideStillValid(ov, bundled));
    put(bundled, "print('새 판의 원본')\n");
    check("자가수리 사본 — 원본이 바뀌었으면(새 판) 쓰지 않는다", !Common::scriptOverrideStillValid(ov, bundled));
    QFile::remove(ov + ".base");
    const QDateTime old = QDateTime::currentDateTime().addDays(-3);
    { QFile f(ov); if (f.open(QIODevice::ReadWrite)) f.setFileTime(old, QFileDevice::FileModificationTime); }
    check("자가수리 사본 — 표시 없는 옛 사본이 원본보다 오래면 쓰지 않는다", !Common::scriptOverrideStillValid(ov, bundled));
    { QFile f(ov); if (f.open(QIODevice::ReadWrite)) f.setFileTime(QDateTime::currentDateTime().addSecs(60), QFileDevice::FileModificationTime); }
    check("자가수리 사본 — 표시 없는 사본이 원본보다 나중이면 쓴다", Common::scriptOverrideStillValid(ov, bundled));
    check("판 번호 — 번들이 아니면 VERSION 값", Common::appBuildVersion() == QStringLiteral(PREDORMITION_VERSION_STR), Common::appBuildVersion());
}

static QByteArray readAllOf(const QString &path)
{
    QFile f(path);
    return f.open(QIODevice::ReadOnly) ? f.readAll() : QByteArray();
}

static bool writeAllTo(const QString &path, const QByteArray &b)
{
    QFile f(path);
    return f.open(QIODevice::WriteOnly | QIODevice::Truncate) && f.write(b) == b.size();
}

static QStringList partLeftovers(const QString &dir)
{
    return QDir(dir).entryList({QStringLiteral(".xlsx_*.part")}, QDir::Files | QDir::Hidden);
}

static QByteArray zipPart(const QString &xlsx, const QString &part)
{
    QProcess p;
    p.start("/usr/bin/unzip", {"-p", xlsx, part});
    p.waitForFinished(10000);
    return p.readAllStandardOutput();
}

// 글은 글 그대로(검토 16회차 2) — QXlsx 의 write() 는 'mailto:' · 'file://' 가 든 글과 주소로 시작하는 글을 통째로 주소로 보아 칸을 비우거나
//   '%0A' 로 적고, '=' 로 시작하는 글을 수식으로 바꿨다. 옛 판이 적은 칸은 다시 받은 글과 견주어 고친다.
static void testExcelText(const QString &root)
{
    const QString dir = root + "/xltext";
    QDir().mkpath(dir);
    const QStringList texts = {
        "안녕하세요 mailto: 로 시작하는 주소를 눌러", "문의는 mailto:nobody@example.invalid 로", "file:// 로 여는 문서", "https://example.com 오늘의 글",
        "https://example.com/a/b 첫 줄\n둘째 줄 100% 확실", "http://example.com/x?a=1&b=2%20c\nhttps://example.org/y", "=LOVE のライブ", "=1+1", "=)",
        "https://example.com/a.jpg?format=jpg&name=orig\nhttps://example.com/b.jpg?format=jpg&name=orig", "https://example.com/one", "평범한 글",
        "  앞뒤 빈칸  ", "탭\t과 줄\n바꿈", "https://예시.example/경로/글", "mailto:nobody@example.invalid", "ftp://example.com/a b", "https://example.com/a%20b",
        "https://example.com/q?x=\"y\"", "", "0", "-1", "123456789012345678901"};
    // 1) 새 판 — 적은 그대로 읽힌다(두 갈래의 writeRow · 머리줄)
    const QString now = dir + "/now.xlsx";
    {
        ExcelWriter w;
        w.writeHeader({"id", "=머리"});
        int row = 2;
        for (const QString &t : texts) w.writeRow(row++, {QString::number(row), t});
        for (const QString &t : texts) w.writeRow(row++, {QString::number(row), t}, QColor("#ffeecc"));
        w.save(now);
    }
    QStringList off;
    {
        QXlsx::Document d(now);
        for (int k = 0; k < 2; ++k)
            for (int i = 0; i < texts.size(); ++i) {
                const QString got = d.read(2 + i + k * int(texts.size()), 2).toString();
                if (got != texts[i]) off << texts[i] + " → " + got;
            }
        if (d.read(1, 2).toString() != QString("=머리")) off << "머리줄";
        if (d.cellAt(8, 2) && d.cellAt(8, 2)->hasFormula()) off << "수식";
    }
    check("엑셀 글자 — 주소 · mailto: · file:// · '=' · 줄바꿈이 든 글이 적은 그대로 읽힌다", off.isEmpty(), off.join(" | "));
    // 1-2) 적힌 칸과 견줄 때 쓰는 꼴(asStored) — 적었다가 다시 읽은 것과 같아야 한다(줄바꿈은 \n 하나가 되고, 담지 못하는 글자는 빠진다)
    {
        QStringList odd = texts;
        odd << "첫 줄\r\n둘째 줄" << "옛 맥의\r줄바꿈" << "\r\n앞뒤\r\n" << QString("제어") + QChar(0x0B) + "문자";
        const QString f = dir + "/stored.xlsx";
        ExcelWriter w;
        w.writeHeader({"id", "text"});
        for (int i = 0; i < odd.size(); ++i) w.writeRow(2 + i, {QString::number(i), odd[i]});
        w.save(f);
        QXlsx::Document d(f);
        QStringList bad;
        for (int i = 0; i < odd.size(); ++i)
            if (const QString got = d.read(2 + i, 2).toString(); got != ExcelWriter::asStored(odd[i])) bad << QString::number(i) + ": " + got;
        check("엑셀 글자 — 적힌 칸과 견주는 꼴이 다시 읽은 것과 같다(\\r\\n · \\r · 제어 문자)", bad.isEmpty(), bad.join(" | "));
    }
    // 2) 주소 하나만 든 칸은 누르면 열린다 · 여럿이거나 글이 섞였으면 글자로만
    {
        const QByteArray sheet = zipPart(now, "xl/worksheets/sheet1.xml"), rels = zipPart(now, "xl/worksheets/_rels/sheet1.xml.rels");
        const int links = int(sheet.count("<hyperlink "));
        check("엑셀 글자 — 주소 하나만 든 칸만 링크", links == 6 && rels.contains("Target=\"https://example.com/one\"") && !rels.contains("%0A") && !rels.contains("a.jpg")
                  && !sheet.contains("<f>"), QString("링크 %1개(6 이어야 한다: /one · 예시.example · 따옴표가 든 주소가 두 번씩)").arg(links));
    }
    // 3) 엑셀 파일이 담지 못하는 글자 — 빼고 적는다(파일이 깨지지 않는다)
    {
        const QString bad = QString("가") + QChar(0x0B) + "나" + QChar(0x00) + "다" + QChar(0xFFFF) + "라" + QChar(0xD83D) + "마" + QString::fromUcs4(U"\U0001F600") + QChar(0xDE00);
        const QString want = QString("가나다라마") + QString::fromUcs4(U"\U0001F600");
        const QString f = dir + "/ctl.xlsx";
        ExcelWriter w;
        w.writeHeader({"id", "text"});
        w.writeRow(2, {"1", bad});
        w.writeRow(3, {"2", "뒷줄"});
        w.save(f);
        QXmlStreamReader x(zipPart(f, "xl/sharedStrings.xml"));
        while (!x.atEnd()) x.readNext();
        QXlsx::Document d(f);
        check("엑셀 글자 — 제어 문자 · U+FFFF · 짝 없는 서로게이트는 빼고 적는다(나머지 글 · 뒷줄 그대로)",
              !x.hasError() && d.read(2, 2).toString() == want && d.read(3, 2).toString() == QString("뒷줄"), x.errorString() + " " + d.read(2, 2).toString());
    }
    // 4) 옛 판(QXlsx 의 write)이 적은 칸 — 다시 받은 글과 견주어 모두 되살린다. 정말 다른 글은 건드리지 않는다
    {
        const QString old = dir + "/old.xlsx";
        QXlsx::Document w;
        for (int i = 0; i < texts.size(); ++i) w.write(2 + i, 1, texts[i]);
        w.saveAs(old);
        QXlsx::Document d(old);
        QStringList bad;
        int hurt = 0;
        for (int i = 0; i < texts.size(); ++i) {
            QString cell = d.read(2 + i, 1).toString();
            if (cell == texts[i]) continue;
            ++hurt;
            const QString was = cell;
            if (!ExcelWriter::mendCell(cell, texts[i]) || cell != texts[i]) bad << texts[i] + " (옛 칸: " + was + ")";
        }
        QString kept = "예전에 받은 글", empty;
        const bool safe = !ExcelWriter::mendCell(kept, "https://example.com 새 글") && kept == "예전에 받은 글" && !ExcelWriter::mendCell(empty, "평범한 새 글") && empty.isEmpty();
        check("옛 엑셀 — 망가진 칸을 다시 받은 글로 고친다(정말 다른 글은 그대로)", hurt >= 6 && bad.isEmpty() && safe, QString("망가진 칸 %1 · 못 고친 칸 %2").arg(hurt).arg(bad.join(" | ")));
        const QString list = d.read(2 + 9, 1).toString();
        check("옛 엑셀 — '%0A' 로 이어진 주소 목록은 다시 받지 않아도 되돌린다(주소 안의 %0A 는 그대로)",
              list.contains("%0Ahttps://") && ExcelWriter::mendLinkList(list) == texts[9]
                  && ExcelWriter::mendLinkList("https://example.com/s?text=a%0Ab%0Ahttps%3A%2F%2Fexample.org") == QLatin1String("https://example.com/s?text=a%0Ab%0Ahttps%3A%2F%2Fexample.org"), list);
        QString cut = QString(200, QChar(u'가'));
        QString other = QString(200, QChar(u'나'));
        check("옛 엑셀 — 앞부분만 적은 칸은 온전한 글로, 다른 글은 그대로", ExcelWriter::mendCut(cut, QString(300, QChar(u'가')), 200) && cut.size() == 300
                  && !ExcelWriter::mendCut(other, QString(300, QChar(u'가')), 200));
    }
}

static void testExcelSave(const QString &root)
{
    QStringList hooked;
    ExcelWriter::setSaveFailureHook([&](const QString &p, const QString &) { hooked << QFileInfo(p).fileName(); });
    ExcelWriter w;
    w.writeHeader({"id", "text"});
    w.writeRow(2, {"1", "가나다"});
    const QString dir = root + "/xl";
    QDir().mkpath(dir);
    const QString ok = dir + "/keep.xlsx";
    const bool saved = w.save(ok);
    const QByteArray bytes = readAllOf(ok);
    check("엑셀 저장 — 정상이면 끝까지 쓴 zip(EOCD)", saved && ExcelWriter::xlsxWrittenToEnd(ok) && bytes.right(22).startsWith(QByteArrayLiteral("PK\x05\x06")));

    // 끝 검사 자체 — 잘린 것 · 끝에 덧붙은 것 · 표시 글자만 흉내 낸 것은 '다 쓰지 않았다', 주석이 달린 zip 은 '다 썼다'
    {
        const QString t = dir + "/probe.xlsx";
        writeAllTo(t, bytes.left(bytes.size() - 1));
        const bool cut1 = ExcelWriter::xlsxWrittenToEnd(t);
        writeAllTo(t, bytes.left(bytes.size() / 2));
        const bool cutHalf = ExcelWriter::xlsxWrittenToEnd(t);
        writeAllTo(t, bytes + QByteArray(7, 'x'));
        const bool junk = ExcelWriter::xlsxWrittenToEnd(t);
        writeAllTo(t, bytes.left(bytes.size() / 2) + QByteArrayLiteral("PK\x05\x06") + QByteArray(18, '\0'));
        const bool fakeMark = ExcelWriter::xlsxWrittenToEnd(t);
        QByteArray withComment = bytes;
        withComment[withComment.size() - 2] = char(5);   // 주석 길이 5(작은 끝 쪽 먼저)
        withComment[withComment.size() - 1] = char(0);
        writeAllTo(t, withComment + QByteArrayLiteral("hello"));
        const bool commented = ExcelWriter::xlsxWrittenToEnd(t);
        QFile::remove(t);
        check("엑셀 끝 검사 — 한 바이트 · 반이 잘린 것 · 끝에 덧붙은 것 · 표시만 흉내 낸 것은 거절, 주석 달린 zip 은 받음",
              !cut1 && !cutHalf && !junk && !fakeMark && commented,
              QString("cut1=%1 half=%2 junk=%3 fake=%4 comment=%5").arg(int(cut1)).arg(int(cutHalf)).arg(int(junk)).arg(int(fakeMark)).arg(int(commented)));
    }

    // QXlsx 가 '다 썼다' 고 했는데 파일이 잘린 때(디스크가 참) — 바꾸지 않고 알린다. 그 갈래(EOCD)를 직접 탄다.
    {
        hooked.clear();
        ExcelWriter::setAfterWriteHookForTest([](const QString &tmp) {
            QFile f(tmp);
            if (f.open(QIODevice::ReadWrite)) f.resize(f.size() / 2);
        });
        w.writeRow(3, {"2", "라마바"});
        const bool savedCut = w.save(ok);
        ExcelWriter::setAfterWriteHookForTest({});
        check("엑셀 저장 — 다 썼다는데 잘린 파일이면 바꾸지 않고 알린다(원본 그대로 · 조각 없음)",
              !savedCut && readAllOf(ok) == bytes && hooked.contains("keep.xlsx") && partLeftovers(dir).isEmpty(),
              hooked.join(",") + " | " + partLeftovers(dir).join(","));
    }

    // 진짜로 잘려 쓰이게 — 이 프로세스가 쓸 수 있는 파일 크기를 16KB 로 줄인다(RLIMIT_FSIZE · 디스크가 찬 것과 같다).
    //   QXlsx 는 쓰기 실패를 알리지 않으므로 검사가 없으면 잘린 파일이 원본을 덮는다.
    {
        hooked.clear();
        const QString full = dir + "/full.xlsx";
        const bool smallOk = w.save(full);
        const QByteArray before = readAllOf(full);
        ExcelWriter big;
        big.writeHeader({"id", "text"});
        for (int r = 2; r < 3000; ++r) {
            const QByteArray h = QCryptographicHash::hash(QByteArray::number(r), QCryptographicHash::Sha256).toHex();
            big.writeRow(r, {QString::number(r), QString::fromLatin1(h + h.toUpper())});
        }
        struct rlimit old {};
        getrlimit(RLIMIT_FSIZE, &old);
        struct rlimit lim = old;
        lim.rlim_cur = 16 * 1024;
        auto prevSig = std::signal(SIGXFSZ, SIG_IGN);
        const bool limited = setrlimit(RLIMIT_FSIZE, &lim) == 0;
        const bool savedBig = big.save(full);
        setrlimit(RLIMIT_FSIZE, &old);
        std::signal(SIGXFSZ, prevSig);
        check("엑셀 저장 — 디스크가 찬 것처럼 잘려 쓰이면 원본을 덮지 않고 알린다",
              smallOk && limited && !savedBig && readAllOf(full) == before && ExcelWriter::xlsxWrittenToEnd(full)
                  && hooked.contains("full.xlsx") && partLeftovers(dir).isEmpty(),
              QString("limited=%1 saved=%2 hooked=%3").arg(int(limited)).arg(int(savedBig)).arg(hooked.join(",")));
        const bool savedAfter = big.save(full);
        check("엑셀 저장 — 공간이 돌아오면 그 큰 문서도 저장된다", savedAfter && ExcelWriter::xlsxWrittenToEnd(full) && readAllOf(full).size() > 16 * 1024);
    }

    // 이어 쓸 옛 표 읽기 — 읽히면 줄을, 깨졌으면 옆 이름으로 옮긴다(예전엔 빈 표로 읽혀, 그 대상의 기록이 이번 판의 줄로 바뀌었다)
    {
        const QString old = dir + "/old.xlsx";
        const auto rows = [](const ExcelWriter::OldTable &t) { QStringList l; for (const QStringList &r : t.rows) l << r.join("|"); return l.join(" / "); };
        const auto none = ExcelWriter::takeOldTable(old, 3);
        ExcelWriter ow;
        ow.writeHeader({"id", "text", "more"});
        ow.writeRow(2, {"a1", "첫 글", "x"});
        ow.writeRow(3, {"", "첫 칸이 빈 줄", "y"});
        ow.writeRow(4, {"═══ 구분 ═══"});
        ow.writeRow(5, {"b2", "https://example.com/한 줄\n둘째", "넷째 칸은 없다"});
        const bool wrote = ow.save(old);
        const auto good = ExcelWriter::takeOldTable(old, 3);
        check("옛 표 읽기 — 파일이 없으면 빈 표 · 있으면 머리줄과 첫 칸이 빈 줄만 빼고 그대로",
              none.safe && none.rows.isEmpty() && none.setAside.isEmpty() && wrote && good.safe && good.setAside.isEmpty()
                  && rows(good) == QString("a1|첫 글|x / ═══ 구분 ═══|| / b2|https://example.com/한 줄\n둘째|넷째 칸은 없다"), rows(good));
        const QByteArray cut = readAllOf(old).left(700);
        writeAllTo(old, cut);
        const auto moved = ExcelWriter::takeOldTable(old, 3);
        check("옛 표 읽기 — 깨진 파일은 옆 이름으로 옮기고 새로 만들게 한다(내용은 한 바이트도 안 바뀐다)",
              moved.safe && moved.rows.isEmpty() && !QFile::exists(old) && QFileInfo(moved.setAside).fileName().startsWith("old (읽지 못한 표 ")
                  && moved.setAside.endsWith(".xlsx") && readAllOf(moved.setAside) == cut, moved.setAside);
        writeAllTo(old, cut);
        QFile::setPermissions(dir, QFileDevice::ReadOwner | QFileDevice::ExeOwner);
        const auto stuck = ExcelWriter::takeOldTable(old, 3);
        QFile::setPermissions(dir, QFileDevice::ReadOwner | QFileDevice::WriteOwner | QFileDevice::ExeOwner);
        check("옛 표 읽기 — 옮기지도 못하면 그 이름에 쓰지 말라고 한다", !stuck.safe && stuck.rows.isEmpty() && readAllOf(old) == cut);
        QFile::remove(old);
        QFile::remove(moved.setAside);
    }

    // 쓸 수 없는 폴더 — 실패를 알리고(훅) 원래 파일은 그대로
    hooked.clear();
    QFile::setPermissions(dir, QFileDevice::ReadOwner | QFileDevice::ExeOwner);
    w.writeRow(4, {"3", "사아자"});
    const bool saved2 = w.save(ok);
    const QByteArray after = readAllOf(ok);
    QFile::setPermissions(dir, QFileDevice::ReadOwner | QFileDevice::WriteOwner | QFileDevice::ExeOwner);
    check("엑셀 저장 — 못 쓰면 실패를 알린다(기록에 남게)", !saved2 && hooked.contains("keep.xlsx"), hooked.join(","));
    check("엑셀 저장 — 실패해도 원래 파일은 그대로", after == bytes);
    ExcelWriter::setSaveFailureHook({});
}

// 새 판으로 바꿀 때 받지 못한 꾸러미만 전의 덧씌우기에서 옮겨 온다 — RECORD 에 적힌 파일만 · 폴더 밖은 안 됨 · 있는 파일(새로 받은 의존)은 덮지 않음
static void testCarryOver(const QString &root)
{
    const QString prev = root + "/co/pypkgs.prev", ov = root + "/co/pypkgs";
    QDir().mkpath(prev + "/fake_pkg-1.0.dist-info");
    QDir().mkpath(prev + "/fake_pkg/sub");
    QDir().mkpath(ov);
    writeAllTo(prev + "/fake_pkg/__init__.py", "X = 1\n");
    writeAllTo(prev + "/fake_pkg/sub/m.py", "Y = 2\n");
    writeAllTo(prev + "/fake_pkg-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: fake-pkg\nVersion: 1.0\n");
    writeAllTo(prev + "/shared_dep.py", "OLD\n");
    writeAllTo(ov + "/shared_dep.py", "NEW\n");                 // 새로 받은 의존 — 덮지 않아야
    writeAllTo(root + "/co/outside.txt", "keep\n");             // 폴더 밖 — 건드리지 않아야
    writeAllTo(prev + "/fake_pkg-1.0.dist-info/RECORD",
               "fake_pkg/__init__.py,sha256=x,6\nfake_pkg/sub/m.py,,\nfake_pkg-1.0.dist-info/METADATA,,\n"
               "fake_pkg-1.0.dist-info/RECORD,,\nshared_dep.py,,\n../outside.txt,,\nfake_pkg/../../outside.txt,,\n/etc/hosts,,\n");
    const QString py = QStringLiteral("/usr/bin/python3");
    const QString r1 = SelfRepair::carryOverOverlayPackage(py, prev, ov, QStringLiteral("fake-pkg"));
    const bool copied = readAllOf(ov + "/fake_pkg/__init__.py") == "X = 1\n" && readAllOf(ov + "/fake_pkg/sub/m.py") == "Y = 2\n"
                        && QFile::exists(ov + "/fake_pkg-1.0.dist-info/RECORD");
    const bool keptNew = readAllOf(ov + "/shared_dep.py") == "NEW\n";
    const bool stayedIn = readAllOf(root + "/co/outside.txt") == "keep\n" && !QFile::exists(ov + "/outside.txt")
                          && !QDir(ov + "/etc").exists();
    const QString r2 = SelfRepair::carryOverOverlayPackage(py, prev, ov, QStringLiteral("Fake_Pkg"));   // 이름 모양이 달라도 같은 꾸러미 — 이미 있다
    const QString r3 = SelfRepair::carryOverOverlayPackage(py, prev, ov, QStringLiteral("not-there"));
    check("모듈 옮겨 오기 — RECORD 의 파일만 옮기고, 새로 받은 의존은 덮지 않고, 폴더 밖은 건드리지 않는다",
          r1 == QLatin1String("OK") && copied && keptNew && stayedIn,
          QString("r1=%1 copied=%2 keptNew=%3 stayedIn=%4").arg(r1).arg(int(copied)).arg(int(keptNew)).arg(int(stayedIn)));
    check("모듈 옮겨 오기 — 이미 있으면 HAVE · 전에도 없던 것은 MISS", r2 == QLatin1String("HAVE") && r3 == QLatin1String("MISS"),
          QString("r2=%1 r3=%2").arg(r2, r3));
}

static void testUa()
{
    QStringList got;
    QMutex mu;
    QList<QThread *> ts;
    for (int i = 0; i < 8; ++i) {
        ts << QThread::create([&]() {
            for (int k = 0; k < 200; ++k) {
                const QString ua = Common::browserUserAgent();
                if (k == 0) { QMutexLocker lk(&mu); got << ua; }
            }
        });
    }
    for (QThread *t : ts) t->start();
    for (QThread *t : ts) { t->wait(); delete t; }
    bool same = !got.isEmpty();
    for (const QString &u : got) same = same && u == got.first() && u.contains("Chrome/");
    check("여러 스레드가 동시에 불러도 같은 Chrome UA", same && got.size() == 8, got.value(0));

    QTcpServer srv;
    srv.listen(QHostAddress::LocalHost, 0);
    const quint16 port = srv.serverPort();
    QByteArray seen;
    QThread *t = QThread::create([&]() {
        HttpClient http;
        http.get(QString("http://127.0.0.1:%1/ua").arg(port));
    });
    t->start();
    if (srv.waitForNewConnection(15000)) {
        QTcpSocket *s = srv.nextPendingConnection();
        while (!seen.contains("\r\n\r\n") && s->waitForReadyRead(5000)) seen += s->readAll();
        s->write("HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok");
        s->flush();
        s->waitForBytesWritten(2000);
        s->disconnectFromHost();
    }
    t->wait(20000);
    delete t;
    QString ua;
    bool hints = false;
    for (const QByteArray &line : seen.split('\n')) {
        if (line.toLower().startsWith("user-agent:")) ua = QString::fromUtf8(line.mid(11)).trimmed();
        if (line.toLower().startsWith("sec-ch-ua")) hints = true;
    }
    check("UA 없이 보낸 요청 → 설치된 Chrome 판의 UA(Safari 17.5 가 아니다)", ua == Common::browserUserAgent() && !ua.contains("Version/17.5"), ua);
    check("http 요청에는 힌트를 싣지 않는다(진짜 Chrome 과 같다)", !hints);
    const QMap<QString, QString> h = Common::browserClientHints();
#ifdef Q_OS_LINUX
    check("우분투판은 언어만 알리고 힌트를 짓지 않는다", h.keys() == QStringList{"Accept-Language"}, h.keys().join(' '));
#else
    check("https 에 실을 힌트의 판 번호가 UA 와 같다", ua.contains("Chrome/" + h.value("sec-ch-ua").section("v=\"", 1, 1).section('"', 0, 0) + "."), h.value("sec-ch-ua"));
#endif
}

// 합치기의 경로 규칙(검토 5회차) — 정리하기 받은 곳 → 수집 뿌리(뿌리에 가장 가까운 그 플랫폼 폴더) · 경로의 정체(장치 · inode)
static void testConsPaths(const QString &base)
{
    struct Case { const char *src, *plat, *want; };
    const Case cases[] = {
        {"/save/twitter/twitter", "twitter", "/save"},                  // @twitter 계정 — 끝에서 찾으면 /save/twitter 였다
        {"/save/twitter/twitter/media", "", "/save"},
        {"/save/x/alice", "twitter", "/save"},                          // 옛 이름 폴더
        {"/save/bsky/youtube", "bluesky", "/save"},                     // 플랫폼 이름의 블루스카이 핸들
        {"/Volumes/twitter/twitter/alice", "twitter", "/Volumes/twitter"},   // 디스크 이름이 플랫폼 이름 — /Volumes 는 뿌리가 아니다
        {"/Volumes/twitter/save/twitter/alice", "twitter", "/Volumes/twitter/save"},
        {"/Users/twitter/Downloads/twitter/alice", "twitter", "/Users/twitter/Downloads"},
        {"/dl/YouTube/youtube/Chan", "youtube", "/dl/YouTube"},         // 탭 뿌리(큰 글자)는 플랫폼 폴더가 아니다
        {"/save/pixiv/123_n", "pixiv#2", "/save"},                      // 병렬 키
        {"/a/b/alice", "", "/a/b"},                                     // 플랫폼 폴더가 없으면 바로 위
    };
    for (const Case &c : cases) {
        const QString got = Common::consRootOfSource(QString::fromUtf8(c.src), QString::fromUtf8(c.plat));
        check(qPrintable(QString("합치기 뿌리 %1 (%2) → %3").arg(c.src, c.plat, c.want)), got == QString::fromUtf8(c.want), got);
    }
    const QString d = base + "/consid";
    QDir().mkpath(d + "/Save/sub");
    QFile::link(d + "/Save", d + "/link");
    const bool ci = QFileInfo::exists(d + "/save");
    const QString id = Common::pathIdentity(d + "/Save");
    check("경로의 정체 — 링크로 닿아도 같다", !id.isEmpty() && Common::pathIdentity(d + "/link") == id, id);
    check(ci ? "경로의 정체 — 대소문자를 가리지 않는 디스크면 'save' 도 같은 폴더" : "경로의 정체 — 대소문자를 가리는 디스크면 'save' 는 없다",
          ci ? Common::pathIdentity(d + "/save") == id : Common::pathIdentity(d + "/save").isEmpty());
    check("경로의 정체 — 없는 곳은 빈 것", Common::pathIdentity(d + "/nope").isEmpty());
    const QStringList ch = Common::pathIdentityChain(d + "/link/sub");
    check("위 폴더들의 정체 — 링크를 풀고 자기부터 '/' 까지(그 안인가를 inode 로)",
          ch.size() >= 3 && ch.first() == Common::pathIdentity(d + "/Save/sub") && ch.at(1) == id && ch.contains(Common::pathIdentity(base))
          && ch.last() == Common::pathIdentity("/"), ch.join(' '));
    // 대소문자를 가리는 디스크(외장 — 시험 폴더 AKASHI_TEST_DIR 가 그런 디스크일 때)에서 'Save' 와 'save' 는 다른 두 폴더 — 정체가 다르다
    const QString extRoot = qEnvironmentVariable("AKASHI_TEST_DIR");
    QTemporaryDir ext(extRoot.isEmpty() ? QString() : extRoot + "/ut_consid_XXXXXX");
    if (!extRoot.isEmpty() && ext.isValid() && QDir().mkpath(ext.path() + "/CaseProbe") && !QFileInfo::exists(ext.path() + "/caseprobe")) {
        QDir().mkpath(ext.path() + "/Save");
        QDir().mkpath(ext.path() + "/save");
        const QString a = Common::pathIdentity(ext.path() + "/Save"), b = Common::pathIdentity(ext.path() + "/save");
        check("경로의 정체 — 대소문자를 가리는 디스크의 Save · save 는 다른 폴더", !a.isEmpty() && !b.isEmpty() && a != b, a + " / " + b);
    }
}

// 검토 8회차 2 — 앱이 아는 저장 뿌리를 같은 폴더(정체)끼리 묶을 때 다른 이름을 버리지 않는다(aliases). 예전엔 둘째 이름을 버려
//   화면이 그 이름의 정체를 몰랐다 — 그 이름을 쓰던 탭 · 内閣会 감시를 '저장 경로 바꾸기' 가 건너뛰었다
static void testConsAliases(const QString &base)
{
    const QString d = base + "/consalias";
    QDir().mkpath(d + "/Downloads");
    QDir().mkpath(d + "/Other");
    QFile::link(d + "/Downloads", d + "/DLlink");
    const bool ci = QFileInfo::exists(d + "/downloads");
    QStringList paths{d + "/Downloads", d + "/Other", d + "/DLlink", d + "/gone", d + "/gone2"};
    if (ci) paths << d + "/downloads";
    paths << d + "/Downloads";   // 같은 글자로 두 번(설정 · 화면 양쪽) — 다른 이름이 아니다
    QStringList ids;
    for (const QString &p : paths) ids << Common::pathIdentity(p);
    const QList<Common::ConsRootGroup> g = Common::consGroupByIdentity(paths, ids);
    QStringList want{d + "/DLlink"};
    if (ci) want << d + "/downloads";
    const bool okFirst = !g.isEmpty() && g.first().first == 0 && g.first().aliases == want
        && g.first().members.size() == want.size() + 2;
    check(ci ? "합치기 뿌리 묶기 — 같은 폴더의 다른 이름(링크 · 대소문자)을 aliases 로 함께(같은 글자는 한 번)"
             : "합치기 뿌리 묶기 — 같은 폴더의 다른 이름(링크)을 aliases 로 함께(같은 글자는 한 번)",
          okFirst, g.isEmpty() ? QString() : g.first().aliases.join(" | "));
    // 정체를 모르는 곳(없는 폴더 · 빠진 디스크)은 이름이 달라도 저마다 따로 · 다른 폴더도 따로
    check("합치기 뿌리 묶기 — 다른 폴더 · 정체를 모르는 곳은 저마다 한 줄", g.size() == 4 && g.at(1).first == 1 && g.at(2).first == 3
          && g.at(3).first == 4 && g.at(1).aliases.isEmpty() && g.at(2).aliases.isEmpty(), QString::number(g.size()));
}

// 검토 8회차 3 — 캡쳐 배달은 도는 내내 '배달 중' 을 올려 두고, 합치기는 막을 플랫폼을 알린 뒤 그것을 본다(서로 지나치지 못한다)
static void testCaptureDeliveryGuard()
{
    QMutex mu;
    bool published = false;
    auto blocked = [&]() { QMutexLocker lk(&mu); return published; };
    auto publish = [&]() { QMutexLocker lk(&mu); published = true; };
    auto unpublish = [&]() { QMutexLocker lk(&mu); published = false; };
    {
        const Common::CaptureDeliveryScope a(blocked);
        check("캡쳐 배달 — 도는 동안 배달 중 수가 올라 있다", a.ok() && Common::captureDeliveriesActive() == 1, QString::number(Common::captureDeliveriesActive()));
        check("캡쳐 배달 — 이미 도는 배달이 있으면 합치기가 시작하지 않는다(알린 것을 거둠)", !Common::consClaimAgainstDeliveries(publish, unpublish) && !published);
    }
    check("캡쳐 배달 — 끝나면 수가 내려간다", Common::captureDeliveriesActive() == 0, QString::number(Common::captureDeliveriesActive()));
    check("캡쳐 배달 — 배달이 없으면 합치기가 시작한다(막을 플랫폼을 알림)", Common::consClaimAgainstDeliveries(publish, unpublish) && published);
    {
        const Common::CaptureDeliveryScope b(blocked);
        check("캡쳐 배달 — 합치기가 도는 중이면 배달하지 않는다(수를 남기지 않음)", !b.ok() && Common::captureDeliveriesActive() == 0);
    }
    unpublish();
    // 두 스레드가 동시에 — 배달과 합치기가 '둘 다 지나가는' 일이 없어야 한다(먼저 알리고 → 상대를 본다)
    std::atomic<int> both{0}, deliveries{0}, claims{0};
    std::atomic<bool> inDelivery{false}, inCons{false};
    const int N = 20000;
    QThread *t1 = QThread::create([&]() {
        for (int i = 0; i < N; ++i) {
            const Common::CaptureDeliveryScope sc(blocked);
            if (!sc.ok()) continue;
            inDelivery = true;
            if (inCons.load()) both++;
            deliveries++;
            inDelivery = false;
        }
    });
    QThread *t2 = QThread::create([&]() {
        for (int i = 0; i < N; ++i) {
            if (!Common::consClaimAgainstDeliveries(publish, unpublish)) continue;
            inCons = true;
            if (inDelivery.load()) both++;
            claims++;
            inCons = false;
            unpublish();
        }
    });
    t1->start(); t2->start();
    t1->wait(); t2->wait();
    delete t1; delete t2;
    check("캡쳐 배달 — 동시에 시작해도 배달과 합치기가 함께 돌지 않는다(2만 번씩)", both.load() == 0 && Common::captureDeliveriesActive() == 0
          && deliveries.load() > 0 && claims.load() > 0,
          QString("both=%1 deliveries=%2 claims=%3").arg(both.load()).arg(deliveries.load()).arg(claims.load()));
}

// ── 창을 화면 안에 ────────────────────────────────────────────────────────────────────────────
static void testFitWindow()
{
    const QRect mac(0, 25, 1680, 1025);          // 메뉴 막대를 뺀 작업 영역
    const QSize min(360, 480);
    auto s = [](const QRect &r) { return QString("%1,%2 %3x%4").arg(r.x()).arg(r.y()).arg(r.width()).arg(r.height()); };
    const QRect in(652, 100, 375, 812);
    check("창 — 화면 안에 있으면 그대로", Common::fitWindowRect(in, mac, min) == in);
    const QRect wide = Common::fitWindowRect(QRect(652, 100, 1180, 820), mac, min);
    check("창 — 오른쪽으로 나간 넓은 창은 안으로 민다(크기는 그대로)", wide == QRect(500, 100, 1180, 820), s(wide));
    const QRect tl = Common::fitWindowRect(QRect(-300, -40, 1180, 820), mac, min);
    check("창 — 왼쪽 · 위로 나간 것도", tl == QRect(0, 25, 1180, 820), s(tl));
    const QRect big = Common::fitWindowRect(QRect(100, 60, 2400, 1400), mac, min);
    check("창 — 작업 영역보다 크면 줄인다", big == mac, s(big));
    const QRect ext(1680, -200, 1000, 400);      // 옆 화면(최소 높이보다 낮다)
    const QRect low = Common::fitWindowRect(QRect(2600, 100, 375, 812), ext, min);
    check("창 — 최소 크기 아래로는 줄이지 않고, 그래도 넘치면 위를 맞춘다", low == QRect(2305, -200, 375, 480), s(low));
}

// ── 합치기 뒤 보류 · 캡쳐 배달 · '새 트윗 확인'(검토 10회차) ─────────────────────────────────────────────────────────
static void testConsHolds(const QString &base)
{
    const QString R = base + "/holds";
    QDir().mkpath(R + "/A/twitter/alice/captures");
    QDir().mkpath(R + "/A/pixiv/1_p");
    QDir().mkpath(R + "/T/twitter/alice");
    QDir().mkpath(R + "/B");
    QFile::link(R + "/A", R + "/A-link");   // 같은 폴더의 다른 이름(링크)
    const QString A = R + "/A", T = R + "/T", L = R + "/A-link";
    // 3. 옮기기 start → 받은 곳 보류
    QJsonObject start{{"ev", "start"}, {"cmd", "run"}, {"runId", "r1"}, {"mode", "move"}, {"did", true},
                      {"sources", QJsonArray{A}}, {"platforms", QJsonArray{"twitter"}}};
    QJsonArray h = Common::consHoldsAfterDone({}, start, QString(), T);
    check("보류 — 옮기기가 시작하면 그 판의 받은 곳(그 플랫폼)을 보류", h.size() == 1 && h[0].toObject()["kind"] == "move"
          && Common::consHoldMatches(h, "twitter", A, "twitter\ncarol"));
    check("보류 — 다른 철자(링크) · 옛 이름(x) · 끝의 '/' 도 같은 곳", Common::consHoldMatches(h, "x", L + "/", "twitter\ncarol"));
    check("보류 — 다른 플랫폼 · 다른 곳 · 모을 곳은 보류가 아니다", !Common::consHoldMatches(h, "bluesky", A) && !Common::consHoldMatches(h, "twitter", R + "/B")
          && !Common::consHoldMatches(h, "twitter", T));
    // 14회차 — 화면 스레드의 판정(consHoldState)은 디스크를 건드리지 않는다: 글자로 갈리면 묻지 않고, 물어야 하면 부른 쪽이 적어 둔 정체로
    {
        QStringList asked;
        QHash<QString, QString> ids;       // 재어 둔 것 — 없으면 '아직 모름'
        QStringList hung;                  // 답이 없는 뿌리(없는 곳으로 친다)
        const Common::ConsIdOf idOf = [&](const QString &p, bool isRoot, bool *known) {
            asked << p;
            *known = ids.contains(p) || (isRoot && hung.contains(p));
            return ids.value(p);
        };
        using H = Common::ConsHold;
        const bool y = Common::consHoldState(h, "twitter", A + "/", "twitter\ncarol", idOf) == H::Yes;
        check("보류(재지 않는 판정) — 글자가 같으면 바로 '보류' · 정체를 묻지 않는다", y && asked.isEmpty(), asked.join(" "));
        const bool n = Common::consHoldState(h, "bluesky", "/nas/x", QString(), idOf) == H::No
                       && Common::consHoldState({}, "twitter", "/nas/x", QString(), idOf) == H::No;
        check("보류(재지 않는 판정) — 플랫폼이 다르거나 보류가 없으면 묻지 않고 '아님'", n && asked.isEmpty(), asked.join(" "));
        const H u = Common::consHoldState(h, "twitter", L, "twitter\ncarol", idOf);
        check("보류(재지 않는 판정) — 글자가 다른 경로는 정체를 묻고, 아직 모르면 '모름'(받지도 · 아니라고도 하지 않는다)",
              u == H::Unknown && asked == QStringList{L}, asked.join(" "));
        ids[L] = Common::pathHoldId(L);
        check("보류(재지 않는 판정) — 잰 뒤엔 링크 철자도 '보류'", Common::consHoldState(h, "twitter", L, "twitter\ncarol", idOf) == H::Yes);
        ids[R + "/B"] = Common::pathHoldId(R + "/B");
        ids["/nas/gone"] = QString();
        const H d1 = Common::consHoldState(h, "twitter", R + "/B", QString(), idOf);   // 받은 곳(A)을 아직 못 쟀다 — 지웠다 다시 만든 폴더일 수 있다
        ids[A] = Common::pathHoldId(A);
        const H d2 = Common::consHoldState(h, "twitter", R + "/B", QString(), idOf), d3 = Common::consHoldState(h, "twitter", "/nas/gone", QString(), idOf);
        check("보류(재지 않는 판정) — 다른 폴더 · 지금 없는 경로는 '아님'(받은 곳을 재기 전엔 '모름')", d1 == H::Unknown && d2 == H::No && d3 == H::No,
              QString("%1 %2 %3").arg(int(d1)).arg(int(d2)).arg(int(d3)));
        // 보류를 달 때 빠져 있던 뿌리(정체 없음) — 그 뿌리를 아직 못 쟀으면 '모름', 답이 없는 디스크로 정해지면 '아님', 재어 같으면 '보류'
        QJsonArray hr{QJsonObject{{"runId", "r0"}, {"kind", "move"}, {"roots", QJsonArray{"/nas/old"}}, {"ids", QJsonArray{""}},
                                  {"platforms", QJsonArray{"twitter"}}}};
        const H w1 = Common::consHoldState(hr, "twitter", R + "/B", QString(), idOf);
        hung << "/nas/old";
        const H w2 = Common::consHoldState(hr, "twitter", R + "/B", QString(), idOf);
        ids["/nas/old"] = ids.value(R + "/B");
        const H w3 = Common::consHoldState(hr, "twitter", R + "/B", QString(), idOf);
        check("보류(재지 않는 판정) — 정체를 적지 못한 뿌리: 못 쟀으면 '모름' · 답 없는 디스크면 '아님'(다른 디스크의 감시를 세우지 않는다) · 같으면 '보류'",
              w1 == H::Unknown && w2 == H::No && w3 == H::Yes, QString("%1 %2 %3").arg(int(w1)).arg(int(w2)).arg(int(w3)));
        // 옛 판이 장치 번호(dev:ino)로 적은 보류 — 디스크를 다시 꽂거나 맥을 다시 켜면 그 번호는 낡는다. 받은 곳(A)을 지금 다시 재어 견준다
        QJsonArray hs{QJsonObject{{"runId", "r0"}, {"kind", "move"}, {"roots", QJsonArray{A}}, {"ids", QJsonArray{"999999:1"}},
                                  {"platforms", QJsonArray{"twitter"}}}};
        ids.remove(A);
        const H s1 = Common::consHoldState(hs, "twitter", L, QString(), idOf);
        ids[A] = Common::pathHoldId(A);
        const H s2 = Common::consHoldState(hs, "twitter", L, QString(), idOf);
        const H s3 = Common::consHoldState(hs, "twitter", R + "/B", QString(), idOf);
        check("보류(재지 않는 판정) — 디스크를 다시 꽂아 정체가 바뀌어도 받은 곳을 다시 재어 링크 철자를 알아본다(재기 전엔 '모름' · 다른 폴더는 '아님')",
              s1 == H::Unknown && s2 == H::Yes && s3 == H::No && Common::consHoldMatches(hs, "twitter", L), QString("%1 %2 %3").arg(int(s1)).arg(int(s2)).arg(int(s3)));
        // 두 곳을 잰 때가 달라 그 사이 디스크를 갈았다 — 장치 번호 · inode 는 같고 볼륨은 다르다
        QJsonArray hv{QJsonObject{{"runId", "r0"}, {"kind", "move"}, {"roots", QJsonArray{"/Volumes/akA"}}, {"ids", QJsonArray{""}},
                                  {"platforms", QJsonArray{"twitter"}}}};
        ids["/Volumes/akA"] = "5:2 uaaaa:2";
        ids["/Volumes/akB"] = "5:2 ubbbb:2";
        ids["/Volumes/akA2"] = "9:2 uaaaa:2";
        ids["/Volumes/akC"] = "5:2 ";        // 고유 번호가 없는 볼륨 — 장치 번호로 견준다
        const H v1 = Common::consHoldState(hv, "twitter", "/Volumes/akB", QString(), idOf);
        const H v2 = Common::consHoldState(hv, "twitter", "/Volumes/akA2", QString(), idOf);
        const H v3 = Common::consHoldState(hv, "twitter", "/Volumes/akC", QString(), idOf);
        check("보류(재지 않는 판정) — 장치 번호가 같아도 볼륨이 다르면 '아님' · 번호가 달라도 같은 볼륨이면 '보류' · 고유 번호가 없으면 장치 번호로",
              v1 == H::No && v2 == H::Yes && v3 == H::Yes, QString("%1 %2 %3").arg(int(v1)).arg(int(v2)).arg(int(v3)));
    }
    // 15회차 — 적어 두는 정체는 볼륨의 고유 번호:ino. 장치 번호는 디스크를 뺀 자리에 꽂은 다른 디스크가 물려받아, 그 디스크의 감시가 쉬고(또는
    //   이어 한 옮기기에서 그 디스크의 보류가 사라지고) 말았다
    {
        const QString B = R + "/B", GA = "/Volumes/akashi-gone-A", idB = Common::pathStableId(B), idA = Common::pathStableId(A);
        const auto one = [](const QString &root, const QString &id) {
            return QJsonArray{QJsonObject{{"runId", "r0"}, {"kind", "move"}, {"roots", QJsonArray{root}}, {"ids", QJsonArray{id}},
                                          {"platforms", QJsonArray{"twitter"}}}};
        };
        check("보류 — 적어 두는 정체는 볼륨의 고유 번호(장치 번호가 아니다) · 링크로 닿아도 같고 폴더가 다르면 다르다 · 없는 곳은 빈 것",
              h[0].toObject()["ids"].toArray().at(0).toString() == idA && idA.startsWith('u') && idA == Common::pathStableId(L) && idA != idB
              && !idA.contains(Common::pathIdentity(A)) && Common::pathStableId(R + "/nope").isEmpty(), idA + " · " + Common::pathHoldId(A) + " · " + h[0].toObject()["ids"].toArray().at(0).toString());
        const QJsonArray old = one(GA, Common::pathIdentity(B));   // A 는 빠졌고, 그때 A 의 장치 번호를 지금 B 가 쓴다
        const QString cap = B + "/twitter/z/captures/z.html";
        check("보류 — 빠진 디스크의 옛 정체(dev:ino)가 지금 다른 디스크의 것과 같아도 그 디스크의 감시 · 배달을 막지 않는다",
              !Common::consHoldMatches(old, "twitter", B) && !Common::consDeliveryHeld(old, cap) && !Common::consCaptureOwnerMissing(cap, old, false));
        const QJsonArray renamed = one(GA, idB);
        check("보류 — 옮긴 디스크가 다른 이름으로 붙으면 고유 번호로 알아본다(감시 · 배달)", Common::consHoldMatches(renamed, "twitter", B)
              && Common::consDeliveryHeld(renamed, cap));
        const QJsonObject go{{"cmd", "resume"}, {"runId", "r0"}, {"mode", "move"}, {"did", true}, {"sources", QJsonArray{B}},
                             {"platforms", QJsonArray{"twitter"}}};
        const QJsonArray hb = Common::consHoldsAfterDone(old, go, "move", T);
        const QJsonObject ob = hb.isEmpty() ? QJsonObject() : hb[0].toObject();
        check("보류 — 이어 한 옮기기의 받은 곳(B)을 빠진 A 와 같은 곳이라며 버리지 않는다", hb.size() == 1 && ob["roots"].toArray() == QJsonArray({GA, B})
              && ob["ids"].toArray().at(1).toString() == idB && Common::consHoldMatches(hb, "twitter", B),
              QString::fromUtf8(QJsonDocument(hb).toJson(QJsonDocument::Compact)));
        QJsonObject goL = go;
        goL["sources"] = QJsonArray{L};
        const QJsonArray hl = Common::consHoldsAfterDone(one(A, idA), goL, "move", T), hs = Common::consHoldsAfterDone(one(L, Common::pathIdentity(A)), goL, "move", T);
        check("보류 — 다른 철자로 이어 하면 뿌리를 겹쳐 적지 않는다 · 같은 글자의 옛 정체는 지금 잰 고유 번호로 바꾼다",
              hl[0].toObject()["roots"].toArray() == QJsonArray{A} && hs[0].toObject()["roots"].toArray() == QJsonArray{L}
              && hs[0].toObject()["ids"].toArray().at(0).toString() == idA);
    }
    // 복사 · 한 일 없음은 보류하지 않는다
    QJsonObject copyDone{{"cmd", "run"}, {"runId", "r2"}, {"mode", "copy"}, {"did", true}, {"sources", QJsonArray{R + "/B"}}, {"platforms", QJsonArray{"twitter"}}};
    QJsonObject emptyDone{{"cmd", "run"}, {"empty", true}, {"counts", QJsonObject()}};
    check("보류 — 복사 · 한 일 없는 판(empty)은 보류를 더하지 않는다",
          Common::consHoldsAfterDone(h, copyDone, "copy", T).size() == 1 && Common::consHoldsAfterDone(h, emptyDone, "move", T).size() == 1);
    // 끝(done) — 같은 판의 보류를 바꾼다(하나만)
    QJsonObject done{{"cmd", "run"}, {"runId", "r1"}, {"mode", "move"}, {"did", true}, {"ok", true}, {"sources", QJsonArray{A}},
                     {"platforms", QJsonArray{"twitter"}}, {"counts", QJsonObject{{"placed", 3}, {"trashed", 3}}}};
    h = Common::consHoldsAfterDone(h, done, "move", T);
    check("보류 — 끝난 뒤에도 그 판의 보류 하나(같은 판은 바꿈)", h.size() == 1 && Common::consHoldMatches(h, "twitter", A));
    // 감시 하나만 다시 켬
    const QJsonArray h1 = Common::consHoldsRelease(h, QString(), "twitter\ncarol");
    check("보류 — '다시 켜기' 는 그 감시만", !Common::consHoldMatches(h1, "twitter", A, "twitter\ncarol") && Common::consHoldMatches(h1, "twitter", A, "twitter\ndave"));
    check("보류 — 그 판의 보류를 거두면 모두 풀림", Common::consHoldsRelease(h, "r1").isEmpty() && Common::consHoldsRelease(h, "zz").size() == 1);
    // 4. 배달 — 보류 중인 받은 곳의 그 플랫폼 안은 막는다(링크 철자도) · 다른 플랫폼 · 모을 곳은 막지 않는다
    check("배달 — 옮긴 받은 곳 <플랫폼>/… 안은 막는다(링크 철자 · 옛 이름 x 도)",
          Common::consDeliveryHeld(h, A + "/twitter/alice/captures/c.html") && Common::consDeliveryHeld(h, L + "/x/alice/captures/likes/l.html"));
    check("배달 — 합치지 않은 플랫폼 · 모을 곳 · 다른 곳은 막지 않는다", !Common::consDeliveryHeld(h, A + "/pixiv/1_p/captures/p.html")
          && !Common::consDeliveryHeld(h, T + "/twitter/alice/captures/c.html") && !Common::consDeliveryHeld(h, R + "/B/twitter/z/captures/z.html"));
    QString owner;
    const bool gone = Common::consCaptureOwnerMissing(R + "/A/twitter/bob/captures/likes/x.html", h, false, &owner);
    check("배달 — 옮긴 받은 곳(보류)의 캡쳐 주인(계정) 폴더가 없으면 다시 만들지 않는다 · 있으면 된다(captures 가 아직 없어도)",
          gone && owner == R + "/A/twitter/bob" && !Common::consCaptureOwnerMissing(R + "/T/twitter/alice/captures/x.html", h, false)
          && !Common::consCaptureOwnerMissing(R + "/T/twitter/alice/captures/x.html", h, true), owner);
    // 검토 11회차 — 합치기와 상관없이 없던 주인 폴더(처음 받는 계정 · 디스크가 빠진 사이의 크롤 폴더)는 막지 않는다(예전처럼 만들어 배달)
    QString owner2;
    check("배달 — 합치기가 없으면(보류 없음 · 고쳐 적은 옆 기록 아님) 없는 주인 폴더도 막지 않는다(처음 받는 계정 · 크롤 폴더)",
          !Common::consCaptureOwnerMissing(R + "/B/twitter/newbie/captures/likes/x.html", QJsonArray(), false, &owner2)
          && owner2 == R + "/B/twitter/newbie"
          && !Common::consCaptureOwnerMissing(R + "/B/crawl_20261219_120000/captures/page_001.html", QJsonArray(), false)
          && !Common::consCaptureOwnerMissing(R + "/B/twitter/newbie/captures/x.html", h, false)       // 다른 받은 곳(보류 밖)
          && !Common::consCaptureOwnerMissing(R + "/A/pixiv/2_q/captures/p.html", h, false), owner2);  // 합치지 않은 플랫폼
    check("배달 — 합치기가 고쳐 적은 옆 기록(cons_run)이면 보류가 없어도 없는 주인 폴더를 만들지 않는다",
          Common::consCaptureOwnerMissing(R + "/B/twitter/newbie/captures/x.html", QJsonArray(), true));
    // 되돌리기(다 끝남) — 그 판의 보류를 모두 거둔다. 저장 경로를 바꿨던 판(repathed)만 모을 곳을 보류(화면이 답을 받은 뒤 거둔다)
    QJsonObject undo{{"cmd", "undo"}, {"runId", "r1"}, {"ok", true}, {"target", T}, {"mode", "move"}, {"platforms", QJsonArray{"twitter"}},
                     {"counts", QJsonObject{{"restored", 3}}}};
    const QJsonArray hu0 = Common::consHoldsAfterDone(h, undo, QString(), T);
    check("보류 — 경로를 바꾸지 않은(모르는) 판을 되돌리면 보류가 하나도 남지 않는다(받은 곳 · 모을 곳 모두 받음)",
          hu0.isEmpty() && !Common::consHoldMatches(hu0, "twitter", A) && !Common::consHoldMatches(hu0, "twitter", T));
    QJsonObject copyUndo = undo;
    copyUndo["runId"] = "r2";
    copyUndo["mode"] = "copy";
    copyUndo["counts"] = QJsonObject{{"removed", 1}};
    check("보류 — 복사 판을 되돌려도 모을 곳을 보류하지 않는다", Common::consHoldsAfterDone(QJsonArray(), copyUndo, "copy", T).isEmpty());
    QJsonObject undoRp = undo;
    undoRp["repathed"] = true;
    const QJsonArray hu = Common::consHoldsAfterDone(h, undoRp, QString(), T);
    check("보류 — 저장 경로를 바꿨던 판(repathed)을 되돌리면 받은 곳은 풀고 모을 곳을 보류(배달은 새 폴더만 막음)", hu.size() == 1
          && !Common::consHoldMatches(hu, "twitter", A) && Common::consHoldMatches(hu, "twitter", T)
          && !Common::consDeliveryHeld(hu, T + "/twitter/alice/captures/c.html")
          && Common::consCaptureOwnerMissing(T + "/twitter/gone/captures/c.html", hu, false)
          && !Common::consCaptureOwnerMissing(T + "/twitter/alice/captures/c.html", hu, false));
    QJsonObject needResume{{"cmd", "undo"}, {"runId", "r1"}, {"ok", false}, {"needResume", true}, {"counts", QJsonObject()}};
    check("보류 — 아무것도 되돌리지 않은 되돌리기(needResume)는 그대로", Common::consHoldsAfterDone(h, needResume, QString(), T) == h);
    // 검토 11회차 — 멈춘(partial · stopped) 되돌리기: 받은 곳(옮기기 보류)은 그대로 쉬고 모을 곳도 쉰다. 다시 멈춰도 둘. 다 끝나면 거둠
    QJsonObject stopped{{"cmd", "undo"}, {"runId", "r1"}, {"ok", false}, {"partial", true}, {"stopped", true}, {"target", T}, {"mode", "move"},
                        {"platforms", QJsonArray{"twitter"}}, {"counts", QJsonObject{{"restored", 1}}}};
    const QJsonArray hp = Common::consHoldsAfterDone(h, stopped, QString(), T);
    const QJsonArray hp2 = Common::consHoldsAfterDone(hp, stopped, QString(), T);
    check("보류 — 멈춘 되돌리기는 받은 곳 보류를 그대로 두고 모을 곳 보류를 곁에(다시 멈춰도 둘)", hp.size() == 2
          && Common::consHoldMatches(hp, "twitter", A, "twitter\ncarol") && Common::consHoldMatches(hp, "twitter", T)
          && Common::consDeliveryHeld(hp, A + "/twitter/alice/captures/c.html") && hp2.size() == 2
          && Common::consHoldMatches(hp2, "twitter", A) && Common::consHoldMatches(hp2, "twitter", T));
    QJsonObject failed = stopped;
    failed.remove("stopped");
    failed.remove("partial");
    failed["failed"] = true;
    check("보류 — 도우미가 끝을 적지 못한 되돌리기(failed)도 받은 곳 보류를 둔다", Common::consHoldMatches(Common::consHoldsAfterDone(h, failed, QString(), T), "twitter", A));
    check("보류 — 멈춘 뒤 마저 다 되돌리면 그 판의 보류를 모두 거둔다(경로를 바꾸지 않은 판)", Common::consHoldsAfterDone(hp2, undo, QString(), T).isEmpty());
    // 검토 12회차 — 디스크가 빠진 채 이어 한 옮기기: 이어 하기의 start · done 은 붙어 있는 받은 곳(S2)만 sources 로 적는다(S1 은 skipped).
    //   그 판의 앞 보류(S1 · S2)를 갈아 치우지 않고 합친다 — 반쯤 옮긴 S1 은 다시 붙어도(다른 st_dev) 계속 쉰다. 다시 켠 감시도 그대로
    {
        const QString S1 = R + "/S1", S2 = R + "/S2";
        QDir().mkpath(S1 + "/twitter/carol");
        QDir().mkpath(S2 + "/twitter/dave");
        QJsonObject st5{{"ev", "start"}, {"cmd", "run"}, {"runId", "r5"}, {"mode", "move"}, {"did", true},
                        {"sources", QJsonArray{S1, S2}}, {"platforms", QJsonArray{"twitter"}}};
        QJsonArray h5 = Common::consHoldsAfterDone({}, st5, QString(), T);
        h5 = Common::consHoldsRelease(h5, QString(), "twitter\nerin");   // 사용자가 다시 켠 감시 하나
        const QString s1Id = Common::pathStableId(S1);
        QDir().rename(S1, R + "/S1-off");   // 멈춘 뒤 S1 이 빠짐
        QJsonObject rs{{"ev", "start"}, {"cmd", "resume"}, {"runId", "r5"}, {"mode", "move"}, {"did", true},
                       {"sources", QJsonArray{S2}}, {"skipped", QJsonArray{S1}}, {"platforms", QJsonArray{"twitter"}}};
        h5 = Common::consHoldsAfterDone(h5, rs, QString(), T);
        QJsonObject rd{{"cmd", "resume"}, {"runId", "r5"}, {"mode", "move"}, {"did", true}, {"ok", true},
                       {"sources", QJsonArray{S2}}, {"skipped", QJsonArray{S1}}, {"platforms", QJsonArray{"twitter"}},
                       {"counts", QJsonObject{{"placed", 2}, {"trashed", 2}}}};
        h5 = Common::consHoldsAfterDone(h5, rd, "move", T);
        const QJsonObject o5 = h5.size() == 1 ? h5[0].toObject() : QJsonObject();
        check("보류 — 디스크가 빠진 채 이어 한 옮기기: 그 판의 보류 하나에 빠진 S1 · 이어 한 S2 모두(S1 이 빠져 있는 동안에도)",
              h5.size() == 1 && o5["roots"].toArray().size() == 2 && Common::consHoldMatches(h5, "twitter", S1, "twitter\ncarol")
              && Common::consHoldMatches(h5, "twitter", S2, "twitter\ndave"), QString::fromUtf8(QJsonDocument(h5).toJson(QJsonDocument::Compact)));
        check("보류 — 이어 하기가 앞 보류의 '다시 켠 감시' 와 적어 둔 정체를 잃지 않는다",
              o5["released"].toArray().contains("twitter\nerin") && !Common::consHoldMatches(h5, "twitter", S2, "twitter\nerin")
              && !s1Id.isEmpty() && o5["ids"].toArray().contains(s1Id));
        QDir().mkpath(S1 + "/twitter/carol");   // 다시 붙음 — 새 정체(다른 inode · 실제 디스크면 다른 st_dev)
        check("보류 — 다시 붙은 S1(정체가 바뀜)도 같은 경로면 계속 쉰다", Common::pathStableId(S1) != s1Id
              && Common::consHoldMatches(h5, "twitter", S1, "twitter\ncarol") && Common::consDeliveryHeld(h5, S1 + "/twitter/carol/captures/c.html"));
        QJsonObject u5{{"cmd", "undo"}, {"runId", "r5"}, {"ok", true}, {"target", T}, {"mode", "move"}, {"platforms", QJsonArray{"twitter"}},
                       {"counts", QJsonObject{{"restored", 4}}}};
        check("보류 — 그 판을 다 되돌리면 S1 · S2 보류 모두 거둔다", Common::consHoldsAfterDone(h5, u5, QString(), T).isEmpty()
              && Common::consHoldsRelease(h5, "r5").isEmpty());
        // 다른 판의 보류 · 다른 판의 이어 하기는 서로 합치지 않는다
        QJsonObject other = rd;
        other["runId"] = "r6";
        const QJsonArray h6 = Common::consHoldsAfterDone(h5, other, "move", T);
        check("보류 — 다른 판(r6)의 끝은 r5 보류에 손대지 않고 제 보류(S2 만)를 단다", h6.size() == 2
              && h6[0].toObject()["roots"].toArray().size() == 2 && h6[1].toObject()["roots"].toArray() == QJsonArray{S2});
    }
    // 5. '새 트윗 확인' — 기억한 계정 폴더가 지금 트위터 저장 경로 안인가
    check("새 트윗 확인 — 지금 경로 안의 계정 폴더면 된다(링크 철자 · 끝 '/' 도)", Common::consTwitterDirCurrent(A + "/twitter/alice", A)
          && Common::consTwitterDirCurrent(A + "/twitter/alice", L + "/"));
    check("새 트윗 확인 — 저장 경로가 바뀌었거나(모을 곳) · 계정 폴더가 없어졌거나 · 기억이 없으면 받지 않는다",
          !Common::consTwitterDirCurrent(A + "/twitter/alice", T) && !Common::consTwitterDirCurrent(A + "/twitter/gone", A)
          && !Common::consTwitterDirCurrent(QString(), A) && !Common::consTwitterDirCurrent(A + "/twitter", A));
    // 14회차 — 견줄 경로는 마지막 수집이 실제로 저장한 곳: 보조 경로로 저장한 판 · 제 경로로 받은 内閣会 감시 뒤에도 '새 트윗 확인' 이 된다
    check("새 트윗 확인 — 마지막 수집이 설정과 다른 곳(보조 경로 · 감시의 경로)에 저장했으면 그곳과 견준다",
          Common::consTwitterDirCurrent(A + "/twitter/alice", Common::consTwitterCheckRoot(QJsonObject{{"path", A}}, T))
          && !Common::consTwitterDirCurrent(A + "/twitter/alice", Common::consTwitterCheckRoot(QJsonObject{{"path", T}}, A)));
    check("새 트윗 확인 — 마지막 경로가 비었으면(저장 경로를 비운 뒤) 지금 설정과 견준다",
          Common::consTwitterCheckRoot(QJsonObject(), " " + A + " ") == A && Common::consTwitterCheckRoot(QJsonObject{{"path", ""}}, A) == A);
}

// ── 합치기가 쓴 장부를 수집기(QXlsx)로 — 검토 10회차 ─────────────────────────────────────────────────────────────
// 흘려 쓰기(openpyxl 쓰기 전용)는 <dimension> 을 쓰지 않았고, QXlsx 는 그때 lastColumn()=0 으로 읽어 트위터 수집기의 다음 저장
// (saveExcelStreaming 의 Step 1 · Step 5)이 22~38칸을 모든 줄에서 지웠다. unit_common.py 가 도우미로 합친 장부(흘려 쓰기 · 통째로 ×
// 트위터 38칸 · 블루스카이)를 UT_CONS_DIM 에 두고, 여기서 QXlsx 로 열어 크기를 보고 수집기의 읽기 · 다시 쓰기를 그대로 돌린다.

// TwitterCollector::saveExcelStreaming 의 Step 1(있는 장부 읽기) · Step 4(정렬) · Step 5(새로 쓰기)를 그대로 옮긴 것 — 앱의 수집기는
// 이 시험 실행 파일에 묶이지 않는다(네트워크 · 백엔드). 바꾸면 TwitterCollector.cpp 와 함께 바꾼다.
static bool collectorResave(const QString &filepath, const QStringList &headers, const QStringList &newRow, int *lastColUsed)
{
    QList<QStringList> existingRows;
    {
        QXlsx::Document existingDoc(filepath);
        if (!existingDoc.isLoadPackage()) return false;
        const int existingLastRow = existingDoc.dimension().lastRow();
        int lastCol = existingDoc.dimension().lastColumn();
        if (lastCol < 21) lastCol = 21;
        *lastColUsed = lastCol;
        const int nCols = int(headers.size());
        for (int r = 2; r <= existingLastRow; ++r) {
            QStringList rowData;
            rowData.reserve(qMax(lastCol, nCols));
            for (int c = 1; c <= lastCol; ++c) rowData << existingDoc.read(r, c).toString();
            while (rowData.size() < nCols) rowData << "";
            if (rowData[0].startsWith("─") || rowData[0].startsWith("===")) continue;
            if (rowData[0].trimmed().isEmpty()) continue;
            existingRows.append(rowData);
        }
    }
    QList<QStringList> mergedRows;
    QSet<QString> seenIds;
    auto pushUnique = [&](const QList<QStringList> &src) {
        for (const auto &r : src) {
            const QString id = r.size() > 0 ? r[0] : "";
            if (id.isEmpty() || seenIds.contains(id)) continue;
            seenIds.insert(id);
            mergedRows.append(r);
        }
    };
    pushUnique(QList<QStringList>{newRow});   // 새 데이터 우선
    pushUnique(existingRows);
    std::sort(mergedRows.begin(), mergedRows.end(), [](const QStringList &a, const QStringList &b) {
        return (a.size() > 14 ? a[14] : "") > (b.size() > 14 ? b[14] : "");
    });
    ExcelWriter writer;
    writer.writeHeader(headers, QColor("#0070C0"));
    int row = 2;
    for (const auto &rowData : mergedRows) writer.writeRow(row++, rowData);
    return writer.save(filepath);
}

static void testConsLedgerDimension()
{
    const QString dir = qEnvironmentVariable("UT_CONS_DIM");
    QFile mf(dir + "/manifest.json");
    const bool opened = !dir.isEmpty() && mf.open(QIODevice::ReadOnly);
    const QJsonArray man = opened ? QJsonDocument::fromJson(mf.readAll()).array() : QJsonArray();
    QSet<QString> kinds;
    for (const auto &v : man) kinds << v.toObject()["kind"].toString() + "/" + v.toObject()["took"].toString();
    check("합친 장부(도우미) — 흘려 쓰기 · 통째로 × 트위터 · 블루스카이를 모두 만들었다",
          kinds == QSet<QString>{"twitter/stream", "twitter/full", "bluesky/stream", "bluesky/full"},
          QStringList(kinds.values()).join(", ") + (opened ? "" : " (manifest 없음: " + dir + ")"));
    for (const auto &v : man) {
        const QJsonObject o = v.toObject();
        const QString f = o["file"].toString(), tag = o["kind"].toString() + "/" + o["took"].toString();
        const int rows = o["rows"].toInt(), cols = o["cols"].toInt();
        QXlsx::CellRange d;
        {
            QXlsx::Document doc(f);
            d = doc.dimension();
        }
        check(qPrintable("합친 장부 " + tag + " — QXlsx 가 읽는 크기(lastRow · lastColumn)가 실제와 같다 · 도우미의 확인도 통과"),
              d.firstRow() == 1 && d.firstColumn() == 1 && d.lastRow() == rows && d.lastColumn() == cols
                  && o["verify"].toString().isEmpty() && o["added"].toInt() == 4,
              QString("QXlsx %1,%2..%3,%4 · 실제 %5줄 %6칸 · verify='%7' · added=%8").arg(d.firstRow()).arg(d.firstColumn())
                  .arg(d.lastRow()).arg(d.lastColumn()).arg(rows).arg(cols).arg(o["verify"].toString()).arg(o["added"].toInt()));
        if (o["kind"].toString() != "twitter") continue;
        // 수집기의 다음 저장 — 새 글 하나를 더해 다시 쓴 뒤 옛 줄의 22~38칸이 그대로인가(읽을 때 칸 수에 기대지 않고 38칸을 직접 읽어 견준다)
        QStringList headers;
        QHash<QString, QStringList> truth;
        int nonEmpty = 0;
        {
            QXlsx::Document doc(f);
            for (int c = 1; c <= 38; ++c) headers << doc.read(1, c).toString();
            for (int r = 2; r <= rows; ++r) {
                QStringList cells;
                for (int c = 1; c <= 38; ++c) cells << doc.read(r, c).toString();
                for (int c = 21; c < 38; ++c) nonEmpty += !cells[c].isEmpty();
                truth.insert(cells[0], cells);
            }
        }
        const QString copy = f + ".collector.xlsx";
        QFile::remove(copy);
        QFile::copy(f, copy);
        QStringList fresh;
        for (int c = 0; c < 38; ++c) fresh << (c == 0 ? "999999" : c == 14 ? "2099-01-01 00:00:00" : QString("new-%1").arg(c));
        int lastColUsed = 0;
        const bool saved = collectorResave(copy, headers, fresh, &lastColUsed);
        int lost = 0, seen = 0;
        {
            QXlsx::Document doc(copy);
            const int last = doc.dimension().lastRow();
            for (int r = 2; r <= last; ++r) {
                const QString id = doc.read(r, 1).toString();
                const auto it = truth.constFind(id);
                if (it == truth.constEnd()) continue;
                ++seen;
                for (int c = 22; c <= 38; ++c) lost += doc.read(r, c).toString() != it->at(c - 1);
            }
        }
        check(qPrintable("합친 장부 " + tag + " — 트위터 수집기의 다음 저장이 옛 줄의 22~38칸(conversation_id … quoted_author)을 지킨다"),
              headers.size() == 38 && headers[21] == "conversation_id" && nonEmpty > 0 && saved && lastColUsed == 38
                  && seen == truth.size() && lost == 0,
              QString("lastCol=%1 · 옛 줄 %2/%3 · 지워진 칸 %4 · 저장=%5").arg(lastColUsed).arg(seen).arg(truth.size()).arg(lost).arg(saved));
    }
}

// unit_common.py 의 디스크 이미지 시험이 부른다 — ut_common --hold <보류의 뿌리> <적어 둔 정체> <감시 경로>
static int holdProbe(const QStringList &a)
{
    const QString w = a.value(2);
    const QJsonArray h{QJsonObject{{"runId", "r"}, {"kind", "move"}, {"roots", QJsonArray{a.value(0)}}, {"ids", QJsonArray{a.value(1)}},
                                   {"platforms", QJsonArray{"twitter"}}}};
    const QJsonObject o{{"watch", Common::consHoldMatches(h, "twitter", w)}, {"now", Common::pathIdentity(w)}, {"stable", Common::pathStableId(w)},
                        {"delivery", Common::consDeliveryHeld(h, w + "/twitter/alice/captures/c.html")}};
    std::printf("%s\n", QJsonDocument(o).toJson(QJsonDocument::Compact).constData());
    return 0;
}

// 판의 셈(core/RunTally.h) — 수 · 하위 판의 묶음 · 끝 판정 · 이름 찾기 · 깃발 겹치기 · 스레드 둘
// 받지 못한 그림의 셈(검토 18회차) — 무엇이 '오류' 이고 무엇이 알리기만 할 일인가
static void testMediaTally()
{
    struct Case { const char *what; int had, got, refused, cut, unwritten; bool failed; };
    static const Case cases[] = {
        {"아무것도 없음", 0, 0, 0, 0, 0, false},          {"다 받음", 3, 5, 0, 0, 0, false},
        {"하나만 거절(지워진 그림)", 0, 9, 1, 0, 0, false}, {"그림이 하나뿐인데 지워짐", 0, 0, 1, 0, 0, false},
        {"새것 모두 거절 · 전에 받은 것이 있음", 1, 0, 40, 0, 0, false},
        {"하나도 없고 다섯이 거절", 0, 0, 5, 0, 0, true},   {"하나도 없고 하나가 끊김", 0, 0, 0, 1, 0, true},
        {"셋 끊기고 셋 받음", 0, 3, 0, 3, 0, false},        {"넷 끊기고 셋 받음", 0, 3, 0, 4, 0, true},
        {"둘 끊김 · 전에 받은 것이 있음", 5, 0, 0, 2, 0, false}, {"셋 끊김 · 전에 받은 것뿐", 5, 0, 0, 3, 0, true},
        {"하나를 쓰지 못함", 9, 90, 0, 0, 1, true}};
    QStringList off;
    for (const Case &c : cases) {
        MediaTally m;
        for (int i = 0; i < c.had; ++i) m.had();
        for (int i = 0; i < c.got; ++i) m.got();
        for (int i = 0; i < c.refused; ++i) m.miss(404, QString("글 %1").arg(i));
        for (int i = 0; i < c.cut; ++i) m.miss(0);
        for (int i = 0; i < c.unwritten; ++i) m.miss(-1);
        if (m.failed() != c.failed || m.missed() != c.refused + c.cut + c.unwritten) off << QString::fromUtf8(c.what);
    }
    check("받지 못한 그림 — 열두 가지에서 '오류' 와 알리기만 할 일을 가린다", off.isEmpty(), off.join(" · "));
    MediaTally m;
    for (int i = 0; i < 6; ++i) m.miss(403, QString("글 %1").arg(i / 2));
    m.miss(0, "글 9");
    m.miss(-1);
    const QString said = m.words();
    check("받지 못한 그림 — 까닭마다의 수와 예 셋까지(같은 글은 한 번)", said.contains("8개를") && said.contains("쓰지 못함 1") && said.contains("끊김 1") && said.contains("주지 않음 6")
              && said.contains("(예: 글 0 · 글 1 · 글 2)"), said);
}

// 서버가 잠시 바쁜 것(408 · 429 · 5xx)은 '지워졌거나 막힘' 이 아니다 — 많으면 '오류' 로 끝내 다음 판에 다시 받게 한다(검토 19회차)
static void testMediaBusy()
{
    struct Case { const char *what; int had, got, busy, refused, cut; bool failed; };
    static const Case cases[] = {{"하나뿐인데 바쁨", 0, 0, 1, 0, 0, false}, {"다섯이 모두 바쁨", 0, 0, 5, 0, 0, true}, {"바쁨 둘 · 거절 셋", 0, 0, 2, 3, 0, true},
                                 {"셋 바쁨 · 전에 받은 것뿐", 5, 0, 3, 0, 0, true}, {"셋 바쁨 · 셋 받음", 5, 3, 3, 0, 0, false},
                                 {"바쁨 둘 · 끊김 하나 · 둘 받음", 0, 2, 2, 0, 1, true}, {"아홉 받고 둘 바쁨", 0, 9, 2, 0, 0, false}};
    QStringList off;
    for (const Case &c : cases) {
        MediaTally m;
        for (int i = 0; i < c.had; ++i) m.had();
        for (int i = 0; i < c.got; ++i) m.got();
        for (int i = 0; i < c.busy; ++i) m.miss(QList<int>{429, 503, 408, 500, 599}.at(i % 5));
        for (int i = 0; i < c.refused; ++i) m.miss(404);
        for (int i = 0; i < c.cut; ++i) m.miss(0);
        if (m.failed() != c.failed || m.missed() != c.busy + c.refused + c.cut) off << QString::fromUtf8(c.what);
    }
    check("받지 못한 그림 — 서버가 바쁜 것은 끊긴 것처럼 센다(일곱 가지)", off.isEmpty(), off.join(" · "));
    MediaTally m;
    m.miss(503); m.miss(429); m.miss(410);
    check("받지 못한 그림 — 바쁜 것과 지워진 것을 나눠 말하고, 무엇인지 부르는 쪽이 정한다",
          m.words(QStringLiteral("작품")).contains("작품 3개를") && m.words().contains("서버가 잠시 주지 않음 2") && m.words().contains("서버가 주지 않음 1"), m.words(QStringLiteral("작품")));
}

// 대상 칸의 글(이름 · '@이름' · 주소)에서 이름만 — 화면의 _targetFromText 도 같은 표(fixtures/targets.json)로 본다(unit_run_state.py)
static void testTargetNames()
{
    QFile f(qEnvironmentVariable("UT_TARGETS"));
    const QJsonArray rows = f.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(f.readAll()).array() : QJsonArray();
    QStringList off;
    for (const QJsonValue &v : rows) {
        const QString p = v.toArray().at(0).toString(), typed = v.toArray().at(1).toString(), want = v.toArray().at(2).toString();
        if (const QString got = targetName(p, typed); got != want) off << QString("%1 '%2' → '%3'(바라는 것 '%4')").arg(p, typed, got, want);
    }
    check("대상 칸의 글 → 이름(주소 · '@' 이름 · 이름이 없는 주소)", rows.size() > 50 && off.isEmpty(), QString("%1줄 %2").arg(rows.size()).arg(off.join(" / ")));
    const QString work = QStringLiteral("https://www.pixiv.net/artworks/12");
    check("픽시브 · 디스코드의 글은 그대로 둔다(번호 · 작품의 주소는 수집기가 읽는다)", targetName("pixiv", ' ' + work) == work && targetName("discord", "a.b/c") == "a.b/c");

    // 한 자리 한 판 — 묶음 안은 같은 자리, 묶음끼리는 다른 자리
    struct Spot { const char *platform; QJsonObject config; QString dir; };
    const QJsonArray me{QJsonObject{{"handle", "Me.bsky.social"}}, QJsonObject{{"handle", "other.example.com"}}};
    const QString nfc = QStringLiteral("/d/\uAC00"), nfd = QStringLiteral("/d/\u1100\u1161");      // '가' 를 두 가지로 적은 것
    const auto t = [](const char *target, const char *type = "") { return QJsonObject{{"target", target}, {"type", type}}; };
    const QList<QList<Spot>> spots = {
        {{"twitter", t("foo", "tweets"), nfc}, {"twitter", t("@Foo", "media"), nfd}, {"twitter", t("https://x.com/foo/status/1"), nfc + "/"}, {"twitter", QJsonObject{{"username", "foo"}}, nfc}},
        {{"twitter", t("foo", "tweets"), "/d"}},
        {{"twitter", t("bar", "tweets"), "/d"}},
        {{"twitter", t("https://x.com/foo/status/77", "favoriters"), "/d"}, {"twitter", t("77", "favoriters"), "/d"}},
        {{"twitter", t("77", "retweeters"), "/d"}},
        {{"twitter", t("https://x.com/i/lists/5", "list"), "/d"}, {"twitter", t("5", "list"), "/d"}},
        {{"twitter", t("", "bookmarks"), "/d"}}, {{"twitter", t("", "blocks"), "/d"}},
        {{"bluesky", t("a.bsky.social"), "/d"}, {"bluesky", t("@A.bsky.social", "likes"), "/d"}, {"bluesky", t("https://bsky.app/profile/a.bsky.social"), "/d"}},
        {{"bluesky", t("a.example.com"), "/d"}},
        {{"bluesky", QJsonObject{{"target", ""}, {"accounts", me}}, "/d"}, {"bluesky", QJsonObject{{"target", "me.bsky.social"}, {"accounts", me}}, "/d"}},
        {{"pixiv", t("12"), "/d"}, {"pixiv", t("https://www.pixiv.net/en/users/12/artworks"), "/d"}, {"pixiv", t("https://www.pixiv.net/users/12"), "/d"}},
        {{"fanbox", t("@foo"), "/d"}, {"fanbox", t("https://foo.fanbox.cc/"), "/d"}, {"fanbox", t("https://www.fanbox.cc/@foo/posts/3"), "/d"}},
        {{"tumblr", t("foo"), "/d"}, {"tumblr", t("https://www.tumblr.com/foo"), "/d"}, {"tumblr", t("foo.tumblr.com"), "/d"}},
        {{"discord", QJsonObject{{"server", "1"}, {"channel", "2"}}, "/d"}}, {{"discord", QJsonObject{{"server", "1"}, {"channel", "3"}}, "/d"}}};
    QSet<QString> all;
    for (int i = 0; i < spots.size(); ++i) {
        QSet<QString> here;
        for (const Spot &s : spots.at(i)) here.insert(collectPlace(s.platform, s.config, s.dir));
        if (here.size() != 1 || all.contains(*here.begin())) off << QString("묶음 %1: %2").arg(i).arg(QStringList(here.cbegin(), here.cend()).join(" | ").replace('\n', ' '));
        all.unite(here);
    }
    check("한 자리 한 판 — 적은 꼴이 달라도 같은 대상은 같은 자리, 다른 대상 · 종류 · 경로는 다른 자리", off.isEmpty() && all.size() == spots.size(), off.join(" / "));
}

// 이름을 줄일 때 — 확장자 · 번호가 든 꼬리는 지킨다(검토 19회차: 긴 첨부 둘이 확장자를 잃고 한 이름이 되어 둘째를 받지 않았다)
static void testFitFilename()
{
    QStringList off;
    const QList<QPair<QString, QString>> plain = {{"사진", ".jpg"}, {"CON", ".jpg"}, {"a: b?", " (2).png"}, {"끝이 점.", ""}, {"", ".zip"}, {"x", ""}, {"名前/別名", " [123].tar.gz"},
                                                  {"a.jpg (1)", ".jpg"}, {" 앞뒤 빈칸 ", ".txt"}, {"com1", ""}, {"그림", "."}};
    for (const auto &[stem, tail] : plain)
        if (FileHelper::fitFilename(stem, tail) != FileHelper::sanitizeFilename(stem + tail)) off << stem + tail + " → " + FileHelper::fitFilename(stem, tail);
    check("줄일 것이 없는 이름은 예전 이름 그대로(받아 둔 파일을 알아본다)", off.isEmpty(), off.join(" / "));
    off.clear();
    const QString tail = QStringLiteral(" (123456789).zip");
    for (const QString &stem : {QString("あ").repeated(150), QString("a").repeated(400), QString::fromUtf8("😀").repeated(120), QString("a.zip ").repeated(60), QString("가: ").repeated(90)}) {
        const QString name = FileHelper::fitFilename(stem, tail);
        if (!name.endsWith(tail) || name.size() > 200 || name.toUtf8().size() > 255 || !name.isValidUtf16() || name.size() < 60) off << name.right(40);
        if (name == FileHelper::fitFilename(stem, QStringLiteral(" (987654321).zip"))) off << "번호가 다른데 같은 이름";
    }
    check("긴 이름은 앞쪽을 줄여 번호와 확장자를 지킨다(글자 · 바이트 한계 · 짝 글자)", off.isEmpty(), off.join(" / "));
    check("꼬리의 못 쓰는 글자도 바꾼다", FileHelper::fitFilename(QString("あ").repeated(150), " (a:b).zip").endsWith(FileHelper::sanitizeFilename("x (a:b).zip").mid(1)));
}

// 받기 둘(downloadFile · downloadFileEx)이 받지 못한 까닭을 같은 말로 남긴다 — 거절한 번호 · 닿지 못함 0
static void testDownloadStatus(const QString &root)
{
    QTcpServer srv;
    srv.listen(QHostAddress::LocalHost, 0);
    const QString base = QString("http://127.0.0.1:%1/").arg(srv.serverPort());
    QStringList got;
    QThread *t = QThread::create([&]() {
        HttpClient http;
        for (const char *what : {"404", "503", "cut"}) {
            http.downloadFile(base + what, root + "/dl_a_" + what, {});
            const int a = http.lastDownloadStatus();
            const auto r = http.downloadFileEx(base + what, root + "/dl_b_" + what, {});
            got << QString("%1 %2 %3 %4").arg(what).arg(a).arg(http.lastDownloadStatus()).arg(r.success || QFile::exists(root + "/dl_b_" + what) ? "받음" : "-");
        }
    });
    t->start();
    QElapsedTimer clock;
    clock.start();
    while (!t->isFinished() && clock.elapsed() < 60000) {
        if (!srv.waitForNewConnection(200)) continue;
        QTcpSocket *s = srv.nextPendingConnection();
        QByteArray ask;
        while (!ask.contains("\r\n\r\n") && s->waitForReadyRead(5000)) ask += s->readAll();
        const QByteArray path = ask.split(' ').value(1);
        if (path == "/cut") s->write("HTTP/1.1 200 OK\r\nContent-Length: 100000\r\n\r\nabc");      // 다 주지 않고 끊는다
        else s->write("HTTP/1.1 " + path.mid(1) + " No\r\nContent-Length: 2\r\nConnection: close\r\n\r\nno");
        s->flush();
        s->waitForBytesWritten(2000);
        s->disconnectFromHost();
        if (s->state() != QAbstractSocket::UnconnectedState) s->waitForDisconnected(2000);
        s->deleteLater();
    }
    t->wait(20000);
    delete t;
    check("받지 못한 까닭 — 받기 둘이 같은 번호를 남긴다(404 · 503 · 도중에 끊김 0)", got == QStringList{"404 404 404 -", "503 503 503 -", "cut 0 0 -"}, got.join(" / "));
}

static void testRunTally()
{
    using Flag = RunFlagScope::Flag;
    const auto up = []() { return Flag(std::make_shared<std::atomic<bool>>(true)); };
    const QString kRun = QStringLiteral("수집 중"), kDone = QStringLiteral("완료"), kError = QStringLiteral("오류");
    const auto pair = [](const RunTally &r) { return QString("%1 · %2").arg(r.posts()).arg(r.media()); };

    // ── 판 밖 ──
    {
        NestedRun lone("tweets");
        lone.forgive();
        check("판의 셈 — 판 밖(메인 스레드)에서 연 하위 판은 아무 일도 하지 않는다", !RunTally::here() && !lone.failed() && !lone.succeeded());
    }
    // ── 수 ──
    {
        RunTally r("twitter", "twitter#3", up());
        r.note(0, 0, kRun);
        const QString none = pair(r);
        r.note(5, 2, kRun);
        r.note(0, 0, QStringLiteral("차례 기다리는 중"));
        r.note(0, 0, kDone);
        r.note(0, 0, kError);
        check("판의 셈 — 하위 판이 없으면 알린 수 그대로이고, 0 · 0 은 어떤 상태와 와도 지우지 않는다", none == "0 · 0" && pair(r) == "5 · 2", none + " / " + pair(r));
        r.note(7, 0, kRun);
        const QString text = pair(r);
        r.note(0, 4, kRun);
        check("판의 셈 — 한쪽만 0 이면 둘 다 새 수다(글만 · 미디어만 받는 판)", text == "7 · 0" && pair(r) == "0 · 4", text + " / " + pair(r));
    }
    // ── 묶음 ──
    {
        RunTally r("twitter", "twitter", up());
        { NestedRun n("tweets"); r.note(10, 3, kDone); }
        { NestedRun n("tweets"); r.note(14, 2, kDone); }
        const QString same = pair(r);
        { NestedRun n("likes"); r.note(6, 1, kDone); }
        const QString other = pair(r);
        { NestedRun n; r.note(500, 9, kDone); }                    // 팔로워 목록 — 글이 아니다
        const QString people = pair(r);
        { NestedRun n("bookmarks"); r.note(0, 0, kDone); }          // 하나도 없던 묶음
        check("판의 셈 — 같은 묶음은 글은 큰 쪽 · 미디어는 합", same == "14 · 5", same);
        check("판의 셈 — 다른 묶음은 더하고, 이름 없는 하위 판은 세지 않는다", other == "20 · 6" && people == other && pair(r) == other, other + " / " + people);
    }
    {
        RunTally r("discord", "discord", up());
        for (const QString server : {QStringLiteral("s1"), QStringLiteral("s2")}) {
            NestedRun a(server);
            for (int i = 1; i <= 2; ++i) { NestedRun b("general"); r.note(10 * i, i, kDone); }
            r.note(99, 99, kDone);                                  // 안에서 나눠 센 칸이 스스로 말한 수
        }
        const QString two = pair(r);
        { NestedRun a; NestedRun b("general"); r.note(70, 7, kDone); }
        check("판의 셈 — 두 겹: 바깥이 다르면 안쪽 이름이 같아도 다른 묶음이고, 바깥 칸이 말한 합은 두 번 세지 않는다", two == "40 · 6", two);
        check("판의 셈 — 세지 않는 하위 판의 안쪽도 세지 않는다", pair(r) == two, pair(r));
    }
    // ── 도는 동안 수가 줄지 않는다(열고 닫는 순간에도) ──
    {
        RunTally r("twitter", "twitter", up());
        int p = 0, m = 0, looks = 0;
        QStringList drops;
        const auto look = [&](const QString &when) {
            if (r.posts() < p || r.media() < m) drops << QString("%1: %2 · %3 → %4").arg(when).arg(p).arg(m).arg(pair(r));
            p = r.posts(); m = r.media(); ++looks;
        };
        const auto fill = [&](const QString &when, int posts) {
            r.note(0, 0, kRun); look(when);
            for (int i = 1; i <= 3; ++i) { r.note(posts * i, i, kRun); look(when); }
            r.note(0, 0, kDone); look(when);
        };
        r.note(0, 0, kRun);
        QString before, after;
        for (const char *group : {"tweets", "tweets", "", "likes"}) {
            const QString g = QString::fromLatin1(group);
            { NestedRun n(g); look(g + " 열기"); fill(g, g == "likes" ? 2 : 5); before = pair(r); }
            after = pair(r);
            if (before != after) drops << g + " 닫기: " + before + " → " + after;
            look(g + " 닫기");
        }
        {
            NestedRun n("lists"); look("lists 열기");
            for (const char *in : {"a", "b", "a"}) { { NestedRun k(QString::fromLatin1(in)); look("안쪽 열기"); fill("안쪽", 4); } look("안쪽 닫기"); }
        }
        look("lists 닫기");
        check("판의 셈 — 하위 판을 열고 닫는 동안 수가 한 번도 줄지 않는다", drops.isEmpty() && looks > 40, drops.join(" / ").left(300));
        check("판의 셈 — 그 끝의 수", pair(r) == "45 · 18", pair(r));
    }
    // ── 끝 판정 ──
    {
        struct End { bool failed; int fatal; };
        const auto end = [&](const std::function<void(RunTally &)> &body) { RunTally r("twitter", "twitter", up()); body(r); return End{r.failed(), r.fatal()}; };
        const auto good = [](const End &e) { return !e.failed && e.fatal == 0; };

        check("판의 끝 — 아무 말 없이 돌아오면 실패가 아니고, 오류 줄만 남기고 돌아오면 실패다",
              good(end([](RunTally &) {})) && end([](RunTally &r) { r.noteError(); }).failed);
        check("판의 끝 — '완료' 면 오류 줄이 있어도 실패가 아니다", good(end([&](RunTally &r) { r.noteError(); r.note(3, 0, kDone); })));
        check("판의 끝 — '오류' 는 실패다(수가 있어도, 영어로 말해도). 마지막 말이 이긴다",
              end([&](RunTally &r) { r.note(3, 1, kError); }).failed && end([](RunTally &r) { r.note(0, 0, QStringLiteral("Error")); }).failed
              && end([&](RunTally &r) { r.note(0, 0, kDone); r.note(0, 0, kError); }).failed
              && good(end([&](RunTally &r) { r.note(0, 0, kError); r.note(0, 0, kDone); })));
        check("판의 끝 — 통째로 실패했다고 적으면 '완료' 라 해도 실패다", end([&](RunTally &r) { r.noteFatal(); r.note(3, 0, kDone); }).failed);
        check("판의 끝 — '중단됨' 은 셈의 끝이 아니다(멈춤은 깃발이 안다)", good(end([](RunTally &r) { r.note(3, 0, QStringLiteral("중단됨")); })));

        const End sub = end([&](RunTally &r) { { NestedRun n("tweets"); r.note(0, 0, kError); } r.note(3, 0, kDone); });
        const End twice = end([&](RunTally &r) { { NestedRun n("tweets"); r.noteFatal(); r.note(0, 0, kError); } r.note(3, 0, kDone); });
        const End deep = end([&](RunTally &r) { { NestedRun a("s1"); { NestedRun b("c1"); r.note(0, 0, kError); } r.note(0, 0, kError); } r.note(3, 0, kDone); });
        const End two = end([&](RunTally &r) { for (int i = 0; i < 2; ++i) { NestedRun n("tweets"); r.note(0, 0, kError); } r.note(3, 0, kDone); });
        check("판의 끝 — 하위 판의 '오류' 는 판의 실패로 한 번만 센다(수집기가 이미 적었어도, 두 겹이어도)",
              sub.failed && sub.fatal == 1 && twice.failed && twice.fatal == 1 && deep.failed && deep.fatal == 1 && two.fatal == 2,
              QString("%1 %2 %3 %4").arg(sub.fatal).arg(twice.fatal).arg(deep.fatal).arg(two.fatal));
        check("판의 끝 — 하위 판의 '완료' 는 판의 끝이 아니다", end([&](RunTally &r) { { NestedRun n("tweets"); r.note(3, 0, kDone); } r.noteError(); }).failed);
        check("판의 끝 — 하위 판이 오류 줄만 남겼고 판이 '완료' 면 실패가 아니다",
              good(end([&](RunTally &r) { { NestedRun n("tweets"); r.noteError(); } r.note(3, 0, kDone); })));

        check("판의 끝 — 봐준 하위 판의 실패는 세지 않는다(안쪽의 실패도)",
              good(end([&](RunTally &r) { { NestedRun n("c1"); n.forgive(); r.noteFatal(); r.note(0, 0, kError); } r.note(3, 0, kDone); }))
              && good(end([&](RunTally &r) { { NestedRun a("s1"); a.forgive(); { NestedRun b("c1"); r.note(0, 0, kError); } } r.note(3, 0, kDone); }))
              && good(end([&](RunTally &r) { { NestedRun a("s1"); { NestedRun b("c1"); b.forgive(); r.note(0, 0, kError); } } r.note(3, 0, kDone); })));
        const End around = end([&](RunTally &r) {
            { NestedRun n("tweets"); r.note(0, 0, kError); }
            { NestedRun n("c1"); n.forgive(); r.note(0, 0, kError); }
            r.note(3, 0, kDone);
        });
        check("판의 끝 — 봐주어도 그 앞의 실패는 남는다", around.failed && around.fatal == 1, QString::number(around.fatal));

        // 수집기 안에서 스스로 봐주기(보이지 않는 채널) — 열려 있는 가장 안쪽 하위 판만 봐주고, 부른 쪽은 forgiven() 으로 안다
        QStringList knows;
        const End within = end([&](RunTally &r) {
            { NestedRun n("c1"); knows << QString::number(int(n.forgiven())); RunTally::here()->forgive(); r.note(0, 0, kError);
              knows << QString::number(int(n.forgiven())) + QString::number(int(n.failed())); }
            { NestedRun a("s1"); { NestedRun b("c1"); RunTally::here()->forgive(); r.note(0, 0, kError); }
              knows << QString::number(int(a.forgiven())) + QString::number(int(a.failed())); }
            r.note(3, 0, kDone);
        });
        const End top = end([&](RunTally &r) { r.forgive(); r.noteFatal(); r.note(3, 0, kDone); });
        check("판의 끝 — 수집기가 안에서 봐줘도 같다: 그 하위 판만 · 판 자체는 봐줄 수 없다",
              good(within) && knows.join(' ') == "0 11 00" && top.failed && top.fatal == 1, knows.join(' ') + QString(" %1 %2").arg(within.fatal).arg(top.fatal));

        QStringList said;
        end([&](RunTally &r) {
            const auto tell = [&](const NestedRun &n) { said << QString("%1%2").arg(n.failed() ? "F" : "-", n.succeeded() ? "S" : "-"); };
            { NestedRun n("a"); tell(n); r.note(1, 0, kDone); tell(n); r.noteFatal(); tell(n); }
            { NestedRun n("b"); tell(n); r.note(0, 0, kError); tell(n); }
            { NestedRun n("c"); { NestedRun k("d"); r.note(0, 0, kError); } r.note(2, 0, kDone); tell(n); }
            { NestedRun n("e"); r.noteError(); tell(n); }
        });
        check("하위 판 — 실패했나 · '완료' 로 끝났나를 닫기 전에 안다(앞 하위 판의 실패는 제 것이 아니다)", said.join(' ') == "-- -S F- -- F- F- --", said.join(' '));
    }
    {
        RunTally r("asked", "asked#1", up());
        const bool fresh = !r.neverStarted() && !r.nested();
        r.noteNeverStarted();
        bool in = false;
        { NestedRun n("x"); in = r.nested(); }
        check("판의 셈 — 시작하지 못한 판은 그렇게만 적히고 실패가 아니다 · 하위 판 안인지 안다", fresh && r.neverStarted() && !r.failed() && in && !r.nested());
    }
    // ── 이름 찾기 · 깃발 겹치기 ──
    {
        const Flag a = up(), b = up(), c = up();
        const bool before = !RunTally::here() && RunFlagScope::nameHere().isEmpty() && !RunFlagScope::stoppedHere();
        bool outer, middle, inner, back, end;
        {
            RunTally r("twitter", "twitter#3", a);
            outer = RunTally::here() == &r && RunFlagScope::nameHere() == "twitter#3" && r.platform == "twitter" && r.wanted();
            {
                RunFlagScope s("youtube", b);                       // 판이 아닌 일 — 이름과 깃발만 바뀐다
                middle = RunFlagScope::nameHere() == "youtube" && RunTally::here() == &r && s.up() && !RunFlagScope::stoppedHere();
                b->store(false);
                middle = middle && RunFlagScope::stoppedHere() && !s.up() && r.wanted();
                {
                    RunTally q("bluesky", "bluesky", c);            // 판 안의 판
                    NestedRun n("posts");
                    q.note(4, 1, kRun);
                    inner = RunTally::here() == &q && RunFlagScope::nameHere() == "bluesky" && !RunFlagScope::stoppedHere() && q.nested() && !r.nested();
                    a->store(false);                                // 바깥 판을 멈춰도 안쪽은 제 깃발만 본다
                    inner = inner && !RunFlagScope::stoppedHere() && q.wanted() && !r.wanted() && r.posts() == 0 && q.posts() == 4;
                    a->store(true);
                }
                back = RunTally::here() == &r && RunFlagScope::nameHere() == "youtube" && RunFlagScope::stoppedHere();
            }
            back = back && RunFlagScope::nameHere() == "twitter#3" && !RunFlagScope::stoppedHere();
            a->store(false);
            end = RunFlagScope::stoppedHere() && !r.wanted();
        }
        end = end && !RunTally::here() && RunFlagScope::nameHere().isEmpty() && !RunFlagScope::stoppedHere();
        RunFlagScope bare("crawl", nullptr);
        check("판의 이름 — 겹치면 안쪽 것이 잡히고, 닫히면 바깥 것으로 돌아온다", before && outer && inner && back && end,
              QString("%1%2%3%4%5").arg(before).arg(outer).arg(inner).arg(back).arg(end));
        check("실행 깃발 — 겹치면 안쪽 깃발만 본다 · 깃발이 없는 일은 멈춘 것이 아니다", middle && inner && bare.up() && !RunFlagScope::stoppedHere());
    }
    {
        const char *const ends[] = {"완료", "Done", "오류", "Error", "중단됨", "중지됨", "Stopped"};
        const char *const going[] = {"", "수집 중", "마무리 중", "차례 기다리는 중", "다운로드 3/7", "오류 3개", "완료 직전"};
        QStringList wrong;
        for (const char *s : ends) if (!RunTally::isEndStatus(QString::fromUtf8(s))) wrong << QString::fromUtf8(s);
        for (const char *s : going) if (RunTally::isEndStatus(QString::fromUtf8(s))) wrong << QString::fromUtf8(s);
        check("판의 끝 — 끝 상태의 글 일곱만 끝으로 본다", wrong.isEmpty(), wrong.join(", "));
    }
    // ── 스레드 둘 — 서로의 수 · 이름 · 깃발이 섞이지 않는다 ──
    {
        struct Side { QString key; int posts; Flag flag; bool own = false, stopped = false, failed = false; QString sum; };
        Side side[2] = {{"twitter#0", 10, up()}, {"twitter#1", 7, up()}};
        QSemaphore ready, half, go;
        QList<QThread *> threads;
        for (Side &s : side) {
            Side *me = &s;
            threads << QThread::create([me, &ready, &half, &go, &kRun, &kError, &pair]() {
                const bool clean = !RunTally::here();
                RunTally r("twitter", me->key, me->flag);
                ready.release();
                go.acquire();                                       // 둘이 함께 떠난다
                bool own = clean;
                for (int i = 0; i < 4000; ++i) {
                    NestedRun n(i % 2 ? "tweets" : "likes");
                    r.note(me->posts, 1, kRun);
                    own = own && RunTally::here() == &r && RunFlagScope::nameHere() == me->key && !RunFlagScope::stoppedHere();
                }
                if (me->posts == 7) r.note(0, 0, kError);
                half.release();
                go.acquire();                                       // 그 사이 한쪽만 멈춘다
                me->own = own;
                me->stopped = RunFlagScope::stoppedHere() && !r.wanted();
                me->failed = r.failed();
                me->sum = pair(r);
            });
        }
        for (QThread *t : threads) t->start();
        ready.acquire(2);
        go.release(2);
        half.acquire(2);
        side[0].flag->store(false);
        const bool apart = !RunTally::here() && !RunFlagScope::stoppedHere();
        go.release(2);
        for (QThread *t : threads) { t->wait(); delete t; }
        check("판 둘이 함께 돌아도 수 · 이름이 섞이지 않는다", apart && side[0].own && side[1].own && side[0].sum == "20 · 4000" && side[1].sum == "14 · 4000",
              side[0].sum + " / " + side[1].sum);
        check("판 둘이 함께 돌아도 멈춤 · 실패는 그 판만의 것이다", side[0].stopped && !side[1].stopped && !side[0].failed && side[1].failed);
    }
}

int main(int argc, char **argv)
{
    qputenv("PYTHONDONTWRITEBYTECODE", "1");   // 앱과 같다(main.cpp) — 시험이 부르는 파이썬도 .pyc 를 남기지 않게
    QCoreApplication app(argc, argv);
    if (app.arguments().value(1) == "--hold") return holdProbe(app.arguments().mid(2));
    QTemporaryDir td;
    testWalkMarks(td.path());
    testNames(td.path());
    testIntegrity(td.path());
    testFileTimes(td.path());
    testJst();
    testCaptureName(td.path());
    testRobustCopy(td.path());
    testJstText();
    testPickPython();
    testOverrides(td.path());
    testExcelSave(td.path());
    testExcelText(td.path());
    testCarryOver(td.path());
    testUa();
    testConsPaths(td.path());
    testConsAliases(td.path());
    testCaptureDeliveryGuard();
    testConsLedgerDimension();
    testFitWindow();
    testConsHolds(td.path());
    testMediaTally();
    testMediaBusy();
    testTargetNames();
    testFitFilename();
    testDownloadStatus(td.path());
    testRunTally();
    std::printf("%s\n", g_fail ? "실패" : "통과");
    return g_fail ? 1 : 0;
}
