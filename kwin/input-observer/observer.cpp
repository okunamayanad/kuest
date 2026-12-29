// SPDX-License-Identifier: GPL-2.0-or-later
#include <kwin/effect/effecthandler.h>
#include <kwin/core/output.h>
#include <kwin/core/graphicsbufferview.h>
#include <kwin/cursor.h>
#include <kwin/wayland_server.h>
#include <kwin/wayland/seat.h>
#include <kwin/wayland/datadevice.h>
#include <kwin/wayland/surface.h>
#include <QBuffer>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPointer>
#include <QTimer>

namespace KWin {
class KuestInputObserver final : public Effect {
public:
    KuestInputObserver() {
        m_timer.setSingleShot(true);
        m_timer.setInterval(16);
        connect(&m_timer, &QTimer::timeout, this, &KuestInputObserver::publishCursor);
        auto schedule = [this] { if (!m_timer.isActive()) m_timer.start(); };
        connect(effects, &EffectsHandler::cursorShapeChanged, this, schedule);
        if (Cursors::self())
            connect(Cursors::self(), &Cursors::positionChanged, this,
                    [schedule](Cursor *, const QPointF &) { schedule(); });
        if (auto *seat = waylandServer() ? waylandServer()->seat() : nullptr) {
            connect(seat, &SeatInterface::dragStarted, this, &KuestInputObserver::startDrag);
            connect(seat, &SeatInterface::dragEnded, this, &KuestInputObserver::endDrag);
        }
        schedule();
    }
    ~KuestInputObserver() override { endDrag(); }
    bool isActive() const override { return false; }
private:
    QTimer m_timer;
    QString m_lastOutput;
    QByteArray m_lastCursor;
    QPointF m_lastHotspot;
    bool m_drag = false;
    QMetaObject::Connection m_dragIconConnection;
    QString outputAt(QPointF pos) const {
        auto *output = effects->screenAt(pos.toPoint());
        if (!output || !output->name().startsWith(QStringLiteral("Virtual-kuest-"))) return {};
        return output->name();
    }
    QByteArray png(const QImage &image, int limit) const {
        if (image.isNull() || image.width() > limit || image.height() > limit) return {};
        QByteArray bytes;
        QBuffer buffer(&bytes);
        buffer.open(QIODevice::WriteOnly);
        if (!image.save(&buffer, "PNG") || bytes.size() > 1024 * 1024) return {};
        return bytes;
    }
    void send(QJsonObject object) {
        QDBusMessage msg = QDBusMessage::createMethodCall(
            QStringLiteral("org.kuest.Desktop"), QStringLiteral("/org/kuest/Desktop"),
            QStringLiteral("org.kuest.Desktop"), QStringLiteral("InputState"));
        msg.setAutoStartService(false);
        msg << QString::fromUtf8(QJsonDocument(object).toJson(QJsonDocument::Compact));
        QDBusConnection::sessionBus().asyncCall(msg, 250);
    }
    void publishCursor() {
        const auto output = outputAt(effects->cursorPos());
        if (output.isEmpty()) { m_lastOutput.clear(); return; }
        auto image = effects->cursorImage();
        const auto hotspot = image.hotSpot();
        const auto bytes = png(image.image(), 512);
        if (output == m_lastOutput && bytes == m_lastCursor && hotspot == m_lastHotspot) return;
        m_lastOutput=output; m_lastCursor=bytes; m_lastHotspot=hotspot;
        send({{"kind","cursor"},{"output",output},{"png",QString::fromLatin1(bytes.toBase64())},
              {"hotX",hotspot.x()},{"hotY",hotspot.y()}});
    }
    void startDrag() {
        auto *seat = waylandServer()->seat();
        if (!seat->isDragPointer() && !seat->isDragTouch()) return;
        const auto output = outputAt(seat->isDragPointer() ? effects->cursorPos() : seat->dragPosition());
        if (output.isEmpty()) return;
        m_drag = true;
        publishDrag("drag_start", output);
        if (auto *icon = seat->dragIcon()) {
            m_dragIconConnection=connect(icon,&DragAndDropIcon::changed,this,[this,output]{
                publishDrag("drag_icon",output);
            });
            // Some clients commit the icon surface after requesting a drag.
            QTimer::singleShot(30,this,[this,output]{if(m_drag)publishDrag("drag_icon",output);});
        }
    }
    void publishDrag(const QString &kind, const QString &output) {
        if (!m_drag) return;
        auto *seat = waylandServer()->seat();
        auto *icon = seat->dragIcon();
        QByteArray bytes;
        QPointF offset;
        if (icon) {
            offset = icon->position();
            if (auto *buffer = icon->surface()->buffer()) {
                GraphicsBufferView view(buffer);
                if (!view.isNull()) bytes = png(*view.image(), 1024);
            }
        }
        send({{"kind",kind},{"output",output},{"png",QString::fromLatin1(bytes.toBase64())},
              {"offsetX",offset.x()},{"offsetY",offset.y()},{"touch",seat->isDragTouch()}});
    }
    void endDrag() {
        if (!m_drag) return;
        m_drag=false;
        disconnect(m_dragIconConnection);
        send({{"kind","drag_end"}});
    }
};
}
KWIN_EFFECT_FACTORY_ENABLED(KWin::KuestInputObserver, "metadata.json", return false;)
#include "observer.moc"
