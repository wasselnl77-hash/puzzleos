// PuzzleOS Base default desktop (runs once for a new user).
// One panel on the LEFT edge, top to bottom:
//   [pinned apps / open windows] ... (spacer) ... [tray] [clock] [menu button = logo, bottom-left corner]

var panel = new Panel;
panel.location = "left";
panel.height = 48;                 // thickness in pixels (for a vertical panel "height" is the width)
if (panel.floating !== undefined) {
    panel.floating = false;        // attached to the screen edge, not floating
}
if (panel.opacity !== undefined) {
    panel.opacity = "opaque";      // solid panel: "adaptive" | "opaque" | "translucent"
}

// Task bar with pinned apps: Help Center, Discover, Mission Center, kitty.
var tasks = panel.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
tasks.writeConfig("launchers",
    "applications:puzzle-help.desktop," +
    "applications:org.kde.discover.desktop," +
    "applications:io.missioncenter.MissionCenter.desktop," +
    "applications:kitty.desktop");

// Spacer: pushes everything after it to the bottom of the panel.
panel.addWidget("org.kde.plasma.panelspacer");

// System tray, then the clock (time with the date below it; a 48 px panel shows the short date).
panel.addWidget("org.kde.plasma.systemtray");
var clock = panel.addWidget("org.kde.plasma.digitalclock");
clock.currentConfigGroup = ["Appearance"];
clock.writeConfig("showDate", false);   // time only: the date took three lines in the 48 px bar; it is in the tooltip and the calendar

// Menu button LAST = bottom-left corner: our logo, no text label.
var menu = panel.addWidget("org.kde.plasma.kickoff");
menu.currentConfigGroup = ["General"];
menu.writeConfig("icon", "puzzleos-logo");
menu.writeConfig("menuLabel", "");

// Wallpaper: PuzzleOS Facets (/usr/share/wallpapers/PuzzleOS-Facets).
var desktopsArray = desktopsForActivity(currentActivity());
for (var j = 0; j < desktopsArray.length; j++) {
    var d = desktopsArray[j];
    d.wallpaperPlugin = "org.kde.image";
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", "file:///usr/share/wallpapers/PuzzleOS-Facets");
}
