# Updates und zurückgehen

PuzzleOS aktualisiert das ganze System auf einmal, und zwar von allein: Die neue Version wird im Hintergrund
heruntergeladen und startet, wenn du den Computer das nächste Mal neu startest. Auch die Apps aus Discover werden im
Hintergrund aktualisiert. Du musst nichts anklicken, und niemand zwingt dich zum Neustart.

Wenn du eine neue Version sofort willst, öffne das Terminal, tippe das hier und starte dann neu:

`sudo bootc upgrade`

## Wenn ein Update nicht gut läuft

Du kannst immer zur vorherigen Version zurück:

- **Über das Bootmenü:** Starte neu und wähle in dem Menü, das beim Hochfahren erscheint, den älteren Eintrag.
  Kommt kein Menü, drück direkt nach dem Einschalten ein paar Mal Esc.
- **Über das Terminal:** `sudo bootc rollback`, dann neu starten.

Beides holt das System so zurück, wie es war. Deine Dateien und Apps bleiben, wie sie sind.

## Ist das wirklich von uns?

Offizielle Versionen sind signiert, und dein System prüft die Signatur, bevor es eine neue Version annimmt. Ein
Update, das jemand anderes gebaut hat, wird abgelehnt.
