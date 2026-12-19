import QtQuick
import org.kde.kirigami as Kirigami

// Themed icon. `name` is an icon-theme name or a file URL.
// Monochrome (symbolic) icons and `mask: true` icons are painted in `tint`.
Kirigami.Icon {
    id: root
    property string name
    property color tint: Style.text
    property bool mask: String(name).indexOf("symbolic") >= 0
    implicitWidth: 22
    implicitHeight: 22
    source: name
    color: tint
    isMask: mask
}
