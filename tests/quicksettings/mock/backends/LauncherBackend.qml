import QtQuick
Item { visible: false; property bool available: true; property var opened: []; function open(n) { opened = opened.concat([n]) } }
