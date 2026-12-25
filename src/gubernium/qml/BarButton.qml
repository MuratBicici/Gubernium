import QtQuick
import Ium

// Gubernium's bar piece: the gear of the family's settings buttons. A click opens the panel, where Wi-Fi and Bluetooth are.
Item {
    id: button
    objectName: "guberniumLinks"
    implicitWidth: 28  // ink 6 px in from either edge, as in the pieces beside it
    height: bar.height
    HoverHandler { id: hover; onHoveredChanged: sign.turn(hovered) }
    Icon {
        id: sign
        objectName: "gear"
        // 18, or one screen pixel off it: an odd picture has no place in the middle of an even piece (Pill.qml does the same)
        readonly property int dots18: Math.round(18 * Screen.devicePixelRatio)
        readonly property bool uneven: (dots18 + Math.round(button.height * Screen.devicePixelRatio)) % 2 !== 0
        anchors { centerIn: parent; alignWhenCentered: false }
        name: "settings"; color: hover.hovered ? theme.colors.accent : theme.colors.text
        size: uneven ? (18 * Screen.devicePixelRatio < dots18 ? dots18 - 1 : dots18 + 1) / Screen.devicePixelRatio : 18
        scale: mouse.pressed ? 0.88 : 1
        Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            const p = button.mapToGlobal(0, 0)
            module.open("show", p.x, p.y, button.width, button.height)
        }
    }
}
