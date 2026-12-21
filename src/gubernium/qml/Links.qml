import QtQuick

// The panel's Wi-Fi and Bluetooth page: the radio's switch, the networks or the paired devices, connecting.
Item {
    id: page
    property var c
    property string textFont
    property string iconFont
    property string which: "wifi"
    property bool open: false
    signal back()
    signal close()
    readonly property var t: i18n.t
    readonly property bool wifi: which === "wifi"
    readonly property var d: links.state
    readonly property var r: d[which]
    property string chosen: ""                // the network whose buttons or password box are open
    property bool asking: false
    onWhichChanged: chosen = ""
    onOpenChanged: if (!open) chosen = ""
    readonly property var bars: ["", "\uE872", "\uE873", "\uE874", "\uE701"]

    function faded(color, a) { const q = Qt.color(color); return Qt.rgba(q.r, q.g, q.b, a) }
    Connections {
        target: links
        function onConnected(ssid) { if (page.chosen === ssid) page.chosen = "" }
        function onAskPassword(ssid) { if (page.open && page.wifi) { page.asking = true; page.chosen = ssid } }
    }

    component Words: Text { color: page.c.text; font.family: page.textFont; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight; textFormat: Text.PlainText }
    component Glyph: Text { color: page.c.text; font.family: page.iconFont; font.pixelSize: 16; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
    component Button: Rectangle {
        id: button
        property string label
        property bool full: false
        property bool usable: true
        signal pressed()
        width: buttonWords.implicitWidth + 30; height: 36; radius: buttonMouse.containsMouse && usable ? 12 : 18; opacity: usable ? 1 : 0.4
        color: full ? (buttonMouse.containsMouse && usable ? page.c.accent2 : page.c.accent) : buttonMouse.containsMouse ? page.c.border : page.faded(page.c.text, 0.10)
        scale: buttonMouse.pressed ? 0.95 : 1
        Behavior on radius { NumberAnimation { duration: 200 } }
        Behavior on color { ColorAnimation { duration: 150 } }
        Behavior on opacity { NumberAnimation { duration: 150 } }
        Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
        Words { id: buttonWords; anchors.centerIn: parent; text: button.label; font.pixelSize: 13; color: button.full ? page.c.base : page.c.text }
        MouseArea { id: buttonMouse; objectName: "button " + button.label; anchors.fill: parent; enabled: button.usable; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: button.pressed() }
    }
    component Turning: Glyph {
        id: turning
        property bool spin: false
        text: "\uE72C"
        RotationAnimation on rotation { running: page.open && turning.spin && turning.visible; from: 0; to: 360; duration: 1000; loops: Animation.Infinite }
        onSpinChanged: if (!spin) rotation = 0
    }

    // ---------- the head ----------
    Item {
        id: head
        width: parent.width; height: 48
        Rectangle {
            id: backButton
            objectName: "linksBack"
            width: 42; height: 42; radius: backMouse.containsMouse ? 14 : 21; anchors.verticalCenter: parent.verticalCenter; color: backMouse.containsMouse ? page.c.hover : page.c.surface
            Behavior on radius { NumberAnimation { duration: 200 } }
            Behavior on color { ColorAnimation { duration: 150 } }
            Glyph { anchors.centerIn: parent; text: "\uE72B"; font.pixelSize: 15 }
            MouseArea { id: backMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.back() }
        }
        Words { id: title; anchors { left: backButton.right; leftMargin: 14; verticalCenter: parent.verticalCenter } text: page.wifi ? page.t.wifi : page.t.bluetooth; font.pixelSize: 23; font.weight: Font.Bold }
        Rectangle {   // look again
            anchors { left: title.right; leftMargin: 8; verticalCenter: parent.verticalCenter }
            visible: page.wifi && page.r.on; width: 34; height: 34; radius: 17; color: scanMouse.containsMouse ? page.c.hover : page.faded(page.c.hover, 0)
            Turning { anchors.centerIn: parent; spin: page.d.scanning; font.pixelSize: 14; color: page.c.muted }
            MouseArea { id: scanMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: links.scan() }
        }
        Rectangle {   // on / off
            objectName: "radioSwitch"
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            width: 58; height: 32; radius: 16; opacity: page.r.has ? 1 : 0.4
            color: page.r.on ? page.c.accent : page.c.border
            Behavior on color { ColorAnimation { duration: 200 } }
            Rectangle {
                readonly property real size: page.r.on ? 24 : 18
                width: size; height: size; radius: size / 2; anchors.verticalCenter: parent.verticalCenter
                x: page.r.on ? parent.width - size - 4 : 7; color: page.r.on ? page.c.base : page.c.muted
                Behavior on x { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
                Behavior on width { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
                Behavior on height { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
            }
            MouseArea { anchors.fill: parent; enabled: page.r.has; cursorShape: Qt.PointingHandCursor; onClicked: links.turn(page.which, !page.r.on) }
        }
    }

    // ---------- when there is nothing to list ----------
    Column {
        id: nothing
        readonly property string message: page.d.message ? page.d.message : !page.r.has ? (page.wifi ? page.t.no_wifi : page.t.no_bluetooth)
            : page.r.busy ? (page.r.on ? page.t.turning_on : page.t.turning_off) : !page.r.on ? (page.wifi ? page.t.wifi_off : page.t.bluetooth_off)
            : page.wifi && page.d.location ? page.t.location_asked
            : (page.wifi ? networkList : deviceList).count ? "" : page.wifi ? (page.d.networksRead && !page.d.scanning ? page.t.no_networks : page.t.looking)
            : (page.d.devicesRead ? page.t.no_devices : page.t.reading_devices)
        anchors.centerIn: parent; width: 280; spacing: 14
        opacity: message ? 1 : 0; visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 220 } }
        Glyph { width: parent.width; text: page.wifi ? "\uE701" : "\uE702"; font.pixelSize: 54; color: page.faded(page.c.accent, page.r.on ? 0.7 : 0.35) }
        Words { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; text: nothing.message; color: page.c.muted }
        Button { anchors.horizontalCenter: parent.horizontalCenter; visible: page.wifi && page.d.location && page.r.on; label: page.t.open_location; full: true; onPressed: { links.settings("location"); page.close() } }
    }

    component List: ListView {
        id: list
        property bool mine: false
        anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 14; bottom: foot.top; bottomMargin: 10 }
        clip: true; spacing: 8; boundsBehavior: Flickable.StopAtBounds
        opacity: page.r.on && !page.r.busy ? 1 : 0; visible: mine && opacity > 0
        Behavior on opacity { enabled: list.mine; NumberAnimation { duration: 180 } }
        add: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 220 } }
        displaced: Transition { NumberAnimation { property: "y"; duration: 280; easing.type: Easing.OutCubic } NumberAnimation { property: "opacity"; to: 1; duration: 160 } }
        move: Transition { NumberAnimation { property: "y"; duration: 280; easing.type: Easing.OutCubic } }
    }

    List { id: networkList; objectName: "networks"; mine: page.wifi; model: links.networks; delegate: networkRow }
    List { id: deviceList; objectName: "devices"; mine: !page.wifi; model: links.devices; delegate: deviceRow }

    component Line: Rectangle {
        id: line
        property string glyph
        property int strength: -1             // a network: its bars drawn over a faint whole sign
        property string name
        property string under
        property string side
        property var badges: []               // [glyph, on] pairs
        property bool connected: false
        property bool busy: false
        property bool failed: false
        property real extra: 0                // the part that opens below
        property real faint: 1
        readonly property bool over: lineMouse.containsMouse
        signal pressed()
        signal more()
        width: ListView.view ? ListView.view.width : 0; height: 58 + extra
        Behavior on height { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        clip: true; radius: connected ? 22 : lineMouse.containsMouse ? 20 : 16
        color: connected ? page.faded(page.c.accent, lineMouse.containsMouse ? 0.28 : 0.20) : lineMouse.containsMouse ? page.c.hover : page.c.surface
        border { width: connected ? 1.5 : 0; color: page.c.accent }
        Behavior on radius { NumberAnimation { duration: 200 } }
        Behavior on color { ColorAnimation { duration: 150 } }
        MouseArea {
            id: lineMouse
            objectName: "line " + line.name
            width: parent.width; height: 58; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; acceptedButtons: Qt.LeftButton | Qt.RightButton
            onClicked: e => { if (e.button === Qt.RightButton) line.more(); else line.pressed() }
            onPressAndHold: line.more()
        }
        Item {
            x: 14; width: 26; height: 58; visible: !line.busy; opacity: line.faint
            Glyph { anchors.fill: parent; visible: line.strength >= 0; text: "\uE701"; font.pixelSize: 18; color: page.faded(line.connected ? page.c.accent : page.c.text, 0.25) }
            Glyph { anchors.fill: parent; text: line.strength >= 0 ? page.bars[line.strength] : line.glyph; font.pixelSize: 18; color: line.connected ? page.c.accent : page.c.text }
        }
        Turning { x: 14; width: 26; height: 26; y: 16; visible: line.busy; spin: line.busy; color: page.c.accent }
        Column {
            x: 54; width: parent.width - x - sideWords.width - 26 - (line.badges.length ? badgeRow.width + 8 : 0); y: (58 - height) / 2
            Words { width: parent.width; text: line.name }
            Words { width: parent.width; text: line.under; visible: text !== ""; font.pixelSize: 12; font.weight: Font.Normal; color: line.failed ? page.c.accent2 : page.c.muted }
        }
        Row {
            id: badgeRow
            anchors { right: sideWords.left; rightMargin: line.side ? 10 : 0 } y: 15; spacing: 5
            Repeater {
                model: line.badges
                Rectangle {
                    required property var modelData
                    width: 28; height: 28; radius: 14; color: modelData[1] ? page.c.accent : page.faded(page.c.text, 0.08)
                    Glyph { anchors.centerIn: parent; text: modelData[0]; font.pixelSize: 13; color: modelData[1] ? page.c.base : page.c.muted; opacity: modelData[1] ? 1 : 0.6 }
                }
            }
        }
        Text {
            id: sideWords
            anchors { right: parent.right; rightMargin: 16 } height: 58; verticalAlignment: Text.AlignVCenter
            text: line.side; color: page.c.muted
            font { pixelSize: 13; family: line.side.charCodeAt(0) < 128 ? page.textFont : page.iconFont; weight: Font.DemiBold }
        }
    }

    Component {
        id: networkRow
        Line {
            id: network
            required property var model
            readonly property bool open: page.chosen === model.key
            readonly property bool asks: open && page.asking
            strength: model.strength
            name: model.key; connected: model.connected; busy: model.busy; failed: model.failed
            under: model.note ? model.note : model.connected ? page.t.connected : model.saved ? page.t.saved : model.enterprise ? page.t.asks_user : model.locked ? "" : page.t.open_network
            side: model.locked ? "\uE72E" : ""
            extra: open ? 52 : 0
            function unfold(ask) { page.asking = ask; page.chosen = model.key; if (ask) { password.text = ""; password.forceActiveFocus() } }
            onPressed: {
                if (model.busy) return
                if (open) page.chosen = ""
                else if (model.connected) unfold(false)
                else if (model.saved || !model.locked) links.connect(model.key, "")
                else if (model.enterprise) { links.settings("wifi"); page.close() }
                else unfold(true)
            }
            onMore: if (!model.busy && (model.connected || model.saved)) { if (open) page.chosen = ""; else unfold(false) }
            onAsksChanged: if (asks) password.forceActiveFocus(); else password.text = ""
            Row {
                x: 14; y: 58; spacing: 8; visible: !page.asking && network.height > 60; enabled: network.open
                Button { label: network.model.connected ? page.t.cut : page.t.connect; full: true; onPressed: { page.chosen = ""; if (network.model.connected) links.disconnect(network.model.key); else links.connect(network.model.key, "") } }
                Button { label: page.t.forget; visible: network.model.saved; onPressed: { page.chosen = ""; links.forget(network.model.key) } }
            }
            Item {
                x: 14; y: 58; width: parent.width - 28; height: 36; visible: page.asking && network.height > 60; enabled: network.asks
                Rectangle {
                    anchors { left: parent.left; right: send.left; rightMargin: 8 } height: 36; radius: 12; color: page.c.base; border { width: 1.5; color: password.activeFocus ? page.c.accent : page.c.border }
                    TextInput {
                        id: password
                        objectName: "password"
                        anchors { left: parent.left; leftMargin: 13; right: eye.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
                        clip: true; color: page.c.text; selectionColor: page.c.accent; selectedTextColor: page.c.base; selectByMouse: true; maximumLength: 64
                        echoMode: eye.open ? TextInput.Normal : TextInput.Password; inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                        font { family: page.textFont; pixelSize: 14 }
                        function give() { if (send.usable) links.connect(network.model.key, text) }
                        onAccepted: give()
                        Keys.onEscapePressed: page.chosen = ""
                        Words { visible: !password.text; text: page.t.password; font.weight: Font.Normal; color: page.c.muted }
                    }
                    Glyph {
                        id: eye
                        property bool open: false
                        anchors { right: parent.right } width: 36; height: 36; text: open ? "\uED1A" : "\uE7B3"; font.pixelSize: 14; color: page.c.muted
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: eye.open = !eye.open }
                    }
                }
                Button { id: send; anchors.right: parent.right; label: page.t.connect; full: true; usable: password.text.length >= network.model.least && !network.model.busy; onPressed: password.give() }
            }
        }
    }
    Component {
        id: deviceRow
        Line {
            required property var model
            readonly property bool sounds: model.connected && model.audio && !model.unknown
            badges: sounds ? [["\uE767", model.output], [model.mic ? "\uE720" : "\uF781", model.mic]] : []
            glyph: model.glyph; name: model.name; connected: model.connected; busy: model.busy; failed: model.failed
            under: model.note ? model.note : model.connected ? (!sounds ? page.t.connected : model.output && model.mic ? page.t.sound_and_mic : model.output ? page.t.sound_only : model.mic ? page.t.mic_only : page.t.no_sound)
                : over && model.audio ? page.t.click_to_connect : page.t.not_connected
            side: model.connected && model.battery >= 0 ? model.battery + "%" : ""
            faint: model.connected ? 1 : 0.7
            onPressed: links.device(model.key)
        }
    }

    Button { id: foot; anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter } label: page.wifi ? page.t.more_wifi : page.t.add_device; onPressed: { links.settings(page.which); page.close() } }
}
