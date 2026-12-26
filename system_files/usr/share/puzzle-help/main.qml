// PuzzleOS Help Center window: page list on the left, Markdown text on the right.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 860
    height: 560
    visible: true
    title: uiTitle
    property int current: 0

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // Sidebar
        Pane {
            Layout.fillHeight: true
            Layout.preferredWidth: 230
            padding: 0
            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                RowLayout {
                    Layout.margins: 12
                    spacing: 10
                    Image {
                        source: win.palette.window.hslLightness > 0.5 ? "../puzzle-welcome/logo-dark.svg"
                                                                    : "file:///usr/share/icons/hicolor/scalable/apps/puzzleos-logo.svg"
                        sourceSize.width: 32
                        sourceSize.height: 32
                    }
                    Label { text: win.title; font.bold: true; font.pixelSize: 18 }
                }
                ListView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    model: pages
                    clip: true
                    delegate: ItemDelegate {
                        width: ListView.view.width
                        text: modelData.title
                        highlighted: index === win.current
                        onClicked: win.current = index
                    }
                }
            }
        }

        // Page text
        Pane {
            Layout.fillWidth: true
            Layout.fillHeight: true
            padding: 0
            ScrollView {
                id: view
                anchors.fill: parent
                contentWidth: availableWidth
                contentHeight: page.implicitHeight
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                function scrollBy(d) {
                    const f = view.contentItem
                    f.contentY = Math.max(0, Math.min(Math.max(0, f.contentHeight - f.height), f.contentY + d))
                }

                Label {
                    id: page
                    width: view.availableWidth
                    padding: 24
                    wrapMode: Text.Wrap
                    textFormat: Text.MarkdownText
                    text: pages[win.current].text
                    onLinkActivated: function (link) { helper.openLink(link) }
                }
            }
        }
    }

    onCurrentChanged: view.contentItem.contentY = 0
    Shortcut { sequence: "PgDown"; onActivated: view.scrollBy(view.height * 0.9) }
    Shortcut { sequence: "PgUp"; onActivated: view.scrollBy(-view.height * 0.9) }
}
