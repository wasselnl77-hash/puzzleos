// Opens System Settings pages. Module: org.kde.kcmutils (KCMLauncher.openSystemSettings, KF6 kcmutils).
import QtQuick
import org.kde.kcmutils as KCMUtils

Item {
    id: root
    visible: false
    readonly property bool available: true
    // name: a KCM id such as "kcm_networkmanagement"; "" opens System Settings itself.
    function open(name) { KCMUtils.KCMLauncher.openSystemSettings(name) }
}
