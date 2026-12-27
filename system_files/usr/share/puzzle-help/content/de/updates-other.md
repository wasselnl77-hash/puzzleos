# Updates und zurückgehen

PuzzleOS aktualisiert das ganze System auf einmal. Ein System aus Teilen wird nach deinem Rezept neu gebaut, und zwar
dann, wenn du es sagst. Öffne „Updates“ im Menü: Dort siehst du, was es für das System und deine Apps Neues gibt. Die
neue Version startet beim nächsten Neustart.

Gibt es etwas Neues, bekommst du einen Hinweis. Auch Sicherheitsupdates warten auf dich, also lass sie nicht monatelang
liegen. Im Terminal heißt das `puzzle updates` und `puzzle updates install`.

## Wenn ein Update nicht gut läuft

Du kannst immer zur vorherigen Version zurück:

- **Über das Bootmenü:** Starte neu und wähle in dem Menü, das beim Hochfahren erscheint, den älteren Eintrag.
  Kommt kein Menü, halt direkt nach dem Einschalten F4 gedrückt (bei vielen Laptops Fn+F4).
- **Über das Terminal:** `sudo pzback`, dann neu starten.

Beides holt das System so zurück, wie es war. Deine Dateien und Apps bleiben, wie sie sind.
