// PuzzleOS Base default desktop (runs once for a new user).
// One panel on the LEFT edge, top to bottom:
//   [Quick Settings button] (spacer) [pinned apps / open windows, centred] (spacer) [tray: network only] [clock] [menu button = logo]

var panel = new Panel;
panel.location = "left";
panel.height = 56;                 // thickness in pixels (for a vertical panel "height" is the width)
if (panel.floating !== undefined) {
    panel.floating = false;        // attached to the screen edge, not floating
}
if (panel.opacity !== undefined) {
    panel.opacity = "opaque";      // solid panel: "adaptive" | "opaque" | "translucent"
}

// Quick Settings: chevron button at the very top, its popup opens to the right (volume, brightness, Wi-Fi, Bluetooth,
// Night Light, Do Not Disturb, battery, media, notifications). Package: plasmoids/org.puzzleos.quicksettings.
panel.addWidget("org.puzzleos.quicksettings");

// Flexible spacer above and below the task bar: the pinned/running apps sit in the vertical middle.
panel.addWidget("org.kde.plasma.panelspacer");

// Task bar with pinned apps: Help Center, Firefox, Discover, Mission Center, kitty.
var tasks = panel.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
tasks.writeConfig("launchers",
    "applications:puzzle-help.desktop," +
    "applications:org.mozilla.firefox.desktop," +
    "applications:org.kde.discover.desktop," +
    "applications:io.missioncenter.MissionCenter.desktop," +
    "applications:kitty.desktop");

panel.addWidget("org.kde.plasma.panelspacer");

// System tray: only the network applet stays visible; the rest lives in Quick Settings.
//  * shownItems  = always in the tray itself (plasma-workspace applets/systemtray/main.xml, key "shownItems")
//  * hiddenItems = forced behind the tray arrow, never in the bar (key "hiddenItems"; effect in systemtraymodel.cpp
//                  BaseModel::calculateEffectiveStatus)
//  * knownItems  = plugins the tray has "seen"; a default-enabled plugin that is NOT known gets added to extraItems on
//                  first start (plasmoidregistry.cpp registerPlugin). Listing volume, battery, brightness and bluetooth
//                  here without enabling them means the tray never loads those four: Quick Settings replaces them. KDE Connect is
//                  listed for another reason, see below.
//  * extraItems  = plugins the tray loads. Notifications must stay loaded (it draws the notification popups), and the
//                  network applet is the one visible item.
var tray = panel.addWidget("org.kde.plasma.systemtray");
tray.currentConfigGroup = ["General"];
tray.writeConfig("knownItems",
    "org.kde.plasma.volume," +
    "org.kde.plasma.battery," +
    "org.kde.plasma.brightness," +
    "org.kde.plasma.bluetooth," +
    "org.kde.kdeconnect");   // its applet starts the KDE Connect service, which listens on the network
tray.writeConfig("extraItems",
    "org.kde.plasma.networkmanagement," +
    "org.kde.plasma.notifications");
tray.writeConfig("shownItems", "org.kde.plasma.networkmanagement");
// Everything else that registers later (clipboard, removable devices, media controller, keyboard layout, screen layout,
// vaults ...) stays behind the tray arrow.
tray.writeConfig("hiddenItems",
    "org.kde.plasma.notifications," +
    "org.kde.plasma.mediacontroller," +
    "org.kde.plasma.clipboard," +
    "org.kde.plasma.devicenotifier," +
    "org.kde.plasma.keyboardlayout," +
    "org.kde.plasma.manage-inputmethod," +
    "org.kde.plasma.cameraindicator," +
    "org.kde.plasma.keyboardindicator," +
    "org.kde.plasma.vault," +
    "org.kde.plasma.printmanager," +
    "org.kde.kscreen," +
    "org.kde.kdeconnect");

var clock = panel.addWidget("org.kde.plasma.digitalclock");
clock.currentConfigGroup = ["Appearance"];
clock.writeConfig("showDate", false);   // time only: the date took three lines in the narrow bar; it is in the tooltip and the calendar

// Menu button LAST = bottom-left corner: our logo as white outlines, no text label.
var menu = panel.addWidget("org.kde.plasma.kickoff");
menu.currentConfigGroup = ["General"];
menu.writeConfig("icon", "puzzleos-menu");
menu.writeConfig("menuLabel", "");

// Wallpaper: PuzzleOS Facets (/usr/share/wallpapers/PuzzleOS-Facets).
var desktopsArray = desktopsForActivity(currentActivity());
for (var j = 0; j < desktopsArray.length; j++) {
    var d = desktopsArray[j];
    d.wallpaperPlugin = "org.kde.image";
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", "file:///usr/share/wallpapers/PuzzleOS-Facets");
}
