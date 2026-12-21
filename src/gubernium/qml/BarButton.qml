import QtQuick
import Ium

// Gubernium's bar piece: the Wi-Fi signal (a cable when the internet comes through one, crossed out when Wi-Fi is off), and a
// small Bluetooth sign while a device is connected. A click opens the panel.
// Line icons drawn as SVG, the same family as the other pieces' speaker, bell and arrow: an 18 px box, ink about 1.4 px thick.
Item {
    id: button
    objectName: "guberniumLinks"
    readonly property var s: links.state
    readonly property bool wifiOn: !!s.wifi.on
    readonly property bool joined: wifiOn && !!s.wifi.name
    readonly property bool cable: !joined && !!s.wired
    readonly property bool paired: s.linked > 0 && !!s.bt.on
    readonly property int bars: !joined ? 0 : s.bars < 0 ? 4 : Math.max(1, s.bars)
    readonly property color ink: hover.hovered ? theme.colors.accent : wifiOn || cable ? theme.colors.text : theme.colors.muted
    readonly property string inkText: String(Qt.rgba(ink.r, ink.g, ink.b, 1))
    // ink starts 6 px in from either edge, as in the pieces beside it; the Bluetooth sign 7 px after the Wi-Fi
    implicitWidth: paired ? 42 : 28
    height: bar.height
    Behavior on implicitWidth { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
    HoverHandler { id: hover }

    function svg(body) {
        return "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="' + inkText
            + '" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' + body + "</svg>")
    }
    // three arcs over a dot, around (12, 18.5); the arcs the signal does not reach stay faint
    function arc(r, lit) {
        const a = Math.PI / 4, x = r * Math.sin(a), y = 18.5 - r * Math.cos(a)
        return '<path d="M' + (12 - x).toFixed(2) + " " + y.toFixed(2) + " A" + r + " " + r + " 0 0 1 " + (12 + x).toFixed(2) + " " + y.toFixed(2)
            + '" stroke-opacity="' + (lit ? 1 : 0.3) + '"/>'
    }
    readonly property string wifiBody: '<circle cx="12" cy="18.5" r="1.2" fill="' + inkText + '" stroke="none" fill-opacity="' + (bars >= 1 ? 1 : 0.3) + '"/>'
        + arc(4.5, bars >= 2) + arc(9, bars >= 3) + arc(13.5, bars >= 4) + (wifiOn ? "" : '<path d="M4.5 4.5 L19.5 19.5"/>')
    readonly property string cableBody: '<path d="M7 4.5 H17 V12.5 H14.5 V15.5 H9.5 V12.5 H7 Z M10 7.5 V9.5 M12 7.5 V9.5 M14 7.5 V9.5 M12 15.5 V20"/>'

    Image {
        id: sign
        objectName: "signal"
        property string body: button.cable ? button.cableBody : button.wifiBody
        x: 5; anchors.verticalCenter: parent.verticalCenter
        width: 18; height: 18
        sourceSize: Qt.size(Math.ceil(18 * Screen.devicePixelRatio), Math.ceil(18 * Screen.devicePixelRatio))
        source: button.svg(body)
        scale: mouse.pressed ? 0.88 : 1
        Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
    }
    Image {
        objectName: "paired"
        x: 23; anchors.verticalCenter: parent.verticalCenter
        width: 18; height: 18
        sourceSize: Qt.size(Math.ceil(18 * Screen.devicePixelRatio), Math.ceil(18 * Screen.devicePixelRatio))
        visible: opacity > 0; opacity: button.paired ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
        source: button.svg('<path d="M8 8.5 L16 15.5 L12 19 V5 L16 8.5 L8 15.5"/>')  // as tall as the speaker beside it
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
