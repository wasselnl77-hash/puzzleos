// PuzzleOS Base default desktop (runs once for a new user).
// One panel at the bottom: [logo + "Menu"] [pinned apps / open windows] ... [tray] [clock]

var panel = new Panel;
panel.location = "bottom";
panel.height = 44;                 // pixels
if (panel.floating !== undefined) {
    panel.floating = false;        // attached to the screen edge, not floating
}

// Menu button: our logo plus the text "Menu".
var menu = panel.addWidget("org.kde.plasma.kickoff");
menu.currentConfigGroup = ["General"];
menu.writeConfig("icon", "puzzleos-logo");
menu.writeConfig("menuLabel", "Menu");

// Task bar with pinned apps: Help Center, Discover, Mission Center, kitty.
var tasks = panel.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
tasks.writeConfig("launchers",
    "applications:puzzle-help.desktop," +
    "applications:org.kde.discover.desktop," +
    "applications:io.missioncenter.MissionCenter.desktop," +
    "applications:kitty.desktop");

// Right side: system tray, then the clock with the date below the time.
panel.addWidget("org.kde.plasma.systemtray");
var clock = panel.addWidget("org.kde.plasma.digitalclock");
clock.currentConfigGroup = ["Appearance"];
clock.writeConfig("showDate", true);
clock.writeConfig("dateDisplayFormat", "BelowTime");

// Wallpaper: PuzzleOS Hills (/usr/share/wallpapers/PuzzleOS-Hills).
var desktopsArray = desktopsForActivity(currentActivity());
for (var j = 0; j < desktopsArray.length; j++) {
    var d = desktopsArray[j];
    d.wallpaperPlugin = "org.kde.image";
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", "file:///usr/share/wallpapers/PuzzleOS-Hills");
}
