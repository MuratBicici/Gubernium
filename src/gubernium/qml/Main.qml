import QtQuick
import QtQuick.Effects
import Ium

// Gubernium: the author's YASB side panel. The clock; tiles for do not disturb, the dark theme, Wi-Fi, Bluetooth, the
// taskbar and the touch keyboard; the sound, microphone and brightness sliders; the processor and memory; what plays; and
// the power buttons. Wi-Fi and Bluetooth have a page of their own (Links.qml), and so do the settings.
Item {
    id: root
    readonly property var t: i18n.t
    readonly property var c: theme.colors
    readonly property string iconFont: ["Segoe Fluent Icons", "Segoe MDL2 Assets"].find(f => Qt.fontFamilies().indexOf(f) >= 0) || "Segoe MDL2 Assets"
    readonly property string textFont: "Segoe UI Variable"
    readonly property real panelWidth: 404
    readonly property var d: board.state
    readonly property var m: music.state
    readonly property bool playing: !!(m && m.title)
    readonly property var b: links.state
    property bool fromBottom: false
    property bool fromLeft: false             // at the left edge of the screen (main.py, `place`): everything comes from there
    readonly property int side: fromLeft ? -1 : 1
    property string panel: ""                 // "" or "settings": the engine sets it for the settings command
    property string page: ""                  // "", "wifi", "bt" or "settings"
    property string lastPage: "wifi"          // the page keeps its content while it slides away
    property real slide: 0                    // how far the page has come in
    Behavior on slide { id: slideMove; NumberAnimation { duration: 340; easing.type: Easing.OutQuint } }
    property bool active: false
    property real shown: 0                    // 0 closed, 1 open
    property real arrival: 0                  // the sections come one after another

    onPanelChanged: if (panel === "settings") openPage("settings")
    function openPage(name) { lastPage = name; page = name; slide = 1; tip.owner = null; if (name !== "settings") links.page(name) }
    function back() { page = ""; slide = 0; panel = ""; links.page(""); root.forceActiveFocus() }
    function radioText(r) { return !r.has ? t.none : r.busy ? (r.on ? t.turning_on : t.turning_off) : r.name || (r.on ? t.on : t.off) }
    function faded(color, a) { const q = Qt.color(color); return Qt.rgba(q.r, q.g, q.b, a) }
    function clock(s) {
        s = Math.max(0, Math.floor(s))
        const h = Math.floor(s / 3600), two = n => String(n).padStart(2, "0")
        return (h ? h + ":" + two(Math.floor(s / 60) % 60) : Math.floor(s / 60)) + ":" + two(s % 60)
    }
    function percent(n) { return t.percent.replace("{value}", Math.round(n)) }
    // the i-th section comes a little after the panel, from the same side
    function late(i) { const k = Math.max(0, Math.min(1, (arrival - i * 0.05) / 0.62)); return Math.pow(1 - k, 4) }

    // --- called by the window ---
    function prepare() {
        closing.stop(); shown = 0; arrival = 0
        slideMove.enabled = false; slide = panel === "settings" ? 1 : 0; page = panel === "settings" ? "settings" : ""; lastPage = page || lastPage; slideMove.enabled = true
        song.localPosition = song.shownPosition = root.m.position || 0
        active = true; clockBox.refresh(); forceActiveFocus(); opening.restart()
    }
    function dismiss() { if (!active) return; active = false; opening.stop(); closing.restart() }
    function focusLost() { if (active && shown > 0.9) dismiss() }

    ParallelAnimation {
        id: opening
        NumberAnimation { target: root; property: "shown"; to: 1; duration: 460; easing.type: Easing.OutQuint }
        NumberAnimation { target: root; property: "arrival"; from: 0; to: 1; duration: 900 }
    }
    SequentialAnimation {
        id: closing
        NumberAnimation { target: root; property: "shown"; to: 0; duration: 260; easing.type: Easing.InCubic }
        ScriptAction { script: { root.panel = ""; gubernium.closed() } }
    }

    component Words: Text { color: root.c.text; font.family: root.textFont; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight; textFormat: Text.PlainText }
    component Glyph: Text { color: root.c.text; font.family: root.iconFont; font.pixelSize: 18; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }

    component Box: Rectangle {
        id: box
        property real order: 0
        property bool opens: false            // a click opens Vitalium
        width: parent ? parent.width : 0
        radius: 22
        color: boxMouse.containsMouse ? root.c.hover : root.faded(root.c.surface, 0.80)
        Behavior on color { enabled: box.opens; ColorAnimation { duration: 160 } }
        MouseArea {
            id: boxMouse
            anchors.fill: parent; enabled: box.opens; hoverEnabled: enabled; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: { root.dismiss(); gubernium.openVitalium() }
        }
        transform: Translate { x: root.late(box.order) * 130 * root.side }
        opacity: 1 - root.late(box.order)
    }

    // An on/off tile
    component Tile: Rectangle {
        id: tile
        property string glyph
        property string title
        property string status: chosen ? root.t.on : root.t.off
        property bool chosen: false
        property bool hasPage: false          // a right click and holding it open the page
        signal pressed()
        signal more()
        height: 66
        radius: tileMouse.pressed ? 14 : (chosen ? 24 : 18)
        color: chosen ? (tileMouse.containsMouse ? Qt.lighter(root.c.accent, 1.08) : root.c.accent) : (tileMouse.containsMouse ? root.c.hover : root.c.surface)
        scale: tileMouse.pressed ? 0.965 : 1
        Behavior on radius { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        Behavior on color { ColorAnimation { duration: 190 } }
        Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutBack } }
        Rectangle {
            id: disc
            x: 12; anchors.verticalCenter: parent.verticalCenter
            width: 42; height: 42; radius: 21
            color: tile.chosen ? root.faded(root.c.base, 0.20) : root.faded(root.c.accent, 0.16)
            Behavior on color { ColorAnimation { duration: 190 } }
            Glyph { anchors.centerIn: parent; text: tile.glyph; font.pixelSize: 17; color: tile.chosen ? root.c.base : root.c.accent; Behavior on color { ColorAnimation { duration: 190 } } }
        }
        Column {
            anchors { left: disc.right; leftMargin: 11; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
            Words { width: parent.width; text: tile.title; color: tile.chosen ? root.c.base : root.c.text }
            Words { width: parent.width; text: tile.status; visible: text !== ""; font.pixelSize: 12; color: tile.chosen ? root.faded(root.c.base, 0.75) : root.c.muted }
        }
        MouseArea {
            id: tileMouse
            objectName: "tileArea"
            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; pressAndHoldInterval: 420
            acceptedButtons: tile.hasPage ? Qt.LeftButton | Qt.RightButton : Qt.LeftButton
            onClicked: e => { if (e.button === Qt.RightButton) tile.more(); else tile.pressed() }
            onPressAndHold: e => { if (tile.hasPage && e.button === Qt.LeftButton) tile.more(); else e.accepted = false }
        }
    }

    component Caption: Item {
        id: caption
        required property var bar
        property color ink
        width: bar.width; height: bar.height
        Glyph { x: 16; width: 24; height: parent.height; text: caption.bar.glyph; font.pixelSize: 17; color: caption.ink }
        Words { x: 58; anchors.verticalCenter: parent.verticalCenter; text: caption.bar.name; color: caption.ink }
        Words {
            // once the fill reaches the number, the number moves inside the fill instead of being cut in two
            readonly property bool inside: caption.bar.known && caption.bar.end > caption.width - 66
            x: (inside ? caption.bar.end : caption.width) - 18 - width
            Behavior on x { NumberAnimation { duration: 130; easing.type: Easing.OutCubic } }
            anchors.verticalCenter: parent.verticalCenter
            text: !caption.bar.known ? root.t.missing : caption.bar.dim ? root.t.muted : root.percent(caption.bar.shown); color: caption.ink
        }
    }

    // A thick slider that fills. What is shown follows the target like a spring; the sound and the light move with it.
    component Fill: Rectangle {
        id: fill
        readonly property var bar: fill
        readonly property real end: inner.width
        property string glyph
        property string name
        property real value: -1               // what Windows says
        property bool dim: false              // muted
        property color tint: root.c.accent
        signal moved(int v)
        signal glyphPressed()
        readonly property bool known: value >= 0
        property real target: 0
        property real shown: 0
        property real speed: 0
        property bool ours: false             // the user started this change
        property int sent: -1
        readonly property bool held: grip.pressed || settle.running || (ours && spring.running)
        onValueChanged: if (!held && value >= 0) target = value
        function give(v) { target = Math.max(0, Math.min(100, Math.round(v))); ours = true; settle.restart() }
        function send(v) { if (v !== sent) { sent = v; moved(v) } settle.restart() }
        function fromX(x) { return (x - height / 2) / (width - height) * 100 }
        FrameAnimation {
            id: spring
            running: fill.known && (fill.shown !== fill.target || fill.speed !== 0)
            onTriggered: {
                // a critically damped spring: no overshoot, and no jerk when the target moves on the way
                const w = grip.dragging ? 42 : 15, dt = Math.min(frameTime, 0.05)
                const f = fill.shown - fill.target, b = fill.speed + w * f, e = Math.exp(-w * dt)
                let y = fill.target + (f + b * dt) * e, v = (fill.speed - w * b * dt) * e
                if (y < 0 || y > 100) { y = y < 0 ? 0 : 100; v = 0 }
                if (Math.abs(y - fill.target) < 0.05 && Math.abs(v) < 1) { y = fill.target; v = 0 }
                fill.shown = y; fill.speed = v
                if (fill.ours) { fill.send(Math.round(y)); if (v === 0 && !grip.pressed) { fill.ours = false; fill.sent = -1 } }
            }
        }
        // the panel closing half way still writes the last value
        Connections { target: root; function onActiveChanged() { if (!root.active && fill.ours) { fill.send(fill.target); fill.shown = fill.target; fill.speed = 0; fill.ours = false; fill.sent = -1 } } }
        // an old reading just after letting go does not make the slider jump back
        Timer { id: settle; interval: 700; onTriggered: if (!fill.held && fill.value >= 0) fill.target = fill.value }
        height: 50; radius: 18; color: root.c.surface; opacity: known ? 1 : 0.45
        Rectangle {   // at 0 a square stays under the icon; the end is round at every value
            id: inner
            height: parent.height; radius: parent.radius
            width: fill.height + (fill.width - fill.height) * (fill.known ? fill.shown : 0) / 100
            color: fill.dim || (fill.known && fill.shown < 0.5) ? root.c.border : fill.tint
            Behavior on color { ColorAnimation { duration: 200 } }
            Rectangle {   // the handle's line at its end
                anchors { right: parent.right; rightMargin: 9; verticalCenter: parent.verticalCenter }
                width: 4; height: grip.pressed ? 26 : 18; radius: 2
                color: root.faded(root.c.base, 0.45)
                opacity: inner.width > 150 && inner.width < fill.width - 66 ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 140 } }
                Behavior on height { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
            }
        }
        // the words are drawn twice: light on the empty part, dark on the fill
        // Light letters only outside the fill, dark ones only on it: one under the other would shine through at the edges and while fading
        Item { x: inner.width; width: fill.width - x; height: parent.height; clip: true; Caption { x: -parent.x; bar: fill; ink: root.c.text } }
        Item { width: inner.width; height: parent.height; clip: true; Caption { bar: fill; ink: fill.dim || fill.shown < 0.5 ? root.c.text : root.c.base } }
        MouseArea {
            id: grip
            objectName: "fillArea"
            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: fill.known
            preventStealing: true
            property real startX: 0
            property bool dragging: false
            property bool onGlyph: false
            onPressed: e => { startX = e.x; dragging = false; onGlyph = e.x < 46; if (!onGlyph) fill.give(fill.fromX(e.x)) }
            onPositionChanged: e => { if (pressed && (dragging || Math.abs(e.x - startX) > 4)) { dragging = true; fill.give(fill.fromX(e.x)) } }
            onReleased: { if (onGlyph && !dragging) fill.glyphPressed(); dragging = false }
            onCanceled: dragging = false
            onWheel: e => fill.give(fill.target + (e.angleDelta.y > 0 ? 1 : -1) * settings.values.wheel)
        }
    }

    component PlayButton: Rectangle {
        id: pb
        property string glyph
        property bool big: false
        property bool usable: true
        property bool square: false
        signal pressed()
        width: big ? 62 : 46; height: 46
        radius: pbMouse.containsMouse || square ? 14 : 23
        opacity: usable ? 1 : 0.35
        color: big ? (pbMouse.containsMouse ? root.c.accent2 : root.c.accent) : root.faded(pbMouse.containsMouse ? root.c.accent : root.c.text, pbMouse.containsMouse ? 0.9 : 0.14)
        scale: pbMouse.pressed ? 0.92 : 1
        Behavior on radius { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
        Behavior on color { ColorAnimation { duration: 170 } }
        Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutBack } }
        Glyph { anchors.centerIn: parent; text: pb.glyph; font.pixelSize: pb.big ? 18 : 15; color: pb.big || pbMouse.containsMouse ? root.c.base : root.c.text }
        MouseArea { id: pbMouse; anchors.fill: parent; enabled: pb.usable; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: pb.pressed() }
    }

    // Shutting down, restarting and sleep are held, so that a slip of the hand does not do them
    component PowerButton: Rectangle {
        id: pw
        property string glyph
        property string what
        property bool hold: false
        property string tipText
        property real filled: 0
        height: 46; radius: 16
        color: pwMouse.containsMouse ? root.c.hover : root.c.surface
        scale: pwMouse.pressed ? 0.95 : 1
        Behavior on color { ColorAnimation { duration: 170 } }
        Behavior on scale { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        Rectangle {   // grows as a circle behind the icon and settles into the button's shape
            anchors.centerIn: parent
            width: pw.width * pw.filled; height: pw.height * pw.filled
            radius: height / 2 * (1 - pw.filled) + pw.radius * pw.filled
            opacity: Math.min(1, pw.filled * 5)
            color: root.c.accent2
        }
        Glyph {
            anchors.centerIn: parent; text: pw.glyph; font.pixelSize: 16
            readonly property real k: Math.max(0, Math.min(1, (pw.filled - 0.2) / 0.3))
            color: Qt.tint(root.c.text, root.faded(root.c.base, k))
        }
        NumberAnimation { id: fillUp; target: pw; property: "filled"; to: 1; duration: 850; easing.type: Easing.InOutSine; onFinished: { board.later(pw.what); root.dismiss() } }
        NumberAnimation { id: empty; target: pw; property: "filled"; to: 0; duration: 380; easing.type: Easing.OutCubic }
        Connections { target: root; function onActiveChanged() { if (root.active) { fillUp.stop(); empty.stop(); pw.filled = 0 } } }
        function letGo() { if (pw.hold && fillUp.running) { fillUp.stop(); empty.restart() } }
        MouseArea {
            id: pwMouse
            objectName: "power " + pw.what
            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
            onContainsMouseChanged: if (containsMouse) tip.show(pw); else tip.hide(pw)
            onPressed: if (pw.hold) { empty.stop(); fillUp.restart() }
            onReleased: pw.letGo()
            onCanceled: pw.letGo()
            onClicked: if (!pw.hold) { board.later(pw.what); root.dismiss() }
        }
    }

    // A click on the empty part closes
    MouseArea { anchors.fill: parent; onClicked: root.dismiss() }

    Rectangle {
        id: card
        objectName: "card"
        x: (root.fromLeft ? 10 : root.width - 10 - width) + (1 - root.shown) * (width + 30) * root.side
        y: 8; width: root.panelWidth; height: root.height - 18
        radius: 26
        border { width: 1; color: root.c.border }
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.tint(root.c.base, root.faded(root.c.accent, theme.light ? 0.035 : 0.13)) }
            GradientStop { position: 0.4; color: root.c.base }
            GradientStop { position: 1; color: root.c.base }
        }
        MouseArea { anchors.fill: parent; onClicked: root.forceActiveFocus() }

        Item {
          anchors { fill: parent; margins: 1 }
          clip: true      // the sections do not show outside the card while they come
          Item {
            id: body
            x: 15 - root.slide * 90 * root.side; y: 15; width: parent.width - 30; height: parent.height - 30
            opacity: 1 - root.slide; visible: opacity > 0.01; enabled: root.page === ""

            // What stands above the power buttons. On a short screen there is no room for all of it: then it scrolls.
            Flickable {
                id: upper
                objectName: "upper"
                y: -8; width: parent.width; height: power.y - 14 - y      // 8 above: the tall digits begin there
                contentHeight: machine.y + machine.height + 8
                readonly property bool scrolls: contentHeight > height + 1
                interactive: scrolls; clip: scrolls; boundsBehavior: Flickable.StopAtBounds
                Connections { target: root; function onActiveChanged() { if (root.active) upper.contentY = 0 } }
                Item {
                  y: 8; width: upper.width; height: upper.contentHeight - 8

                  // --- the clock ---
                  Item {
                      id: clockBox
                      width: parent.width; height: 92
                      transform: Translate { x: root.late(0) * 130 * root.side }
                      opacity: 1 - root.late(0)
                      property date now: new Date()
                      function refresh() { now = new Date() }
                      Timer { interval: 1000; repeat: true; running: root.active; onTriggered: clockBox.refresh() }
                      Words { x: 4; y: -8; text: Qt.formatTime(clockBox.now, "HH:mm"); font.pixelSize: 62; font.weight: Font.Bold }
                      Words { x: 7; y: 66; text: clockBox.now.toLocaleDateString(Qt.locale(i18n.language === "tr" ? "tr_TR" : "en_GB"), "d MMMM yyyy, dddd"); color: root.c.muted }
                      Text {
                          anchors { right: parent.right; rightMargin: 6; top: parent.top; topMargin: 2 }
                          text: "日月火水木金土".charAt(clockBox.now.getDay())
                          color: root.c.accent
                          font { family: "Yu Gothic UI"; pixelSize: 58; weight: Font.Bold }
                      }
                  }

                  // --- the tiles ---
                  Grid {
                      id: tiles
                      anchors { top: clockBox.bottom; topMargin: 12 }
                      width: parent.width; columns: 2; spacing: 8
                      transform: Translate { x: root.late(1) * 130 * root.side }
                      opacity: 1 - root.late(1)
                      readonly property real each: (width - 8) / 2
                      Tile { objectName: "tile quiet"; width: tiles.each; glyph: "\uE7ED"; title: root.t.quiet; chosen: root.d.quiet; onPressed: board.flip("quiet") }
                      Tile { objectName: "tile dark"; width: tiles.each; glyph: "\uE708"; title: root.t.dark; chosen: root.d.dark; onPressed: board.flip("dark") }
                      Tile {
                          objectName: "tile wifi"; width: tiles.each; glyph: "\uE701"; title: root.t.wifi; hasPage: true; chosen: root.b.wifi.on
                          status: root.radioText(root.b.wifi); opacity: root.b.wifi.has ? 1 : 0.5
                          onPressed: links.turn("wifi", !chosen); onMore: root.openPage("wifi")
                      }
                      Tile {
                          objectName: "tile bt"; width: tiles.each; glyph: "\uE702"; title: root.t.bluetooth; hasPage: true; chosen: root.b.bt.on
                          status: root.radioText(root.b.bt); opacity: root.b.bt.has ? 1 : 0.5
                          onPressed: links.turn("bt", !chosen); onMore: root.openPage("bt")
                      }
                      Tile { objectName: "tile taskbar"; width: tiles.each; glyph: "\uE90E"; title: root.t.taskbar; status: chosen ? root.t.taskbar_open : root.t.taskbar_closed; chosen: root.d.taskbar; onPressed: board.flip("taskbar") }
                      Tile { objectName: "tile keyboard"; width: tiles.each; glyph: "\uE765"; title: root.t.keyboard; status: root.t.on_screen; onPressed: { board.later("keyboard"); root.dismiss() } }
                  }

                  // --- the sliders ---
                  Column {
                      id: sliders
                      anchors { top: tiles.bottom; topMargin: 14 }
                      width: parent.width; spacing: 8
                      transform: Translate { x: root.late(2.4) * 130 * root.side }
                      opacity: 1 - root.late(2.4)
                      Fill {
                          objectName: "fill volume"; width: parent.width; name: root.t.volume; value: root.d.volume; dim: root.d.volumeMuted
                          glyph: dim ? "\uE74F" : "\uE767"
                          onMoved: v => board.set("volume", v); onGlyphPressed: board.flip("volumeMuted")
                      }
                      Fill {
                          objectName: "fill mic"; width: parent.width; name: root.t.mic; value: root.d.mic; dim: root.d.micMuted
                          glyph: dim ? "\uF781" : "\uE720"; tint: Qt.tint(root.c.accent, root.faded(root.c.accent2, 0.5))
                          onMoved: v => board.set("mic", v); onGlyphPressed: board.flip("micMuted")
                      }
                      Fill { objectName: "fill brightness"; width: parent.width; glyph: "\uE706"; name: root.t.brightness; value: root.d.brightness; tint: root.c.accent2; onMoved: v => board.set("brightness", v) }
                  }

                  // --- the processor and memory ---
                  Row {
                      id: machine
                      visible: settings.values.graphs; height: visible ? implicitHeight : 0
                      anchors { top: sliders.bottom; topMargin: visible ? 14 : 0 }
                      width: parent.width; spacing: 8
                      Box {
                          objectName: "box cpu"
                          order: 4; opens: gubernium.vitaliumHere; width: (parent.width - 8) / 2; height: 104; clip: true
                          Words { x: 16; y: 12; text: root.t.cpu; font.pixelSize: 12; color: root.c.muted }
                          Words { x: 16; y: 28; text: root.percent(root.d.cpu); font.pixelSize: 25; font.weight: Font.Bold; color: root.c.accent }
                          Canvas {  // at the screen's own pixels: a Canvas is blurry at 150 % otherwise
                              id: graph
                              readonly property real ratio: Screen.devicePixelRatio
                              readonly property real w: parent.width - 16
                              x: 8; y: parent.height - 8 - 34
                              width: w * ratio; height: 34 * ratio
                              scale: 1 / ratio; transformOrigin: Item.TopLeft
                              property var points: root.d.history
                              onPointsChanged: requestPaint()
                              onWidthChanged: requestPaint()
                              Connections { target: theme; function onChanged() { graph.requestPaint() } }
                              onPaint: {
                                  const g = getContext("2d"), n = points.length, h = 34, step = w / (n - 1), ink = Qt.color(root.c.accent)
                                  g.reset(); g.scale(ratio, ratio); g.beginPath()
                                  for (let i = 0; i < n; i++) { const y = h - 2 - points[i] / 100 * (h - 4); if (i) g.lineTo(i * step, y); else g.moveTo(0, y) }
                                  g.strokeStyle = Qt.rgba(ink.r, ink.g, ink.b, 1); g.lineWidth = 2; g.lineJoin = "round"; g.stroke()
                                  g.lineTo(w, h); g.lineTo(0, h); g.closePath()
                                  g.fillStyle = Qt.rgba(ink.r, ink.g, ink.b, 0.18); g.fill()
                              }
                          }
                      }
                      Box {
                          objectName: "box memory"
                          order: 4.6; opens: gubernium.vitaliumHere; width: (parent.width - 8) / 2; height: 104
                          Words { x: 16; y: 12; text: root.t.memory; font.pixelSize: 12; color: root.c.muted }
                          Words { x: 16; y: 28; text: root.percent(root.d.memory); font.pixelSize: 25; font.weight: Font.Bold; color: root.c.accent2 }
                          Words {
                              x: 16; y: 63; font.pixelSize: 12; color: root.c.muted
                              text: (root.d.used.toFixed(1) + " / " + root.d.total.toFixed(1) + " GB").replace(/\./g, i18n.language === "tr" ? "," : ".")
                          }
                          Rectangle {
                              anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16; bottomMargin: 13 }
                              height: 6; radius: 3; color: root.c.hover
                              Rectangle { height: 6; radius: 3; color: root.c.accent2; width: parent.width * root.d.memory / 100; Behavior on width { NumberAnimation { duration: 500; easing.type: Easing.OutCubic } } }
                          }
                      }
                  }
                }
            }
            Edges { flick: upper }

            // --- what plays: fills the room that is left ---
            Box {
                id: song
                objectName: "song"
                visible: settings.values.player && height > 176   // on a very short screen there is no room for it
                order: 5.6
                y: machine.y + machine.height + 14; height: power.y - 14 - y
                property real localPosition: 0
                property real shownPosition: 0
                // 1 while it plays, slowly 0 when it pauses
                property real alive: root.playing && root.m.playing ? 1 : 0
                Behavior on alive { NumberAnimation { duration: 620; easing.type: Easing.InOutCubic } }
                property real measured: 0      // how loud (50 times a second)
                property real loud: 0          // the same, smoothed: it swells fast and falls slowly
                property real phase: 0
                Connections { target: music; function onPulse(v) { song.measured = v } }
                FrameAnimation {
                    running: root.active && song.visible && song.alive > 0
                    onTriggered: {
                        const dt = Math.min(frameTime, 0.05), h = root.m && root.m.playing ? song.measured : 0
                        song.loud += (h - song.loud) * (1 - Math.exp(-(h > song.loud ? 22 : 5) * dt))
                        song.phase = (song.phase + dt * (2.6 + 2.2 * song.loud)) % (2 * Math.PI)
                        wave.requestPaint()
                    }
                }
                FrameAnimation { running: root.active && Math.abs(song.shownPosition - song.localPosition) > 0.02; onTriggered: song.shownPosition += (song.localPosition - song.shownPosition) * (1 - Math.exp(-14 * frameTime)) }
                Connections { target: music; function onChanged() { if (!seekArea.pressed) song.localPosition = root.m.position || 0 } }
                // Windows tells every half second; in between the time flows here
                FrameAnimation { running: root.active && root.playing && !!root.m.playing && !seekArea.pressed; onTriggered: song.localPosition = Math.min(root.m.length, song.localPosition + frameTime) }

                Words { anchors.centerIn: parent; visible: !root.playing; text: root.t.nothing_plays; color: root.c.muted }
                Item {
                    id: inside
                    anchors { fill: parent; margins: 16 }
                    visible: root.playing
                    readonly property bool wide: height > 340
                    Item {
                        id: cover
                        readonly property real size: inside.wide ? Math.min(inside.width, inside.height - 162) : Math.min(152, inside.height - 104)
                        width: size; height: size
                        x: inside.wide ? (inside.width - size) / 2 : 0
                        scale: 0.93 + 0.05 * song.alive + 0.02 * song.alive * song.loud
                        // two halos behind it open with the beat
                        Repeater {
                            model: 2
                            Rectangle {
                                required property int index
                                anchors.centerIn: parent
                                width: parent.width + 2 * (index + 1) * (1.5 + 3 * song.loud) * song.alive; height: width
                                radius: 16 + (width - parent.width) / 2
                                color: root.faded(index ? root.c.accent2 : root.c.accent, index ? 0.16 : 0.34)
                                opacity: song.alive
                                z: -1 - index
                            }
                        }
                        Rectangle { anchors.fill: parent; radius: 16; color: root.c.hover; Glyph { anchors.centerIn: parent; visible: shownCover.opacity < 1; text: "\uE8D6"; font.pixelSize: parent.width * 0.3; color: root.c.accent } }
                        Image {
                            id: picture
                            anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; visible: false; cache: false; retainWhileLoading: true
                            sourceSize.width: Math.ceil(width * Screen.devicePixelRatio)
                            source: root.playing ? (root.m.coverUrl || "") : ""
                        }
                        Rectangle { id: coverMask; anchors.fill: parent; radius: 16; visible: false; layer.enabled: true; layer.smooth: true }
                        MultiEffect {
                            id: shownCover
                            anchors.fill: parent; source: picture; maskEnabled: true; maskSource: coverMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1.0
                            opacity: picture.status === Image.Ready && picture.source != "" ? 1 : 0
                            Behavior on opacity { NumberAnimation { duration: 200 } }
                        }
                    }
                    Column {
                        x: inside.wide ? 0 : cover.width + 24
                        y: inside.wide ? cover.height + 12 : (cover.height - height) / 2
                        width: inside.width - x
                        Words { objectName: "songTitle"; width: parent.width; text: root.m.title || ""; font.pixelSize: 17; font.weight: Font.Bold; horizontalAlignment: inside.wide ? Text.AlignHCenter : Text.AlignLeft }
                        Words { width: parent.width; text: root.m.artist || ""; font.pixelSize: 13; color: root.c.accent; horizontalAlignment: inside.wide ? Text.AlignHCenter : Text.AlignLeft }
                    }
                    Item {
                        id: timeline
                        anchors { left: parent.left; right: parent.right; bottom: buttons.top; bottomMargin: 8 }
                        height: 35; visible: (root.m.length || 0) > 0
                        // the part played is a flowing wave while it plays, a straight line when it pauses
                        Canvas {
                            id: wave
                            readonly property real ratio: Screen.devicePixelRatio
                            readonly property real w: parent.width + 16
                            readonly property real part: Math.min(1, song.shownPosition / Math.max(1, root.m.length || 1))
                            readonly property real handle: seekArea.containsMouse || seekArea.pressed ? 1 : 0
                            property real grab: handle
                            Behavior on grab { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                            x: -8; width: w * ratio; height: 22 * ratio
                            scale: 1 / ratio; transformOrigin: Item.TopLeft
                            onPartChanged: requestPaint()
                            onGrabChanged: requestPaint()
                            onWidthChanged: requestPaint()
                            Connections { target: theme; function onChanged() { wave.requestPaint() } }
                            onPaint: {
                                const g = getContext("2d"), h = 22, o = h / 2, b = 8, last = w - 8, u = b + (last - b) * part
                                const a = song.alive * (1 - 0.6 * grab) * (2.2 + 4.6 * song.loud), k = 2 * Math.PI / 30
                                const one = Qt.color(root.c.accent), two = Qt.color(root.c.accent2), ink = Qt.color(root.c.text)
                                g.reset(); g.scale(ratio, ratio); g.lineCap = "round"; g.lineJoin = "round"
                                if (u + 9 < last) {
                                    g.strokeStyle = Qt.rgba(one.r, one.g, one.b, 0.20); g.lineWidth = 5
                                    g.beginPath(); g.moveTo(u + 9, o); g.lineTo(last, o); g.stroke()
                                }
                                const paint = g.createLinearGradient(b, 0, Math.max(b + 1, u), 0)
                                paint.addColorStop(0, Qt.rgba(one.r, one.g, one.b, 1)); paint.addColorStop(1, Qt.rgba(two.r, two.g, two.b, 1))
                                g.strokeStyle = paint; g.lineWidth = 4.5; g.beginPath()
                                for (let x = b; ; x = Math.min(u, x + 2)) {
                                    const z = Math.min(1, (x - b) / 22, (u - x) / 22)   // flat at both ends
                                    const y = o + a * z * Math.sin(x * k - song.phase)
                                    if (x === b) g.moveTo(x, y); else g.lineTo(x, y)
                                    if (x >= u) break
                                }
                                g.stroke()
                                const tall = 13 + 3 * grab, thick = 4.5 + 1.5 * grab
                                g.fillStyle = Qt.rgba(ink.r, ink.g, ink.b, 1); g.beginPath(); g.roundedRect(u - thick / 2, o - tall / 2, thick, tall, thick / 2, thick / 2); g.fill()
                            }
                        }
                        Words { y: 20; text: root.clock(song.localPosition); font.pixelSize: 11; color: root.c.muted }
                        Words { y: 20; anchors.right: parent.right; text: root.clock(root.m.length || 0); font.pixelSize: 11; color: root.c.muted }
                        MouseArea {
                            id: seekArea
                            width: parent.width; height: 22; hoverEnabled: true; enabled: !!root.m.canSeek; cursorShape: Qt.PointingHandCursor
                            function put(x) { song.localPosition = Math.max(0, Math.min(1, x / width)) * root.m.length }
                            onPressed: e => put(e.x)
                            onPositionChanged: e => { if (pressed) put(e.x) }
                            onReleased: music.seek(song.localPosition)
                        }
                    }
                    Row {
                        id: buttons
                        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
                        spacing: 10
                        PlayButton { glyph: "\uE892"; usable: !!root.m.canPrevious; onPressed: music.previous() }
                        PlayButton { objectName: "playButton"; glyph: root.m.playing ? "\uE769" : "\uE768"; big: true; square: !!root.m.playing; onPressed: music.toggle() }
                        PlayButton { glyph: "\uE893"; usable: !!root.m.canNext; onPressed: music.next() }
                    }
                }
            }

            // --- the power buttons ---
            Item {
                id: power
                anchors.bottom: parent.bottom
                width: parent.width; height: 46
                transform: Translate { x: root.late(6.6) * 130 * root.side }
                opacity: 1 - root.late(6.6)
                Row {
                    width: parent.width; spacing: 8
                    readonly property real each: (width - 32) / 5
                    PowerButton { width: parent.each; glyph: "\uE713"; what: "settings"; tipText: root.t.windows_settings }
                    PowerButton { width: parent.each; glyph: "\uE72E"; what: "lock"; tipText: root.t.lock }
                    PowerButton { width: parent.each; glyph: "\uE708"; what: "sleep"; tipText: root.t.sleep; hold: true }
                    PowerButton { width: parent.each; glyph: "\uE72C"; what: "restart"; tipText: root.t.restart; hold: true }
                    PowerButton { width: parent.each; glyph: "\uE7E8"; what: "shutdown"; tipText: root.t.shutdown; hold: true }
                }
                // its words appear between what plays and the buttons, taking no room
                Rectangle {
                    id: tip
                    property var owner: null
                    property string words: ""
                    function show(button) {
                        const first = opacity < 0.05
                        words = button.tipText + (button.hold ? " · " + root.t.hold : "")
                        glide.enabled = !first
                        x = Math.max(0, Math.min(power.width - width, button.x + button.width / 2 - width / 2))
                        owner = button
                    }
                    function hide(button) { if (owner === button) owner = null }
                    y: opacity * -6 - 25
                    width: tipWords.implicitWidth + 24; height: 26; radius: 13
                    color: root.c.text
                    opacity: owner ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                    Behavior on x { id: glide; NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
                    Words { id: tipWords; anchors.centerIn: parent; text: tip.words; font.pixelSize: 12; color: root.c.base }
                }
            }
          }
          Loader {   // the Wi-Fi and Bluetooth page, loaded the first time it opens
            x: 15 + (1 - root.slide) * parent.width * root.side; y: 15; width: parent.width - 30; height: parent.height - 30
            opacity: Math.min(1, root.slide * 1.3); visible: root.slide > 0.001 && root.lastPage !== "settings"; enabled: root.page === "wifi" || root.page === "bt"
            active: root.page === "wifi" || root.page === "bt" || item !== null
            sourceComponent: Links { c: root.c; textFont: root.textFont; iconFont: root.iconFont; which: root.lastPage === "bt" ? "bt" : "wifi"; open: root.active && (root.page === "wifi" || root.page === "bt"); onBack: root.back(); onClose: root.dismiss() }
          }
          SettingsPage {   // the settings
            id: settingsPage
            objectName: "settingsPage"
            x: 15 + (1 - root.slide) * parent.width * root.side; y: 15; width: parent.width - 30; height: parent.height - 30; titleSize: 19; settingsCorner: 16
            opacity: Math.min(1, root.slide * 1.3); visible: root.slide > 0.001 && root.lastPage === "settings"; enabled: root.page === "settings"
            onBack: root.back()
            SettingsGroup {
                title: root.t.panel_settings
                SettingSwitch { key: "graphs"; text: root.t.show_graphs }
                SettingSwitch { key: "player"; text: root.t.show_player }
                SettingChoice { key: "wheel"; text: root.t.wheel; options: [1, 2, 5].map(n => ({ id: n, name: n + "" })) }
            }
          }
        }
    }

    focus: true
    Keys.onEscapePressed: if (page !== "") back(); else dismiss()
    Keys.onSpacePressed: if (page === "" && playing) music.toggle()
}
