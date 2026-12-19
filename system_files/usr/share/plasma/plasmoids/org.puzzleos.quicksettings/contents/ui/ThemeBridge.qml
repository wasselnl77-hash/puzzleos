import QtQuick
import org.kde.kirigami as Kirigami

// Copies the live Plasma colours and animation speed into the Style singleton.
Item {
    visible: false
    // No own colorSet/inherit:false here: inside the popup window that resolved to a light palette (dark text on the
    // dark solid background, VM test 2026-12-19). Inheriting the Plasma theme gives the right colours.

    Binding { target: Style; property: "text"; value: Kirigami.Theme.textColor }
    Binding { target: Style; property: "background"; value: Kirigami.Theme.backgroundColor }
    // longDuration is 200 ms at normal speed and 0 when animations are off.
    Binding { target: Style; property: "speed"; value: Kirigami.Units.longDuration / 200 }
}
