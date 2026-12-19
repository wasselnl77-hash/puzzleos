import QtQuick
Item {
    visible: false
    property bool available: true
    property bool configured: true
    property bool on: true
    property bool togglable: true
    function toggle() { on = !on }
}
