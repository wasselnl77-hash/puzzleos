# Apps installieren

Hat dein Desktop einen App-Store (bei GNOME heißt er **Software**), such dort nach einer App und klick auf
„Installieren“.

Hat er keinen, öffne ein Terminal und tippe `flpkg install NAME`, zum Beispiel `flpkg install vlc`. flpkg ist der „eine
Befehl für alle Programme“ von PuzzleOS: Zuerst sucht er bei **Flathub**, einer großen Sammlung von Apps für jedes
Linux. Ist das Programm dort nicht, kann er es von Ubuntu, Arch oder Fedora holen. Die laufen in einem kleinen
Container, den flpkg nach einer Rückfrage für dich einrichtet (vorher sagt er, wie viel er herunterlädt). Dein System
bleibt dabei unberührt. `flpkg search NAME` sucht ein Programm, `flpkg list` zeigt, was du installiert hast,
`flpkg remove NAME` entfernt es wieder und `flpkg upgrade` bringt alles auf den neuesten Stand. `flpkg help` zeigt alle
Befehle.

Sagt flpkg, dass ihm etwas fehlt, nimm das passende Teil dazu und starte danach neu:

`sudo pzadd flpkg`, dann `sudo pzmk`, dann `sudo pzsw`
