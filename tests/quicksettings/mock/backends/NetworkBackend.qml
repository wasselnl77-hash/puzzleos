import QtQuick
Item {
    visible: false
    property bool available: true
    property bool wifiOn: true
    property string detail: "PuzzleNet"
    property bool airplaneAvailable: true
    property bool airplaneOn: false
    function setWifi(on) { wifiOn = on }
    function setAirplane(on) { airplaneOn = on; if (on) wifiOn = false }
}
