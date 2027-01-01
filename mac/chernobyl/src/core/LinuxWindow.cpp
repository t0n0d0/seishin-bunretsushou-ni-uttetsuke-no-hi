#include "LinuxWindow.h"

#include <QAbstractButton>
#include <QApplication>
#include <QColor>
#include <QCursor>
#include <QDir>
#include <QEvent>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLayout>
#include <QMenu>
#include <QMouseEvent>
#include <QPainter>
#include <QPainterPath>
#include <QStandardPaths>
#include <QStyleHints>
#include <QTimer>
#include <QWebEnginePage>
#include <QWebEngineSettings>
#include <QWebEngineView>
#include <QWheelEvent>
#include <QWidget>
#include <QWindow>
#include <QtMath>

namespace {
constexpr int kEdge = 6;         // 크기를 바꾸는 자리 — 창 안쪽 6px
constexpr int kEdgeRight = 4;    // 오른쪽은 4px — 화면의 스크롤 막대가 바로 안쪽에 있다
constexpr int kCorner = 16;      // 모서리에서 이만큼은 두 방향으로 함께
constexpr int kTitleStrip = 52;  // 두 번 누르면 최대화되는 위쪽 띠(화면의 .sidebar-header · .toolbar 높이, CSS px)
}

LinuxWindow *LinuxWindow::instance()
{
    static LinuxWindow *w = new LinuxWindow(qApp);
    return w;
}

bool LinuxWindow::systemFrame()
{
    static const bool on = qEnvironmentVariable("HANISHIKI_SYSTEM_FRAME") == QLatin1String("1");
    return on;
}

LinuxWindow::LinuxWindow(QObject *parent) : QObject(parent)
{
    m_wayland = QGuiApplication::platformName().startsWith(QLatin1String("wayland"));
    qApp->installEventFilter(this);
    connect(QGuiApplication::styleHints(), &QStyleHints::colorSchemeChanged, this, [this](Qt::ColorScheme s) {
        qInfo().noquote() << "[테마] 데스크톱의 스타일이" << (s == Qt::ColorScheme::Dark ? "어둡게" : "밝게") << "바뀌었다";
        for (auto it = m_wins.cbegin(); it != m_wins.cend(); ++it) tellLater(it.key());
        // ★ 화면 엔진(Qt WebEngine 6.11, 리눅스)은 바뀐 스타일을 적어 두기만 하고 이미 떠 있는 화면에는 보내지 않는다 — 켜진 채로는 어두운
        //   스타일을 따라가지 못했다(우분투 시험). 설정을 하나라도 다시 적으면 그때 함께 나간다. 엔진이 적은 뒤라야 하므로 다음 박자에.
        QTimer::singleShot(0, this, []() {
            const auto all = QApplication::allWidgets();
            for (QWidget *w : all)
                if (auto *view = qobject_cast<QWebEngineView *>(w)) {
                    QWebEngineSettings *set = view->settings();
                    set->setAttribute(QWebEngineSettings::ScrollAnimatorEnabled, set->testAttribute(QWebEngineSettings::ScrollAnimatorEnabled));
                }
        });
    });
}

void LinuxWindow::adopt(QWidget *top, const QString &key, QWidget *edge, QWebEngineView *view, int strip)
{
    Win w;
    w.top = top;
    w.edge = edge;
    w.view = view;
    w.strip = strip;
    m_wins.insert(key, w);
    connect(top, &QObject::destroyed, this, [this, key](QObject *gone) {
        const auto it = m_wins.find(key);      // 같은 이름으로 새 창이 이미 열렸으면 그것은 두고
        if (it != m_wins.end() && (it->top.isNull() || static_cast<QObject *>(it->top.data()) == gone)) m_wins.erase(it);
    });
    // 배율이 바뀌면 화면의 단추 셋을 다시 맞춘다(단추는 배율과 상관없이 같은 크기여야 한다)
    if (view) connect(view->page(), &QWebEnginePage::zoomFactorChanged, this, [this, key]() { tellLater(key); });
    if (!systemFrame()) top->setWindowFlag(Qt::FramelessWindowHint, true);
    fitEdge(w);
}

void LinuxWindow::setRegions(const QString &key, const QString &json)
{
    const auto it = m_wins.find(key.isEmpty() ? QStringLiteral("main") : key);
    if (it == m_wins.end()) return;
    const QJsonObject o = QJsonDocument::fromJson(json.toUtf8()).object();
    auto read = [&o](const char *name) {
        QList<QRectF> out;
        const QJsonArray all = o.value(QLatin1String(name)).toArray();
        for (const auto &v : all) {
            const QJsonArray q = v.toArray();
            if (q.size() == 4) out << QRectF(q[0].toDouble(), q[1].toDouble(), q[2].toDouble(), q[3].toDouble());
        }
        return out;
    };
    it->zones = read("z");
    it->holes = read("h");
    if (!it->known)
        qInfo().noquote() << QStringLiteral("[창 끌기] 끌 자리 %1곳 · 단추 자리 %2곳 받음 (%3)").arg(it->zones.size()).arg(it->holes.size()).arg(it.key());
    it->known = true;
}

void LinuxWindow::setDark(bool dark)
{
    if (m_dark == dark) return;
    m_dark = dark;
    for (const Win &w : std::as_const(m_wins)) if (w.edge) w.edge->update();
}

// ── 화면이 부르는 것 ──────────────────────────────────────────────────────

// 받는 폴더를 화면에 적는 모양으로 — '~/다운로드'
static QString downloadsShown()
{
    const QString d = QStandardPaths::writableLocation(QStandardPaths::DownloadLocation), home = QDir::homePath();
    return d.startsWith(home + QLatin1Char('/')) ? QLatin1Char('~') + d.mid(home.size()) : d;
}

QVariantMap LinuxWindow::state(const QString &key) const
{
    const Win w = m_wins.value(key);
    return {
        {QStringLiteral("frame"), !systemFrame() && w.top},
        {QStringLiteral("active"), w.top && w.top->isActiveWindow()},
        {QStringLiteral("maximized"), w.top && w.top->isMaximized()},
        {QStringLiteral("fullscreen"), w.top && w.top->isFullScreen()},
        {QStringLiteral("zoom"), w.view ? w.view->zoomFactor() : 1.0},
        {QStringLiteral("downloads"), downloadsShown()},
        {QStringLiteral("dark"), QGuiApplication::styleHints()->colorScheme() == Qt::ColorScheme::Dark},
    };
}

void LinuxWindow::press(const QString &key, const QString &what)
{
    QWidget *top = m_wins.value(key).top;
    if (!top) return;
    // ★ 다음 박자에 — 지금은 그 창의 화면이 보낸 말을 처리하는 중이다. 여기서 닫으면 처리하던 화면이 사라진다
    QTimer::singleShot(0, top, [this, top, what]() {
        if (what == QLatin1String("close")) top->close();
        else if (what == QLatin1String("minimize")) minimize(top);
        else if (what == QLatin1String("zoom")) toggleMaximized(top);
    });
}

void LinuxWindow::menu(const QString &key, double x, double y)
{
    const Win w = m_wins.value(key);
    if (!w.top || !w.view || !onMenu) return;
    const double z = w.view->zoomFactor();
    const QPoint at = w.view->mapTo(w.top, QPoint(qRound(x * z), qRound(y * z)));
    QTimer::singleShot(0, w.top, [this, top = w.top, at]() { if (top && onMenu) onMenu(top, top->mapToGlobal(at)); });
}

void LinuxWindow::toggleMaximized(QWidget *top)
{
    if (!top) return;
    if (top->isFullScreen()) top->setWindowState(top->windowState() & ~Qt::WindowFullScreen);
    else if (top->isMaximized()) top->showNormal();
    else top->showMaximized();
}

void LinuxWindow::minimize(QWidget *top)
{
    // showMinimized() 는 최대화를 풀어 버린다 — 상태에 얹기만 한다
    if (!top) return;
    // 데스크톱은 최소화가 풀린 것을 앱에 알려 주지 않는다. 표시가 남아 있으면 다시 얹어도 '바뀐 것 없음' 이 되어 단추가 듣지 않는다 — 먼저 걷는다
    if (top->isMinimized()) top->setWindowState(top->windowState() & ~Qt::WindowMinimized);
    top->setWindowState(top->windowState() | Qt::WindowMinimized);
    for (Win &w : m_wins) if (w.top == top) w.down = true;
}

bool LinuxWindow::onScreen(const QWidget *top) const
{
    if (!top || !top->isVisible() || top->isMinimized() || !top->windowHandle() || !top->windowHandle()->isExposed()) return false;
    // ★ 최소화됐다고 알려 주는 것이 없다 — Qt 의 표시(isMinimized)는 보내자마자 지워지고, 데스크톱이 '보이지 않는다'(isExposed)고 말해 주는 것은
    //   3초 넘게 지나서다. 우리가 내린 창은 다시 앞에 설 때까지(eventFilter) 내려가 있는 것으로 본다
    for (const Win &w : m_wins) if (w.down && w.top.data() == top) return false;
    return true;
}

void LinuxWindow::bring(QWidget *top)
{
    if (!top) return;
    const bool lost = m_wayland && top->isVisible() && !onScreen(top);
    // 표시가 남아 있으면 먼저 걷는다 — 그대로 새로 올리면 Qt 가 최소화를 다시 청한다
    if (top->isMinimized()) top->setWindowState(top->windowState() & ~Qt::WindowMinimized);
    for (Win &w : m_wins) if (w.top == top) w.down = false;
    if (lost) {
        // ★ Wayland 에는 '최소화를 풀어 달라' 는 말이 없고, '앞으로'(activateWindow)는 표가 없거나 낡았으면 데스크톱이 알림만 띄우고 만다.
        //   창을 내렸다가 새로 올리면 앞에 선다 — 크기 · 최대화 · 화면은 그대로고, 자리만 데스크톱이 다시 정한다. 둘은 한 걸음에 한다:
        //   사이에 틈을 주면 '뒤에서 하던 일이 끝났으니 앱도 끝낸다'(quitIfIdleBehind)가 끼어들 수 있다
        qInfo() << "[창] 화면에 나와 있지 않아 새로 올린다";
        top->hide();
    }
    top->show();
    top->raise();
    top->activateWindow();
}

void LinuxWindow::dressMenu(QMenu *m) const
{
    if (!m) return;
    // 둥근 모서리는 투명한 바탕 위에서만 보인다 — 처음 뜨기 전에 한 번 정해야 듣는다
    if (!m->testAttribute(Qt::WA_TranslucentBackground)) {
        m->setWindowFlags(m->windowFlags() | Qt::FramelessWindowHint | Qt::NoDropShadowWindowHint);
        m->setAttribute(Qt::WA_TranslucentBackground);
    }
    const char *bg = m_dark ? "#2A2826" : "#FFFFFF", *line = m_dark ? "#4B4843" : "#DDD8CC", *text = m_dark ? "#ECE9E2" : "#2B2926",
               *dim = m_dark ? "#8E8A82" : "#A09A8E", *over = m_dark ? "#3B3835" : "#EFEBE2";
    m->setStyleSheet(QStringLiteral(
        "QMenu{background:%1;border:1px solid %2;border-radius:10px;padding:5px;color:%3;}"
        "QMenu::item{padding:6px 22px 6px 24px;border-radius:6px;background:transparent;}"
        "QMenu::item:selected{background:%5;}"
        "QMenu::item:disabled{color:%4;}"
        "QMenu::separator{height:1px;background:%2;margin:5px 10px;}")
        .arg(QLatin1String(bg), QLatin1String(line), QLatin1String(text), QLatin1String(dim), QLatin1String(over)));
}

// ── 창 단추 셋(터미널 창) ─────────────────────────────────────────────────

namespace {
class TitleButton : public QAbstractButton
{
public:
    TitleButton(LinuxTitleButtons *row, int kind) : QAbstractButton(row), m_row(row), m_kind(kind)
    {
        static const char *names[] = {"닫기", "최소화", "최대화"};
        setFixedSize(LinuxTitleButtons::kBox, LinuxTitleButtons::kBox);
        setFocusPolicy(Qt::NoFocus);
        setAccessibleName(QString::fromUtf8(names[kind]));
    }

protected:
    void paintEvent(QPaintEvent *) override
    {
        const bool dark = m_row->dark(), hover = m_row->underMouse();
        static const char *fill[2][3] = {{"#fe6254", "#fdc92d", "#28d33f"}, {"#e9524a", "#f1ae1b", "#59c837"}};
        static const char *deep[2][3] = {{"#cb4e43", "#caa124", "#20a932"}, {"#ba423b", "#c18b16", "#47a02c"}};
        const bool on = window()->isActiveWindow() || hover;
        const QColor edge(QLatin1String(on ? deep[dark][m_kind] : dark ? "#5d5d5d" : "#bababa"));
        const QColor in(QLatin1String(on ? (isDown() ? deep[dark][m_kind] : fill[dark][m_kind]) : dark ? "#5d5d5d" : "#cecece"));
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        p.setPen(Qt::NoPen);
        p.setBrush(edge);
        p.drawEllipse(QRectF(1, 1, 14, 14));
        p.setBrush(in);
        p.drawEllipse(QRectF(1.5, 1.5, 13, 13));
        if (!hover) return;
        const QColor ink(0, 0, 0, 128);
        if (m_kind == 0) {
            QPainterPath x;      // 두 줄을 한 번에 그린다 — 따로 그리면 겹친 가운데가 더 진하다
            x.moveTo(5.87, 5.87); x.lineTo(10.13, 10.13);
            x.moveTo(10.13, 5.87); x.lineTo(5.87, 10.13);
            p.setBrush(Qt::NoBrush);
            p.setPen(QPen(ink, 2, Qt::SolidLine, Qt::RoundCap));
            p.drawPath(x);
            return;
        }
        p.setBrush(ink);
        if (m_kind == 1) { p.drawRoundedRect(QRectF(4, 7, 8, 2), 1, 1); return; }
        QPainterPath a;
        if (window()->isMaximized()) {
            a.moveTo(8.025, 3.414); a.lineTo(8.025, 7); a.cubicTo(8.025, 7.416, 8.61, 8, 9.025, 8); a.lineTo(12.611, 8); a.closeSubpath();
            a.moveTo(3.389, 8); a.lineTo(7.975, 12.586); a.lineTo(7.975, 9); a.cubicTo(7.975, 8.584, 7.39, 8, 6.975, 8); a.closeSubpath();
        } else {
            a.moveTo(6.411, 4.98); a.lineTo(10.997, 9.566); a.lineTo(10.997, 5.98); a.cubicTo(10.997, 5.565, 10.412, 4.98, 9.997, 4.98); a.closeSubpath();
            a.moveTo(4.997, 6.394); a.lineTo(4.997, 9.98); a.cubicTo(4.997, 10.396, 5.582, 10.98, 5.997, 10.98); a.lineTo(9.583, 10.98); a.closeSubpath();
        }
        p.drawPath(a);
    }

private:
    LinuxTitleButtons *m_row;
    int m_kind;
};
}

LinuxTitleButtons::LinuxTitleButtons(QWidget *parent) : QWidget(parent)
{
    setAttribute(Qt::WA_Hover);      // 셋 가운데 하나에 올라오면 셋 다 기호를 보인다 — 드나들 때 다시 그린다
    setFixedSize(2 * kPitch + kBox, kBox);
    for (int i = 0; i < 3; ++i) {
        auto *b = new TitleButton(this, i);
        b->move(i * kPitch, 0);
        connect(b, &QAbstractButton::clicked, this, [this, i]() {
            QWidget *top = window();
            if (i == 0) QTimer::singleShot(0, top, &QWidget::close);
            else if (i == 1) LinuxWindow::instance()->minimize(top);
            else LinuxWindow::instance()->toggleMaximized(top);
        });
    }
}

void LinuxTitleButtons::setDark(bool dark)
{
    if (m_dark == dark) return;
    m_dark = dark;
    update();
}

void LinuxWindow::tellLater(const QString &key)
{
    if (m_tell.isEmpty()) {
        QTimer::singleShot(0, this, [this]() {
            const QSet<QString> keys = m_tell;
            m_tell.clear();
            for (const QString &k : keys) if (m_wins.contains(k)) emit changed(k, state(k));
        });
    }
    m_tell.insert(key);
}

// ── 마우스 ────────────────────────────────────────────────────────────────
//   창(QWindow)에 온 것을 위젯 · 웹 화면에 나눠 주기 전에 본다.
//   · 가장자리 — 커서를 바꾸고, 누르면 크기 바꾸기를 데스크톱에 맡긴다
//   · 끌 자리 — 눌러서 4px 움직이면 옮기기를 맡긴다. 누르자마자 맡기면 두 번 누르기(최대화)가 오지 않는다.
//     이 누름은 화면에 넘기지 않는다(맥과 같다 — 끌 자리는 원래 누를 것이 없는 바탕이다).
//   · 그 밖(본문의 빈 바탕)을 끄는 것은 화면이 정해 winStartMove 로 알려 온다(moveNow). 맥처럼 '지금 끌 수 있는 곳 위' 라는
//     신호를 미리 받아 누름을 가로채지 않는다 — 그 신호가 늦으면 단추를 누른 것이 사라지는데, Wayland 는 누른 뒤에 부탁해도 받아 준다.

bool LinuxWindow::eventFilter(QObject *obj, QEvent *ev)
{
    switch (ev->type()) {
    case QEvent::Quit:
        if (obj == qApp && onQuit) onQuit();
        return false;
    case QEvent::Wheel:
        if (obj->isWindowType()) tameTouchpad(static_cast<QWindow *>(obj), static_cast<QWheelEvent *>(ev));
        return false;
    case QEvent::MouseMove:
    case QEvent::MouseButtonPress:
    case QEvent::MouseButtonDblClick:
    case QEvent::MouseButtonRelease:
    case QEvent::Leave: {
        if (!obj->isWindowType()) return false;
        auto *win = static_cast<QWindow *>(obj);
        Win *w = winOf(win);
        if (w && ev->type() != QEvent::Leave) m_lastPos = static_cast<QMouseEvent *>(ev)->position();
        if (w && ev->type() == QEvent::MouseButtonPress) m_lastPress = win;
        if (!w || systemFrame()) { edgeCursor({}); return false; }
        return mouse(*w, win, ev);
    }
    case QEvent::Paint:
    case QEvent::Show:
    case QEvent::WindowStateChange:
    case QEvent::ActivationChange:
        if (!obj->isWidgetType()) return false;
        for (auto it = m_wins.begin(); it != m_wins.end(); ++it) {
            if (ev->type() == QEvent::Paint) {
                if (it->edge == obj) { paintEdge(it->edge); break; }
            } else if (it->top == obj) {
                if (ev->type() == QEvent::ActivationChange && it->top->isActiveWindow()) it->down = false;
                // 앞에 있는 창은 최소화된 창이 아니다 — 데스크톱이 알려 주지 않아 남아 있는 표시를 걷는다(minimize 의 설명)
                if (ev->type() == QEvent::ActivationChange && it->top->isActiveWindow() && it->top->isMinimized())
                    QTimer::singleShot(0, it->top, [top = it->top]() {
                        if (top && top->isActiveWindow()) top->setWindowState(top->windowState() & ~Qt::WindowMinimized);
                    });
                fitEdge(*it);
                tellLater(it.key());
                break;
            }
        }
        return false;
    default:
        return false;
    }
}

LinuxWindow::Win *LinuxWindow::winOf(const QWindow *w)
{
    for (Win &x : m_wins)
        if (x.top && x.top->windowHandle() == w) return &x;
    return nullptr;
}

bool LinuxWindow::mouse(Win &w, QWindow *win, QEvent *ev)
{
    if (ev->type() == QEvent::Leave) { edgeCursor({}); return false; }
    auto *me = static_cast<QMouseEvent *>(ev);
    const QPointF p = me->position();

    if (ev->type() == QEvent::MouseMove) {
        if (m_armed == win && (me->buttons() & Qt::LeftButton)) {
            const QPointF d = p - m_armedAt;
            if (d.x() * d.x() + d.y() * d.y() > 9) {      // 화면 쪽(index.html)의 문턱과 같다
                m_armed = nullptr;
                m_eatRelease = true;                      // 여기서부터 데스크톱이 가져간다. Qt 가 스스로 만들어 보내는 뗌은 화면에 넘기지 않는다(누름을 못 받았다)
                if (!w.top->isFullScreen()) win->startSystemMove();
            }
            return true;
        }
        m_armed = nullptr;
        edgeCursor(me->buttons() == Qt::NoButton ? edgesAt(w, p) : Qt::Edges());
        return false;
    }
    if (ev->type() == QEvent::MouseButtonRelease) {
        m_armed = nullptr;
        const bool eat = m_eatRelease;
        m_eatRelease = false;
        return eat;
    }
    // 여기부터 누름. 열린 메뉴가 있으면 이 누름은 메뉴를 닫는 것이다 — Qt 에 맡긴다
    m_armed = nullptr;
    m_eatRelease = false;
    if (QApplication::activePopupWidget()) return false;
    const Qt::Edges edges = edgesAt(w, p);
    const bool dbl = ev->type() == QEvent::MouseButtonDblClick;
    if (me->button() == Qt::LeftButton && edges) {
        edgeCursor({});                                   // 커서는 이제 데스크톱이 그린다
        m_eatRelease = true;
        if (!dbl) win->startSystemResize(edges);
        return true;
    }
    if (!inZone(w, p)) return false;
    if (me->button() == Qt::RightButton) {
        if (!dbl && onMenu)
            QTimer::singleShot(0, w.top, [this, top = w.top, at = p.toPoint()]() { if (top && onMenu) onMenu(top, top->mapToGlobal(at)); });
        m_eatRelease = true;
        return true;
    }
    if (me->button() != Qt::LeftButton) return false;
    m_eatRelease = true;
    // 두 번 누르기 — Qt 는 둘째 누름을 '누름' 과 '두 번 누름' 으로 잇달아 준다. 위쪽 띠에서만 최대화한다(사이드바 아래쪽 빈 곳은 끌기만)
    const double strip = w.view ? kTitleStrip * w.view->zoomFactor() : w.strip;
    if (dbl && p.y() < strip) { toggleMaximized(w.top); return true; }
    m_armed = win;
    m_armedAt = p;
    return true;
}

bool LinuxWindow::inZone(const Win &w, const QPointF &p) const
{
    if (!w.view) {      // 터미널 창 — 머리줄에서 단추만 빼고
        if (p.y() >= w.strip) return false;
        for (QWidget *c = w.top->childAt(p.toPoint()); c && c != w.top; c = c->parentWidget())
            if (qobject_cast<QAbstractButton *>(c)) return false;
        return true;
    }
    if (!w.known) return p.y() < 28;      // 화면이 아직 안 떴다 — 맨 위만이라도 끌 수 있게
    const double z = w.view->zoomFactor() > 0 ? w.view->zoomFactor() : 1.0;
    const QPointF css = QPointF(p - QPointF(w.view->mapTo(w.top.data(), QPoint(0, 0)))) / z;
    for (const QRectF &h : w.holes) if (h.contains(css)) return false;
    for (const QRectF &r : w.zones) if (r.contains(css)) return true;
    return false;
}

Qt::Edges LinuxWindow::edgesAt(const Win &w, const QPointF &p) const
{
    if (w.top->isMaximized() || w.top->isFullScreen()) return {};
    const int width = w.top->width(), height = w.top->height();
    const bool left = p.x() < kEdge, right = p.x() >= width - kEdgeRight;
    const bool top = p.y() < kEdge, bottom = p.y() >= height - kEdge;
    if (!left && !right && !top && !bottom) return {};
    Qt::Edges e;
    if (left || ((top || bottom) && p.x() < kCorner)) e |= Qt::LeftEdge;
    else if (right || ((top || bottom) && p.x() >= width - kCorner)) e |= Qt::RightEdge;
    if (top || ((left || right) && p.y() < kCorner)) e |= Qt::TopEdge;
    else if (bottom || ((left || right) && p.y() >= height - kCorner)) e |= Qt::BottomEdge;
    return e;
}

void LinuxWindow::edgeCursor(Qt::Edges e)
{
    if (e == m_cursorEdges) return;
    // 웹 화면은 커서가 '바뀔 때' 만 알려 온다. 창의 커서를 직접 바꾸면 되돌릴 값을 알 수 없어, 위에 덧씌웠다 걷는다
    if (m_cursorEdges) QGuiApplication::restoreOverrideCursor();
    m_cursorEdges = e;
    if (!e) return;
    const bool sides = e & (Qt::LeftEdge | Qt::RightEdge), ends = e & (Qt::TopEdge | Qt::BottomEdge);
    Qt::CursorShape s = sides ? Qt::SizeHorCursor : Qt::SizeVerCursor;
    if (sides && ends)
        s = (e == Qt::Edges(Qt::LeftEdge | Qt::TopEdge) || e == Qt::Edges(Qt::RightEdge | Qt::BottomEdge)) ? Qt::SizeFDiagCursor : Qt::SizeBDiagCursor;
    QGuiApplication::setOverrideCursor(QCursor(s));
}

void LinuxWindow::moveNow()
{
    if (!m_lastPress || !(QGuiApplication::mouseButtons() & Qt::LeftButton)) return;   // 이미 뗐다 — 늦게 온 부탁은 버린다
    const Win *w = winOf(m_lastPress);
    if (!w || w->top->isFullScreen()) return;
    // ★ 이 누름은 화면이 이미 받았는데, 옮기기가 시작되면 뗌은 데스크톱이 가져가 화면에 오지 않는다. 화면은 계속 눌린 줄 알고
    //   그 뒤의 마우스 움직임을 글 고르기로 친다 — 여기서 뗌을 먼저 알려 준다.
    const QPointF global = m_lastPress->mapToGlobal(m_lastPos);
    QMouseEvent up(QEvent::MouseButtonRelease, m_lastPos, m_lastPos, global, Qt::LeftButton, Qt::NoButton, QGuiApplication::keyboardModifiers());
    const QPointer<QWindow> win = m_lastPress;
    QCoreApplication::sendEvent(win, &up);
    if (win) win->startSystemMove();
}

// ── 테두리 ────────────────────────────────────────────────────────────────

void LinuxWindow::fitEdge(const Win &w)
{
    if (!w.top || !w.edge || !w.edge->layout()) return;
    const int m = (systemFrame() || w.top->isMaximized() || w.top->isFullScreen()) ? 0 : 1;
    if (w.edge->layout()->contentsMargins() != QMargins(m, m, m, m)) w.edge->layout()->setContentsMargins(m, m, m, m);
}

void LinuxWindow::paintEdge(QWidget *edge)
{
    if (!edge->layout() || edge->layout()->contentsMargins().top() <= 0) return;
    // 화면 바탕(#F7F5F0 · #1F1E1D)보다 뚜렷이 진한(어두운 테마에서는 밝은) 선 — 같은 색 창이나 배경 위에서도 끝이 보이게
    const QColor c(m_dark ? QStringLiteral("#4B4843") : QStringLiteral("#CFC9BC"));
    const int w = edge->width(), h = edge->height();
    QPainter p(edge);
    p.fillRect(0, 0, w, 1, c);
    p.fillRect(0, h - 1, w, 1, c);
    p.fillRect(0, 1, 1, h - 2, c);
    p.fillRect(w - 1, 1, 1, h - 2, c);
}

// ── 터치패드 ──────────────────────────────────────────────────────────────
//   ★ 손가락과 화면이 1:1 로 움직이게 한다. 보통 마우스 휠은 건드리지 않는다.
//   셈: 데스크톱(libinput → wl_pointer.axis)이 준 값 1 을
//     · Qt 6.11(QtWayland 의 qwaylandinputdevice.cpp)은 각도 12 로 적고,
//     · QtWebEngine(web_event_factory.cpp)은 각도 ÷120 × 줄 수(wheelScrollLines, 보통 3) × 20px 로 바꾼다 → 12÷120×3×20 = 6px.
//     · GTK4 는 1 을 2.5px 로 친다(MAGIC_SCROLL_FACTOR). 크롬도 --enable-features=WaylandUnscaledTouchpadScrolling 이면 2.5px 다.
//     이 맥북의 libinput 도 그 2.5 를 전제로 값을 준다(손가락 1pt = 0.4). 그래서 6 ÷ 2.5 = 2.4 배 빨랐다.
//   → 각도에 2.5 ÷ (2 × 줄 수) = 1.25 ÷ 줄 수를 곱한다(줄 수 3 이면 0.4167). 줄 수로 나누므로 그 설정을 바꿔도 1:1 이다.
//   터미널 창(QPlainTextEdit · 줄마다 넘김)도 같은 각도를 쓰니 여기 한 곳에서 같이 맞는다.
//   손가락 · 이어지는 스크롤만 고른다: QtWayland 는 그것에만 MouseEventSynthesizedBySystem 을 단다(딸깍거리는 휠은 달지 않는다).

namespace {
// QWheelEvent 의 각도는 읽는 길만 있다. 사건을 새로 만들어 보내면 '사용자가 낸 사건' 표시가 사라져 Qt 가 위젯 사이에 넘기는
//   방식이 달라지므로, 온 사건을 그 자리에서 고친다(상속한 이름으로 보호된 칸을 가리킬 뿐 — 이 형으로 객체를 만들지 않는다).
struct WheelAngle : QWheelEvent {
    static QPoint QWheelEvent::*member() { return &WheelAngle::m_angleDelta; }
};
}

void LinuxWindow::tameTouchpad(const QWindow *win, QWheelEvent *ev)
{
    if (!m_wayland || ev->source() != Qt::MouseEventSynthesizedBySystem) return;
    // ★ 화면 위젯(QQuickWidget)은 같은 사건을 속으로 쓰는 창에 한 번 더 보낸다 — 데스크톱에 있는 진짜 창(handle)만 고친다
    if (!win->handle()) return;
    if (ev->phase() == Qt::ScrollBegin) m_wheelRest = QPointF();
    QPoint &angle = ev->*WheelAngle::member();
    const double lines = qMax(1, QGuiApplication::styleHints()->wheelScrollLines());
    const QPointF want = QPointF(angle) * (1.25 / lines) + m_wheelRest;
    angle = want.toPoint();
    m_wheelRest = want - QPointF(angle);      // 각도는 정수다 — 떼어 낸 소수를 다음 번에 더해 천천히 밀 때도 어긋나지 않게
}
