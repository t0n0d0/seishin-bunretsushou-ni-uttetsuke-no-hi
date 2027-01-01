#pragma once
#include <QHash>
#include <QList>
#include <QAbstractButton>
#include <QObject>
#include <QPointF>
#include <QPointer>
#include <QRectF>
#include <QSet>
#include <QString>
#include <QVariantMap>
#include <functional>

class QMenu;
class QWebEngineView;
class QWheelEvent;
class QWidget;
class QWindow;

// 우분투판의 창 — 제목 줄 없는 창을 맥판처럼 쓰게 한다: 옮기기 · 크기 바꾸기 · 단추 셋 · 1px 테두리 · 터치패드 배율.
//
//   맥에서는 창 서버가 하던 일이다. Wayland 에서는 앱이 자기 창의 자리를 알지도, 정하지도 못한다. 그래서 커서를 따라 창을 옮기는
//   맥의 길(performWindowDrag · 8ms 타이머)은 쓸 수 없고, '지금 이 누름부터 옮겨 달라 / 이 모서리를 늘려 달라' 고 데스크톱에
//   맡긴다(startSystemMove · startSystemResize). 끌 자리는 맥과 똑같이 화면(index.html)이 좌표로 알려 준 것을 쓴다.
//
//   단추 셋(닫기 · 최소화 · 최대화)은 화면이 그린다 — 맥의 신호등 자리에. 누른 것은 QWebChannel 의 "win" 으로 여기에 온다.
//
//   창 가장자리의 둥근 모서리와 그림자는 데스크톱(확장 프로그램)이 준다. 앱은 1px 테두리만 그린다 — 확장이 없어도 같은 색 배경 위에서
//   창의 끝이 보이게. 최대화 · 전체 화면이면 테두리도 크기 바꾸는 자리도 없다. (화면 반쪽에 붙인 상태는 Qt 가 앱에 알려 주지 않는다 —
//   그때는 테두리가 남는다.)
//
//   HANISHIKI_SYSTEM_FRAME=1 이면 보통 제목 줄로 띄운다 — 위의 일은 쉬고 터치패드 배율만 맡는다.
//   우분투 빌드에만 들어간다(CMakeLists.txt 의 LINUX_FILES).
class LinuxWindow : public QObject
{
    Q_OBJECT
public:
    static LinuxWindow *instance();
    static bool systemFrame();

    // 창 하나를 맡는다 — 처음 보이기 전에 부른다. key = 화면이 보내는 열쇠("main" · 기능 창의 탭 이름 · "term:<트랙>").
    //   edge = 테두리를 그릴 위젯(그 레이아웃의 여백이 테두리 자리다).
    //   view = 웹 화면. 없으면(터미널 창) 위쪽 strip px 가 끄는 자리다 — 그 안의 단추는 빼고.
    void adopt(QWidget *top, const QString &key, QWidget *edge, QWebEngineView *view, int strip = 0);
    void setRegions(const QString &key, const QString &json);   // 화면이 보낸 끌 자리(z) · 단추 자리(h) — CSS 픽셀
    void setDark(bool dark);                                    // 테두리 색 — 화면의 테마를 따른다
    void moveNow();                                             // 화면이 '빈 바탕을 끌기 시작했다' 고 알렸다(backend.winStartMove)
    void toggleMaximized(QWidget *top);
    void minimize(QWidget *top);
    void bring(QWidget *top);                                   // 창을 앞으로 — 최소화돼 있으면 새로 올린다
    bool onScreen(const QWidget *top) const;                    // 이 창이 지금 화면에 나와 있나

    void dressMenu(QMenu *m) const;                             // 메뉴를 화면의 색으로 · 모서리를 둥글게

    std::function<void()> onQuit;                               // 앱을 끝내라는 말이 왔다 — 창을 닫기 전에 부른다
    std::function<void(QWidget *top, const QPoint &at)> onMenu; // 앱 메뉴를 띄울 자리(전체 좌표) — MainWindow 가 채운다

    // ── 화면이 부르는 것(QWebChannel 이름 "win") ──
    //   state = { frame(우리가 그리는 창인가), active, maximized, fullscreen, zoom(화면 배율), dark(시스템 색), downloads(받는 폴더) }
    Q_INVOKABLE QVariantMap state(const QString &key) const;
    Q_INVOKABLE void press(const QString &key, const QString &what);   // "close" · "minimize" · "zoom"
    Q_INVOKABLE void menu(const QString &key, double x, double y);     // 앱 메뉴를 이 자리(CSS 픽셀)에

signals:
    void changed(const QString &key, const QVariantMap &state);

protected:
    bool eventFilter(QObject *obj, QEvent *ev) override;

private:
    explicit LinuxWindow(QObject *parent);
    struct Win {
        QPointer<QWidget> top, edge;
        QPointer<QWebEngineView> view;
        int strip = 0;
        bool known = false;             // 화면이 끌 자리를 한 번이라도 알려 왔나
        bool down = false;              // 우리가 최소화했고, 그 뒤로 다시 앞에 선 적이 없다(onScreen)
        QList<QRectF> zones, holes;
    };
    Win *winOf(const QWindow *w);
    bool mouse(Win &w, QWindow *win, QEvent *ev);
    bool inZone(const Win &w, const QPointF &p) const;
    Qt::Edges edgesAt(const Win &w, const QPointF &p) const;
    void edgeCursor(Qt::Edges e);
    void fitEdge(const Win &w);
    void paintEdge(QWidget *edge);
    void tellLater(const QString &key);
    void tameTouchpad(const QWindow *win, QWheelEvent *ev);

    QHash<QString, Win> m_wins;
    QSet<QString> m_tell;               // 상태를 알릴 창들 — 한 박자에 모아 한 번만
    QPointer<QWindow> m_lastPress;      // 마지막으로 누른 창(moveNow)
    QPointF m_lastPos;                  // 그 창 안에서 마지막으로 본 마우스 자리
    QPointer<QWindow> m_armed;          // 끌 자리를 누르고 있다 — 조금 움직이면 옮기기를 시작한다
    QPointF m_armedAt;
    bool m_eatRelease = false;          // 누름을 화면에 넘기지 않았으니 뗌도 넘기지 않는다
    Qt::Edges m_cursorEdges;            // 지금 보이는 크기 바꾸기 커서
    QPointF m_wheelRest;                // 터치패드 배율에서 남은 소수
    bool m_dark = false;
    bool m_wayland = false;
};

// 창 단추 셋(닫기 · 최소화 · 최대화) — 웹 화면이 없는 창(터미널 창)용. 웹 화면이 있는 창은 index.html 이 같은 모양으로 그린다.
//   모양은 이 컴퓨터의 테마(MacTahoe)에서 잰 것이다: 16px 칸에 14px 동그라미, 기호는 마우스가 셋 위에 올라왔을 때만.
class LinuxTitleButtons : public QWidget
{
    Q_OBJECT
public:
    static constexpr int kPitch = 25, kBox = 16;
    explicit LinuxTitleButtons(QWidget *parent);
    void setDark(bool dark);
    bool dark() const { return m_dark; }

private:
    bool m_dark = false;
};
