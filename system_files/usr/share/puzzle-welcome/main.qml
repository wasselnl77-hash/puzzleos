// Welcome: page list on the left, one page on the right. Its own colours (the desktops it runs on have no KDE theme).
import QtQuick
import QtQuick.Window

Window {
    id: win
    width: 860
    height: 560
    minimumWidth: 860
    minimumHeight: 560
    x: Screen.virtualX + Math.round((Screen.width - width) / 2)
    y: Screen.virtualY + Math.round((Screen.height - height) / 2)
    visible: true
    title: tx("Welcome")
    color: bg

    readonly property bool light: st.look === true && st.colours === "light"
    readonly property color bg: light ? "#eff0f1" : "#202326"
    readonly property color bar: light ? "#dee0e2" : "#2a2e32"
    readonly property color hover: light ? "#cfd2d5" : "#363b40"
    readonly property color view: light ? "#ffffff" : "#1b1e20"
    readonly property color card: light ? "#fbfbfc" : "#282b30"
    readonly property color chosen: light ? "#e6daf0" : "#383043"
    readonly property color fg: light ? "#232629" : "#f2f3f4"
    readonly property color dim: light ? "#5c636a" : "#a1a9b1"
    readonly property color accent: "#9a4fcf"
    readonly property color accentSel: "#713e93"

    property var info: JSON.parse(startData)
    property var st: info.status
    property var found: ({"missing": [], "already": ""})
    property int page: 0
    property string pageId: info.pages[page].id
    property string choice: info.choice
    property string openItem: ""
    readonly property string firstItem: found.missing.length ? found.missing[0].id : ""
    property string note: ""
    property string failed: info.status.error || ""
    property int kept: 0
    property bool copied: false

    function tx(s) { return l10n ? l10n.tr(s) : s }     // null while the window closes
    function take(answer) {
        var r = JSON.parse(answer)
        failed = r.error || ""
        note = r.note || ""
        if (r.status && !r.status.error) st = r.status
        if (r.kept !== undefined) kept = r.kept
    }
    function next() {
        if (page === info.pages.length - 1) { Qt.quit(); win.close(); return }
        if (pageId === "look") take(backend.choose(choice))
        var keepNote = note
        if (!failed) { page += 1; note = keepNote }
    }
    onPageChanged: {
        failed = ""; note = ""; kept = 0
        if (info.pages[page].id === "missing") found = JSON.parse(backend.missing())
    }
    Component.onCompleted: found = JSON.parse(backend.missing())

    component Txt: Text {
        color: win.fg
        font.family: "Noto Sans"
        font.pixelSize: 13
        textFormat: Text.PlainText
    }

    // a flat button; the one that has the keyboard is drawn lighter
    component Btn: Rectangle {
        id: btn
        property string label
        property bool primary: false
        property string icon: ""
        signal clicked()
        implicitWidth: Math.max(96, row.implicitWidth + 36)
        implicitHeight: 34
        radius: 6
        color: primary ? (area.containsMouse || activeFocus ? "#ab63db" : win.accent)
                       : (area.containsMouse || activeFocus ? "#474e55" : win.hover)
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: label
        Keys.onReturnPressed: clicked()
        Keys.onSpacePressed: clicked()
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Image { visible: btn.icon !== ""; source: btn.icon; width: 16; height: 16; sourceSize.width: 32; sourceSize.height: 32; anchors.verticalCenter: parent.verticalCenter }
            Txt { text: btn.label; color: btn.primary ? "#ffffff" : win.fg }
        }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: btn.clicked() }
    }

    component Choice: Rectangle {
        id: tile
        property bool on: false
        property string label: ""
        signal picked()
        color: on ? win.chosen : (area.containsMouse || activeFocus ? "#30343a" : win.card)
        radius: 8
        activeFocusOnTab: true
        Accessible.role: Accessible.RadioButton
        Accessible.name: label
        Accessible.checked: on
        Keys.onReturnPressed: picked()
        Keys.onSpacePressed: picked()
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: tile.picked() }
    }

    component Heading: Column {
        property string title
        property string sub
        x: 0; y: 17
        width: parent.width
        spacing: 9
        Txt { text: parent.title; font.pixelSize: 25; font.bold: true }
        Txt { text: parent.sub; font.pixelSize: 14; color: win.dim; width: parent.width; wrapMode: Text.Wrap }
    }

    component Folder: Item {
        property color tint
        width: 64; height: 54
        Rectangle { width: 30; height: 14; radius: 4; color: Qt.darker(parent.tint, 1.25) }
        Rectangle { y: 7; width: 64; height: 47; radius: 5; color: parent.tint }
    }

    // a small drawing of the desktop, as it is and with the look
    component Desk: Item {
        id: desk
        property bool styled
        property string de: info.desktop
        width: 259; height: 162
        clip: true
        Item {
            width: 1280; height: 800
            scale: desk.width / 1280
            transformOrigin: Item.TopLeft
            Image { anchors.fill: parent; source: wallpaperUrl; fillMode: Image.PreserveAspectCrop; sourceSize.width: 640 }
            Column {
                visible: !desk.styled && desk.de === "cinnamon"
                x: 90; y: 40; spacing: 40
                Repeater {
                    model: ["#3584e4", "#8ab4f0", "#33c27f"]
                    Rectangle { width: 64; height: 58; radius: 8; color: modelData }
                }
            }
            Rectangle {   // a file manager window
                id: files
                readonly property bool light: !desk.styled && desk.de === "xfce"
                x: 600; y: 130; width: 620; height: 470; radius: 12
                color: desk.styled ? "#202326" : light ? "#ffffff" : "#242428"
                Rectangle { width: parent.width; height: 74; radius: 12; color: desk.styled ? "#2a2e32" : files.light ? "#dcdcdc" : "#2e2e32" }
                Rectangle { y: 62; width: 160; height: parent.height - 62; radius: 12; color: desk.styled ? "#2a2e32" : files.light ? "#f0efee" : "#2a2a2e" }
                Rectangle { x: 10; y: 96; width: 140; height: 28; radius: 5; color: desk.styled ? "#363b40" : "#3584e4" }
                Column {
                    x: 26; y: 140; spacing: 30
                    Repeater {
                        model: 6
                        Rectangle { width: 92; height: 9; radius: 4; color: files.light ? "#666666" : "#b9bec4" }
                    }
                }
                Grid {
                    x: 200; y: 116; columns: 4; columnSpacing: 40; rowSpacing: 62
                    Repeater {
                        model: 6
                        Folder { tint: desk.styled ? win.accent : "#6ea8ea" }
                    }
                    Repeater {
                        model: 2
                        Rectangle { width: 46; height: 58; radius: 4; color: files.light ? "#d8d8d8" : "#eeeeee" }
                    }
                }
            }
            Rectangle {   // the bar
                readonly property bool atTop: desk.styled ? info.usualBar === "top" : desk.de !== "cinnamon"
                y: atTop ? 0 : 800 - height
                width: 1280
                height: desk.styled ? 48 : desk.de === "cinnamon" ? 40 : 32
                color: desk.styled ? "#202326" : desk.de === "gnome" ? "#000000" : desk.de === "xfce" ? "#2e2e2e" : "#1f1f23"
                Image { visible: desk.styled; x: 10; y: 6; width: 36; height: 36; source: logoUrl; sourceSize.width: 72; sourceSize.height: 72 }
                Row {
                    visible: desk.styled
                    x: 70; y: 10; spacing: 18
                    Repeater {
                        model: ["#ff8a3d", "#4d5359", "#2f9be8"]
                        Rectangle { width: 28; height: 28; radius: 6; color: modelData }
                    }
                }
                Row {
                    visible: !desk.styled && desk.de !== "gnome"
                    x: 12; anchors.verticalCenter: parent.verticalCenter; spacing: 16
                    Rectangle { width: 22; height: 22; radius: 11; color: "#3daee9" }
                    Rectangle { width: 60; height: 10; radius: 5; color: "#eeeeee"; anchors.verticalCenter: parent.verticalCenter }
                    Repeater {
                        model: desk.de === "cinnamon" ? 3 : 1
                        Rectangle { width: 24; height: 22; radius: 4; color: "#8a9199" }
                    }
                }
                Rectangle { visible: desk.de === "gnome"; anchors.centerIn: parent; width: 110; height: 10; radius: 5; color: "#eeeeee" }
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 14
                    Repeater {
                        model: 3
                        Rectangle { width: 18; height: 18; radius: 4; color: "#dfe2e5" }
                    }
                }
            }
            Rectangle {   // Xfce's dock of today
                visible: !desk.styled && desk.de === "xfce"
                x: 500; y: 752; width: 280; height: 48; radius: 6; color: "#2e2e2e"
                Row {
                    anchors.centerIn: parent; spacing: 16
                    Repeater {
                        model: 5
                        Rectangle { width: 30; height: 28; radius: 4; color: index % 2 ? "#c0bfbc" : "#2b9fd9" }
                    }
                }
            }
        }
    }

    // ---- the page list --------------------------------------------------------------------------------------------
    Rectangle {
        width: 230
        height: parent.height
        color: win.bar
        Image { x: 12; y: 14; width: 32; height: 32; source: win.light ? darkLogoUrl : logoUrl; sourceSize.width: 64; sourceSize.height: 64 }
        Txt { x: 54; y: 30 - height / 2; text: win.title; font.pixelSize: 18; font.bold: true }
        Column {
            x: 6; y: 64
            spacing: 4
            Repeater {
                model: info.pages
                Rectangle {
                    width: 218; height: 30; radius: 6
                    color: index === win.page ? win.accentSel : (navArea.containsMouse || activeFocus ? win.hover : "transparent")
                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: modelData.title
                    Keys.onReturnPressed: win.page = index
                    Keys.onSpacePressed: win.page = index
                    Txt { x: 10; anchors.verticalCenter: parent.verticalCenter; text: modelData.title; font.pixelSize: 13; color: index === win.page ? "#ffffff" : win.fg }
                    MouseArea { id: navArea; anchors.fill: parent; hoverEnabled: true; onClicked: win.page = index }
                }
            }
        }
    }

    // ---- the pages ------------------------------------------------------------------------------------------------
    Item {
        id: body
        x: 258
        width: win.width - 258 - 28
        height: win.height

        // 1: the look
        Item {
            visible: win.pageId === "look"
            anchors.fill: parent
            Heading { title: win.tx("Welcome to PuzzleOS"); sub: win.tx("Choose a look for your desktop. You can change it later.") }
            Row {
                y: 104
                spacing: 16
                Repeater {
                    model: [
                        {"id": "pz", "title": win.tx("PuzzleOS look"), "text": win.tx("Dark surfaces, a purple accent and one bar with the P> menu.")},
                        {"id": "keep", "title": win.tx("Leave it as it is"), "text": win.tx("%1 as Fedora ships it, with the PuzzleOS wallpaper.").replace("%1", info.name)}]
                    Choice {
                        width: (body.width - 16) / 2; height: 298; radius: 10
                        on: win.choice === modelData.id
                        label: modelData.title
                        onPicked: win.choice = modelData.id
                        Desk { x: 10; y: 10; width: parent.width - 20; height: Math.round(width * 800 / 1280); styled: modelData.id === "pz" }
                        Rectangle {
                            x: 14; y: 189; width: 18; height: 18; radius: 9
                            color: parent.on ? win.accent : "#4a5056"
                            Rectangle {
                                anchors.centerIn: parent
                                width: parent.parent.on ? 7 : 14; height: width; radius: width / 2
                                color: parent.parent.on ? "#ffffff" : win.view
                            }
                        }
                        Txt { x: 42; y: 198 - height / 2; text: modelData.title; font.pixelSize: 14; font.bold: true }
                        Txt { x: 14; y: 220; width: parent.width - 28; text: modelData.text; color: win.dim; wrapMode: Text.Wrap }
                    }
                }
            }
            Txt { y: 428; width: parent.width; wrapMode: Text.Wrap; color: win.dim; text: win.tx("Your files and apps stay as they are.") }
        }

        // 2: fine-tuning
        Item {
            visible: win.pageId === "tune"
            anchors.fill: parent
            Heading { title: win.tx("Fine-tuning"); sub: win.tx("Changes show at once.") }
            Column {
                y: 104
                spacing: 20
                Item {
                    visible: !!(win.st.rows && win.st.rows.colours)
                    width: body.width; height: 34
                    Txt { y: 17 - height / 2; text: win.tx("Colours"); font.pixelSize: 13 }
                    Rectangle {
                        x: 126; width: 212; height: 34; radius: 7; color: win.card
                        Row {
                            x: 3; y: 3
                            Repeater {
                                model: [{"id": "dark", "title": win.tx("Dark")}, {"id": "light", "title": win.tx("Light")}]
                                Choice {
                                    width: 103; height: 28; radius: 5
                                    on: win.st.colours === modelData.id
                                    color: on ? win.accentSel : (activeFocus ? win.hover : "transparent")
                                    label: modelData.title
                                    onPicked: win.take(backend.set("colours", modelData.id))
                                    Txt { anchors.centerIn: parent; text: modelData.title; color: parent.on ? "#ffffff" : win.dim }
                                }
                            }
                        }
                    }
                }
                Item {
                    visible: !!(win.st.rows && win.st.rows.wallpaper)
                    width: body.width; height: 98
                    Txt { y: 37 - height / 2; text: win.tx("Wallpaper"); font.pixelSize: 13 }
                    Row {
                        x: 126
                        spacing: 13
                        Repeater {
                            model: [{"id": "facets", "title": win.tx("Facets")}, {"id": "plain", "title": win.tx("Plain dark")},
                                    {"id": "own", "title": win.tx("Your picture…")}]
                            Item {
                                id: paper
                                readonly property bool on: modelData.id === "own"
                                    ? !!win.st.wallpaper && win.st.wallpaper !== "facets" && win.st.wallpaper !== "plain"
                                    : win.st.wallpaper === modelData.id || (!win.st.wallpaper && modelData.id === "facets")
                                width: 130; height: 98
                                Rectangle {
                                    width: 130; height: 74; radius: 7
                                    color: modelData.id === "plain" ? "#2b1d3d" : win.card
                                    opacity: paperArea.containsMouse || activeFocus ? 0.85 : 1
                                    clip: true
                                    activeFocusOnTab: true
                                    Accessible.role: Accessible.RadioButton
                                    Accessible.name: modelData.title
                                    Accessible.checked: paper.on
                                    function pick() {
                                        win.take(modelData.id === "own" ? backend.pickPicture() : backend.set("wallpaper", modelData.id))
                                    }
                                    Keys.onReturnPressed: pick()
                                    Keys.onSpacePressed: pick()
                                    Image {
                                        visible: modelData.id === "facets"
                                        anchors.fill: parent
                                        source: visible ? wallpaperUrl : ""
                                        sourceSize.width: 260
                                        fillMode: Image.PreserveAspectCrop
                                    }
                                    Image {
                                        visible: modelData.id === "own"
                                        anchors.centerIn: parent
                                        width: 36; height: 36; sourceSize.width: 72; sourceSize.height: 72
                                        source: "icons/picture.svg"
                                    }
                                    Rectangle {
                                        visible: paper.on
                                        x: 106; y: 6; width: 18; height: 18; radius: 9; color: win.accent
                                        Image { anchors.centerIn: parent; width: 12; height: 12; sourceSize.width: 24; sourceSize.height: 24; source: "icons/check.svg" }
                                    }
                                    MouseArea { id: paperArea; anchors.fill: parent; hoverEnabled: true; onClicked: parent.pick() }
                                }
                                Txt {
                                    y: 80; width: 130; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                                    text: modelData.title; font.pixelSize: 12; color: paper.on ? win.fg : win.dim
                                }
                            }
                        }
                    }
                }
                Item {
                    visible: !!(win.st.rows && win.st.rows.bar)
                    width: body.width; height: 92
                    Txt { y: 37 - height / 2; text: win.tx("Bar position"); font.pixelSize: 13 }
                    Row {
                        x: 126
                        spacing: 10
                        Repeater {
                            model: [{"id": "bottom", "title": win.tx("Bottom")}, {"id": "top", "title": win.tx("Top")},
                                    {"id": "left", "title": win.tx("Left")}, {"id": "right", "title": win.tx("Right")}]
                            Choice {
                                width: 96; height: 92
                                on: win.st.bar === modelData.id
                                label: modelData.title
                                onPicked: win.take(backend.set("bar", modelData.id))
                                Rectangle {
                                    x: 16; y: 14; width: 64; height: 44; radius: 3; color: "#5a3172"
                                    Rectangle {
                                        color: "#0f1012"
                                        width: modelData.id === "left" || modelData.id === "right" ? 8 : 64
                                        height: modelData.id === "left" || modelData.id === "right" ? 44 : 8
                                        x: modelData.id === "right" ? 56 : 0
                                        y: modelData.id === "bottom" ? 36 : 0
                                    }
                                }
                                Txt { y: 75 - height / 2; width: 96; horizontalAlignment: Text.AlignHCenter; text: modelData.title; font.pixelSize: 12; color: parent.on ? win.fg : win.dim }
                            }
                        }
                    }
                }
                Item {
                    visible: !!(win.st.rows && win.st.rows.dav)
                    width: body.width; height: 34
                    Txt { y: 17 - height / 2; text: win.tx("Music bars"); font.pixelSize: 13 }
                    Rectangle {
                        x: 126; width: 150; height: 34; radius: 7; color: win.card
                        Row {
                            x: 3; y: 3
                            Repeater {
                                model: [{"id": "off", "title": win.tx("Off")}, {"id": "on", "title": win.tx("On")}]
                                Choice {
                                    width: 72; height: 28; radius: 5
                                    on: win.st.dav === modelData.id
                                    color: on ? win.accentSel : (activeFocus ? win.hover : "transparent")
                                    label: modelData.title
                                    onPicked: win.take(backend.set("dav", modelData.id))
                                    Txt { anchors.centerIn: parent; text: modelData.title; color: parent.on ? "#ffffff" : win.dim }
                                }
                            }
                        }
                    }
                    Txt {
                        x: 292; y: 17 - height / 2; width: body.width - x; wrapMode: Text.WordWrap; font.pixelSize: 12; color: win.dim
                        text: win.tx("Small bars in the panel that move with your music.")
                    }
                }
            }
        }

        // 3: what is missing
        Item {
            visible: win.pageId === "missing"
            anchors.fill: parent
            Heading {
                title: win.tx("What is missing")
                sub: win.found.missing.length ? win.tx("PuzzleOS adds only what you choose. This computer does not have:")
                                              : win.tx("Nothing from our list is missing on this computer.")
            }
            Flickable {
                id: list
                y: 96; width: parent.width; height: 396
                contentHeight: rows.height
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                Column {
                    id: rows
                    width: list.width
                    spacing: 8
                    Repeater {
                        model: win.found.missing
                        Rectangle {
                            id: item
                            readonly property bool open: win.openItem === modelData.id
                            width: rows.width
                            height: open ? steps.y + steps.height + 14 : head.height + 22
                            radius: 10
                            color: win.card
                            Image { x: 14; y: 13; width: 32; height: 32; sourceSize.width: 64; sourceSize.height: 64; source: "icons/" + modelData.id + ".svg" }
                            Column {
                                id: head
                                x: 60; y: 11
                                width: item.width - 60 - 140
                                spacing: 3
                                Txt { text: modelData.title; font.pixelSize: 14; font.bold: true }
                                Txt { text: modelData.text; font.pixelSize: 12; color: win.dim; width: parent.width; wrapMode: Text.Wrap }
                                Txt { visible: modelData.note !== ""; text: modelData.note; font.pixelSize: 12; color: win.dim; width: parent.width; wrapMode: Text.Wrap }
                            }
                            Btn {
                                x: item.width - width - 12; y: 14; height: 30; width: Math.max(100, implicitWidth - 12)
                                label: item.open ? win.tx("Hide steps") : win.tx("How to add")
                                onClicked: { win.copied = false; win.openItem = item.open ? "" : modelData.id }
                            }
                            Column {
                                id: steps
                                visible: item.open
                                x: 60; y: head.y + head.height + 9
                                width: item.width - 74
                                spacing: 8
                                Txt { text: modelData.intro; font.pixelSize: 12; width: parent.width; wrapMode: Text.Wrap }
                                Rectangle {
                                    visible: modelData.commands.length > 0
                                    width: parent.width
                                    height: code.height + 14
                                    radius: 6
                                    color: win.view
                                    TextEdit {
                                        id: code
                                        x: 12; y: 7; width: parent.width - 100
                                        readOnly: true; selectByMouse: true
                                        wrapMode: TextEdit.Wrap
                                        textFormat: TextEdit.PlainText
                                        text: modelData.commands.join("\n")
                                        color: win.fg; selectionColor: win.accent
                                        font.family: "Noto Sans Mono"; font.pixelSize: 12
                                    }
                                    Btn {
                                        x: parent.width - width - 8; y: 6; height: 28; width: 74
                                        label: win.copied ? win.tx("Copied") : win.tx("Copy")
                                        onClicked: { backend.copy(code.text); win.copied = true }
                                    }
                                }
                                Txt { visible: modelData.after !== ""; text: modelData.after; font.pixelSize: 12; color: win.dim; width: parent.width; wrapMode: Text.Wrap }
                            }
                        }
                    }
                }
            }
            Txt { y: 525 - height / 2; width: parent.width - 212; wrapMode: Text.Wrap; font.pixelSize: 12; color: win.dim; text: win.found.already }
        }

        // 4: done
        Item {
            visible: win.pageId === "done"
            anchors.fill: parent
            Heading { title: win.tx("You are all set"); sub: win.tx("If you get stuck, start here.") }
            Column {
                y: 104
                spacing: 8
                Repeater {
                    model: (info.help ? [{"id": "help", "title": win.tx("Help Center"), "text": win.tx("Short answers on this computer. No internet needed.")}] : [])
                           .concat([{"id": "web", "title": win.tx("Handbook"), "text": win.tx("The full guide, on the PuzzleOS website.")}])
                    Rectangle {
                        width: body.width; height: 70; radius: 10; color: win.card
                        Image { x: 14; y: 15; width: 40; height: 40; sourceSize.width: 80; sourceSize.height: 80; source: modelData.id === "help" ? helpIconUrl : "icons/handbook.svg" }
                        Txt { x: 68; y: 15; text: modelData.title; font.pixelSize: 14; font.bold: true }
                        Txt { x: 68; y: 37; width: parent.width - 68 - 100; elide: Text.ElideRight; text: modelData.text; font.pixelSize: 12; color: win.dim }
                        Btn {
                            x: parent.width - width - 12; y: 19; height: 32; width: 80
                            label: win.tx("Open")
                            onClicked: modelData.id === "help" ? backend.openHelp() : backend.openHandbook()
                        }
                    }
                }
            }
            Txt { y: 276; width: parent.width; wrapMode: Text.Wrap; font.pixelSize: 13; text: win.tx("You can open Welcome again from the menu.") }
            Column {
                y: 328
                width: parent.width
                spacing: 6
                visible: (win.st.changes || 0) > 0 || win.note !== ""
                Txt { text: win.tx("Changed your mind?"); font.pixelSize: 14; font.bold: true }
                Txt { text: win.tx("This puts back the settings you had before."); font.pixelSize: 12; color: win.dim; width: parent.width; wrapMode: Text.Wrap }
                Item { width: 1; height: 4 }
                Btn {
                    visible: (win.st.changes || 0) > 0 && win.kept === 0
                    icon: "icons/undo.svg"
                    label: win.st.look ? win.tx("Undo the PuzzleOS look") : win.tx("Put the old settings back")
                    onClicked: { win.take(backend.undo(false)); win.choice = "keep" }
                }
                Btn {
                    visible: win.kept > 0
                    icon: "icons/undo.svg"
                    label: win.tx("Put those back too")
                    onClicked: win.take(backend.undo(true))
                }
            }
        }

        Txt {
            y: 470
            width: parent.width
            visible: text !== ""
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
            font.pixelSize: 12
            color: win.failed ? (win.light ? "#a01c1c" : "#f0a0a0") : win.dim
            text: win.failed || win.note
        }
    }

    Row {
        anchors.right: parent.right
        anchors.rightMargin: 20
        y: win.height - 52
        spacing: 8
        Btn { visible: win.page > 0; label: win.tx("Back"); onClicked: win.page -= 1 }
        Btn { primary: true; label: win.page === win.info.pages.length - 1 ? win.tx("Close") : win.tx("Next"); onClicked: win.next() }
    }
}
