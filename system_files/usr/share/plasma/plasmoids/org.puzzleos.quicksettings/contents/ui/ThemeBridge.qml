import QtQuick
import org.kde.kirigami as Kirigami

// Copies the live Plasma colours and animation speed into the Style singleton.
Item {
    visible: false
    Kirigami.Theme.colorSet: Kirigami.Theme.Window
    Kirigami.Theme.inherit: false

    Binding { target: Style; property: "text"; value: Kirigami.Theme.textColor }
    Binding { target: Style; property: "background"; value: Kirigami.Theme.backgroundColor }
    // longDuration is 200 ms at normal speed and 0 when animations are off.
    Binding { target: Style; property: "speed"; value: Kirigami.Units.longDuration / 200 }
}
