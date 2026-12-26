# Apps installieren

Öffne **Discover** in der Leiste. Das ist der Softwareladen von PuzzleOS: Such nach einer App und klick auf
„Installieren“.

Die meisten Apps kommen von **Flathub**, einer großen Sammlung von Apps für jedes Linux. Sie werden neben das
System installiert, nicht hinein. Deshalb machen sie nie ein Update kaputt.

Um eine App wieder loszuwerden, öffne Discover, geh zu „Installiert“ und klick auf „Entfernen“.

**Firefox** (Internet), **Okular** (PDF), **Gwenview** (Bilder) und **Mission Center** (Prozessor, Arbeitsspeicher
und Laufwerke) werden beim ersten Start mit Internet heruntergeladen. Gib ihnen ein paar Minuten.

## Etwas, das Discover nicht hat

Öffne das Terminal (kitty) und tippe `flpkg install NAME`, zum Beispiel `flpkg install vlc`. flpkg ist der „eine
Befehl für alle Programme“ von PuzzleOS: Zuerst sucht er bei Flathub. Ist das Programm dort nicht, kann er es von
Ubuntu, Arch oder Fedora holen. Die laufen in einem kleinen Container, den flpkg nach einer Rückfrage für dich
einrichtet (vorher sagt er, wie viel er herunterlädt). Dein System bleibt dabei unberührt. Programme aus einem
Container stehen im Menü wie jede andere App. `flpkg list` zeigt, was du installiert hast, `flpkg remove NAME`
entfernt es wieder und `flpkg upgrade` bringt alles auf den neuesten Stand. `flpkg help` zeigt alle Befehle.
