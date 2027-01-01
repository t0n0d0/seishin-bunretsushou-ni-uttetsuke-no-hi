#pragma once
#include <QObject>
#include <QStringList>
#include <QVariantMap>

// 우분투판 — 앱은 하나만 뜬다. 두 번째로 켜면 이미 켜진 쪽의 창을 앞으로 내고 끝난다(맥에서 Dock 아이콘을 누르는 것과 같다).
//   켜진 쪽이 D-Bus 에 com.hanishiki.app 이라는 이름으로 org.freedesktop.Application 을 내놓고, 두 번째가 Activate 를 부른다.
//   Wayland 에서는 창이 스스로 앞으로 나오지 못한다 — 두 번째가 데스크톱에서 받은 표(activation token)를 건네야 올라온다.
//   우분투 빌드에만 들어간다(CMakeLists.txt 의 LINUX_FILES).
class LinuxInstance : public QObject
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.freedesktop.Application")
public:
    explicit LinuxInstance(QObject *parent = nullptr);

    bool publish();                 // 이름을 내놓는다(켜진 쪽)
    // 켜진 쪽에 부탁한다(두 번째) — 닿지 않으면 false. action: 비면 '앞으로', "quit" 끝내기, "stop" 수집 중지(독의 아이콘을 오른쪽 누른 메뉴)
    static bool raiseOther(const QString &action = QString());

public slots:
    Q_SCRIPTABLE void Activate(const QVariantMap &data);
    Q_SCRIPTABLE void Open(const QStringList &uris, const QVariantMap &data);     // 파일을 끌어다 켠 경우 — 창만 앞으로
    Q_SCRIPTABLE void ActivateAction(const QString &name, const QVariantList &args, const QVariantMap &data);

signals:
    void raiseAsked();
    void quitAsked();
    void stopAsked();
};
