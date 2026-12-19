import QtQuick
Item {
    visible: false
    property bool available: true
    property string activeProfile: "balanced"
    property var profiles: ["power-saver", "balanced", "performance"]
    function setProfile(p) { activeProfile = p }
}
