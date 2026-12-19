import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts

import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami

KCM.SimpleKCM {
    property alias cfg_openOnHover: hoverBox.checked
    property alias cfg_ownAnimation: ownAnimBox.checked

    Kirigami.FormLayout {
        QQC2.CheckBox {
            id: hoverBox
            Kirigami.FormData.label: i18n("Open:")
            text: i18n("Open on hover (opens after a short delay, closes when the pointer leaves)")
        }
        QQC2.CheckBox {
            id: ownAnimBox
            Kirigami.FormData.label: i18n("Animation:")
            text: i18n("Animate inside the popup instead of the window manager's popup effect")
        }
        QQC2.Label {
            Layout.maximumWidth: Kirigami.Units.gridUnit * 22
            wrapMode: Text.WordWrap
            opacity: 0.7
            text: i18n("The window manager's popup effect moves the whole window on the compositor and cannot drop frames, so it is the default. The in-popup animation also slides the window's content but the popup frame itself appears at once.")
        }
    }
}
