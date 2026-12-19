// power-profiles-daemon. Module: org.kde.plasma.private.batterymonitor (powerdevil 6.8.4:
// PowerProfilesControl isPowerProfileDaemonInstalled/profiles/activeProfile/setProfile).
import QtQuick
import org.kde.plasma.private.batterymonitor

Item {
    id: root
    visible: false

    PowerProfilesControl { id: ppc; isSilent: true }

    readonly property bool available: ppc.isPowerProfileDaemonInstalled && ppc.profiles.length > 1
    readonly property string activeProfile: ppc.activeProfile
    readonly property var profiles: ppc.profiles
    function setProfile(p) { ppc.setProfile(p) }
}
