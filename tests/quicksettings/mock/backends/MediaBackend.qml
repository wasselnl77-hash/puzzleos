import QtQuick
Item {
    visible: false
    property bool available: false
    property bool playing: true
    property string track: "Pulsar Tides (Extended Mix)"
    property string artist: "Tessellate"
    property string identity: "Plouk"
    property string artUrl: ""
    property bool canNext: true
    property bool canPrevious: true
    function playPause() { playing = !playing }
    function next() {}
    function previous() {}
}
