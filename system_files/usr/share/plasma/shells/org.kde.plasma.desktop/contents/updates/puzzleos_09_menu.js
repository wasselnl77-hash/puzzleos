// PuzzleOS 0.9, once per account: the outline menu icon and the wider bar, only where the old defaults are untouched.
panels().forEach(function (p) {
    p.widgets("org.kde.plasma.kickoff").forEach(function (w) {
        w.currentConfigGroup = ["General"];
        if (w.readConfig("icon") !== "puzzleos-logo") {
            return;
        }
        w.writeConfig("icon", "puzzleos-menu");
        if (p.location === "left" && p.height === 48) {
            p.height = 56;
        }
    });
});
