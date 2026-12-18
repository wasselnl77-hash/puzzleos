// PuzzleOS Help Center window: page list on the left, Markdown text on the right.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 860
    height: 560
    visible: true
    title: "Help Center"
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
                        source: "file:///usr/share/icons/hicolor/scalable/apps/puzzleos-logo.svg"
                        sourceSize.width: 32
                        sourceSize.height: 32
                    }
                    Label { text: "Help Center"; font.bold: true; font.pixelSize: 18 }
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
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            Label {
                width: parent.width
                padding: 24
                wrapMode: Text.Wrap
                textFormat: Text.MarkdownText
                text: pages[win.current].text
                onLinkActivated: function (link) { helper.openLink(link) }
            }
        }
    }
}
