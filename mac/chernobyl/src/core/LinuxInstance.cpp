#include "LinuxInstance.h"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusReply>
#include <QDebug>

namespace {
const char kName[] = "com.hanishiki.app";
const char kPath[] = "/com/hanishiki/app";
const char kIface[] = "org.freedesktop.Application";
}

LinuxInstance::LinuxInstance(QObject *parent) : QObject(parent) {}

bool LinuxInstance::publish()
{
    QDBusConnection bus = QDBusConnection::sessionBus();
    const bool ok = bus.registerObject(QLatin1String(kPath), this, QDBusConnection::ExportScriptableSlots)
                 && bus.registerService(QLatin1String(kName));
    if (!ok) qWarning() << "[한 번만 켜기] D-Bus 이름을 내놓지 못했다 — 두 번째로 켜도 이 창이 앞으로 오지 않는다";
    return ok;
}

bool LinuxInstance::raiseOther(const QString &action)
{
    // 표는 데스크톱(독 · 앱 목록)이 앱을 띄우며 환경 변수로 준다
    const QString token = qEnvironmentVariable("XDG_ACTIVATION_TOKEN", qEnvironmentVariable("DESKTOP_STARTUP_ID"));
    QVariantMap data;
    if (!token.isEmpty()) {
        data.insert(QStringLiteral("activation-token"), token);
        data.insert(QStringLiteral("desktop-startup-id"), token);
    }
    QDBusMessage m = QDBusMessage::createMethodCall(QLatin1String(kName), QLatin1String(kPath), QLatin1String(kIface),
                                                    action.isEmpty() ? QStringLiteral("Activate") : QStringLiteral("ActivateAction"));
    if (action.isEmpty()) m << data;
    else m << action << QVariantList() << data;
    m.setAutoStartService(false);
    const QDBusReply<void> r = QDBusConnection::sessionBus().call(m, QDBus::Block, 5000);
    if (!r.isValid()) qWarning().noquote() << "[한 번만 켜기] 켜진 앱에 닿지 못했다:" << r.error().message();
    return r.isValid();
}

// Qt 의 Wayland 창은 앞으로 나올 때(requestActivate) 이 변수의 표를 쓰고 지운다
static bool keepToken(const QVariantMap &data)
{
    QString token = data.value(QStringLiteral("activation-token")).toString();
    if (token.isEmpty()) token = data.value(QStringLiteral("desktop-startup-id")).toString();
    if (!token.isEmpty()) qputenv("XDG_ACTIVATION_TOKEN", token.toUtf8());
    return !token.isEmpty();
}

void LinuxInstance::Activate(const QVariantMap &data)
{
    const bool has = keepToken(data);
    qInfo().noquote() << "[한 번만 켜기] 다시 켰다 — 본 창을 앞으로 낸다" << (has ? "(데스크톱이 준 표로)" : "(표 없음 — 데스크톱이 알림으로만 알릴 수 있다)");
    emit raiseAsked();
}

void LinuxInstance::Open(const QStringList &, const QVariantMap &data) { Activate(data); }
void LinuxInstance::ActivateAction(const QString &name, const QVariantList &, const QVariantMap &data)
{
    // ★ 답(D-Bus 의 회신)이 나간 뒤에 한다 — 끝내기는 물음을 띄울 수 있고, 그동안 부른 쪽이 답을 기다리다 '닿지 못했다' 고 여긴다
    if (name == QLatin1String("quit")) {
        keepToken(data);      // 물음 창이 앞에 선다
        QMetaObject::invokeMethod(this, &LinuxInstance::quitAsked, Qt::QueuedConnection);
    }
    else if (name == QLatin1String("stop")) QMetaObject::invokeMethod(this, &LinuxInstance::stopAsked, Qt::QueuedConnection);
    else Activate(data);
}
