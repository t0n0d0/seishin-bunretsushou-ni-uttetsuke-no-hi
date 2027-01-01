#pragma once
// ═════════════════════════════════════════════════════════════════════════
// 판 하나(단일 수집 · 대상 목록의 줄 하나 · 새 트윗 확인 · 内閣会 폴링)의 셈과 결말 — 그 판을 도는 스레드에 붙어 있다.
//
//   수집기가 보낸 수 · 상태 · 오류는 여기에 그 판의 것으로만 모인다. 끝 상태('완료' · '오류')는 적어만 두고, 판이 정말 끝난 뒤
//   (파일 이름 맞추기 · 목록 만들기까지) 메인 스레드의 끝 처리가 화면에 한 번만 알린다.
//   ★ 예전에는 수집기가 부르는 대로 화면에 보냈다(2026-12-24). 그래서 '전체' 의 하위 판마다 '완료' 가 먼저 뜨고, 화면이 끝났다고 본 때와
//     다시 시작할 수 있는 때가 달랐고, 끝 신호가 센 수를 0 으로 지웠고, '오류' 로 끝난 판이 곧바로 'Done' 으로 덮였다.
//     실패 횟수도 앱에 하나뿐인 변수를 함께 도는 판들이 나눠 썼다.
//
//   한 스레드 안에서만 만진다(잠금 없음). 다른 스레드에는 값을 베껴 넘긴다. 화면 · Qt GUI 를 모르므로 단위 시험이 그대로 쓴다.
// ═════════════════════════════════════════════════════════════════════════
#include <QHash>
#include <QList>
#include <QString>
#include <atomic>
#include <memory>
#include <utility>

// 이 스레드가 하는 일의 이름과 '실행 깃발'. 캡쳐 · 차례 기다림처럼 어느 판에서 불렸는지 모르는 코드가 중지를 바로 보게 한다.
//   수집 · 확인 · 폴링은 RunTally 가 걸어 준다. 그 밖의 스레드(크롤 · 유튜브 뒤처리)는 이것만 건다.
//   겹쳐 걸면 안쪽이 이기고, 끝나면 바깥 것으로 돌아간다.
class RunFlagScope
{
public:
    using Flag = std::shared_ptr<std::atomic<bool>>;
    RunFlagScope(const QString &name, Flag flag) : m_name(name), m_flag(std::move(flag)), m_prev(t_here) { t_here = this; }
    ~RunFlagScope() { t_here = m_prev; }
    RunFlagScope(const RunFlagScope &) = delete;
    RunFlagScope &operator=(const RunFlagScope &) = delete;

    bool up() const { return !m_flag || m_flag->load(); }
    // 이 스레드의 일을 사용자가 멈췄나(깃발이 걸려 있지 않으면 아니다)
    static bool stoppedHere() { return t_here && !t_here->up(); }
    // 이 스레드의 일 이름 — 판의 열쇠("twitter#3")나 "crawl" · "youtube". 걸려 있지 않으면 빈 글
    static QString nameHere() { return t_here ? t_here->m_name : QString(); }

private:
    const QString m_name;
    Flag m_flag;
    RunFlagScope *m_prev;
    static inline thread_local RunFlagScope *t_here = nullptr;
};

class RunTally
{
public:
    RunTally(const QString &platformName, const QString &runKey, RunFlagScope::Flag flag)
        : platform(platformName), key(runKey), m_flag(runKey, std::move(flag)), m_prev(t_here)
    {
        m_frames.append(Frame());   // 바탕 칸 — 하위 판이 아닌 것
        t_here = this;
    }
    ~RunTally() { t_here = m_prev; }
    RunTally(const RunTally &) = delete;
    RunTally &operator=(const RunTally &) = delete;

    // 이 스레드가 도는 판(없으면 nullptr — 메인 스레드 · yt-dlp · 크롤)
    static RunTally *here() { return t_here; }

    const QString platform;   // "twitter"
    const QString key;        // "twitter" 또는 "twitter#3" — 깃발 · 화면 · 터미널이 함께 쓰는 이름

    bool wanted() const { return m_flag.up(); }          // 아직 멈추지 않았나
    bool nested() const { return m_frames.size() > 1; }  // 하위 판 안인가

    static bool isErrorStatus(const QString &s) { return s == QStringLiteral("오류") || s == QStringLiteral("Error"); }
    static bool isDoneStatus(const QString &s) { return s == QStringLiteral("완료") || s == QStringLiteral("Done"); }
    static bool isStoppedStatus(const QString &s)
    {
        return s == QStringLiteral("중단됨") || s == QStringLiteral("중지됨") || s == QStringLiteral("Stopped");
    }
    static bool isEndStatus(const QString &s) { return isErrorStatus(s) || isDoneStatus(s) || isStoppedStatus(s); }

    // 수집기가 알린 수와 상태. 0 · 0 은 '여기서는 모른다'(대기 · 오류 알림)라 센 수를 지우지 않는다.
    void note(int posts, int media, const QString &status)
    {
        Frame &f = m_frames.last();
        if (posts > 0 || media > 0) { f.posts = posts; f.media = media; }
        if (isErrorStatus(status)) f.end = End::Failed;
        else if (isDoneStatus(status)) f.end = End::Ok;
    }
    void noteError() { ++m_errors; }          // 오류 줄 하나
    void noteFatal() { ++m_fatal; }           // 판(또는 하위 판)이 통째로 실패했다
    void noteNeverStarted() { m_neverStarted = true; }   // 차례를 기다리다 멈췄다 — 아무것도 하지 않았다
    // 지금 열린 하위 판의 실패를 판 전체의 실패로 세지 않는다 — NestedRun::forgive 를 수집기 안에서 부르는 길. 하위 판이 아니면 아무 일도 하지 않는다
    void forgive() { if (m_frames.size() > 1) m_frames.last().forgiven = true; }

    // 이 판이 지금까지 받은 수. 하위 판이 센 것이 있으면 그 합이고(열려 있는 하위 판의 것도 넣는다), 없으면 판이 스스로 알린 수다.
    //   같은 묶음(같은 장부에 쌓는 것)의 글은 더하지 않고 큰 쪽을 둔다. 그래서 '전체' 가 도는 동안 수가 줄지 않고, 끝난 뒤에도 같다.
    int posts() const { return total(true); }
    int media() const { return total(false); }

    int errors() const { return m_errors; }
    int fatal() const { return m_fatal; }
    bool neverStarted() const { return m_neverStarted; }
    // 오류로 끝났나(하위 판이 모두 닫힌 뒤에 본다) — 수집기가 '오류' 라 했거나, 통째로 실패한 것이 있거나, 아무 끝 상태 없이 오류만 남기고
    //   돌아왔다. 그래서 제대로 끝난 길은 모두 '완료' 를 알려야 한다.
    bool failed() const
    {
        const End e = m_frames.first().end;
        return e == End::Failed || m_fatal > 0 || (e == End::None && m_errors > 0);
    }

private:
    friend class NestedRun;
    enum class End { None, Ok, Failed };
    struct Group { int posts = 0, media = 0; };
    struct Frame {
        QString path;             // 묶음 이름("messages/123"). 빈 것은 세지 않는다
        bool counted = false;
        bool split = false;       // 안에서 다시 나눠 셌다 — 제 수는 그 합이므로 따로 세지 않는다
        int posts = 0, media = 0;
        End end = End::None;
        int fatalAt = 0;          // 이 칸을 열 때의 m_fatal
        bool forgiven = false;
    };

    static void add(QHash<QString, Group> &to, const Frame &f)
    {
        if (!f.counted || f.split || (f.posts <= 0 && f.media <= 0)) return;
        Group &g = to[f.path];
        g.posts = qMax(g.posts, f.posts);
        g.media += f.media;
    }
    int total(bool wantPosts) const
    {
        QHash<QString, Group> all = m_groups;
        for (const Frame &f : m_frames) add(all, f);
        if (all.isEmpty()) return wantPosts ? m_frames.first().posts : m_frames.first().media;
        int n = 0;
        for (const Group &g : std::as_const(all)) n += wantPosts ? g.posts : g.media;
        return n;
    }

    void enter(const QString &group)
    {
        Frame f;
        Frame &up = m_frames.last();
        f.counted = !group.isEmpty() && (m_frames.size() == 1 || up.counted);
        if (f.counted) up.split = true;
        f.path = up.path.isEmpty() ? group : up.path + QLatin1Char('/') + group;
        f.fatalAt = m_fatal;
        m_frames.append(f);
    }
    bool frameFailed() const { return m_frames.last().end == End::Failed || m_fatal > m_frames.last().fatalAt; }
    void leave()
    {
        if (m_frames.size() < 2) return;
        const bool bad = frameFailed();
        const Frame f = m_frames.takeLast();
        if (f.forgiven) m_fatal = f.fatalAt;
        else if (bad && m_fatal == f.fatalAt) ++m_fatal;   // 수집기가 이미 센 실패는 두 번 세지 않는다
        add(m_groups, f);
    }

    RunFlagScope m_flag;
    RunTally *m_prev;
    QList<Frame> m_frames;
    QHash<QString, Group> m_groups;
    int m_errors = 0, m_fatal = 0;
    bool m_neverStarted = false;
    static inline thread_local RunTally *t_here = nullptr;
};

// 하위 판 하나('전체' 의 트윗 · 답글 …, 서버의 채널 하나). 만든 자리부터 블록이 끝날 때까지가 그 하위 판이다.
//   이 안에서 보낸 '완료' · '오류' 는 하위 판의 끝이지 판의 끝이 아니다. 판 밖(메인 스레드 등)에서는 아무 일도 하지 않는다.
//   group — 글 수를 셀 묶음 이름. 같은 장부에 쌓는 것끼리 같은 이름을 준다(큰 쪽을 둔다). 다른 이름은 더한다. 빈 이름은 세지 않는다
//   (팔로워 목록처럼 글이 아닌 것 — 화면의 수는 그대로 있고 상태 글만 바뀐다).
class NestedRun
{
public:
    explicit NestedRun(const QString &group = QString()) : m_run(RunTally::here()) { if (m_run) m_run->enter(group); }
    ~NestedRun() { if (m_run) m_run->leave(); }
    NestedRun(const NestedRun &) = delete;
    NestedRun &operator=(const NestedRun &) = delete;

    bool failed() const { return m_run && m_run->frameFailed(); }   // 이 하위 판이 통째로 실패했나
    bool succeeded() const                                          // '완료' 로 끝났나
    {
        return m_run && m_run->m_frames.last().end == RunTally::End::Ok && !m_run->frameFailed();
    }
    // 이 하위 판이 실패해도 판 전체의 실패로 세지 않는다(서버의 채널 하나처럼 — 부르는 쪽이 따로 센다)
    void forgive() { if (m_run) m_run->m_frames.last().forgiven = true; }
    bool forgiven() const { return m_run && m_run->m_frames.last().forgiven; }

private:
    RunTally *m_run;
};
