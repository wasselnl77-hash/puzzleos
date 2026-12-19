import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.FormLayout {
    id: root
    twinFormLayouts: parentLayout

    property alias cfg_Period: periodSpin.value
    property alias cfg_PauseWhenCovered: pauseBox.checked
    property alias formLayout: root

    QQC2.SpinBox {
        id: periodSpin
        Kirigami.FormData.label: i18nd("plasma_wallpaper_org.puzzleos.facets.animated", "Seconds per full loop:")
        from: 20
        to: 600
        stepSize: 10
        editable: true
    }

    QQC2.CheckBox {
        id: pauseBox
        text: i18nd("plasma_wallpaper_org.puzzleos.facets.animated", "Pause while a window is maximized or full screen")
    }
}
