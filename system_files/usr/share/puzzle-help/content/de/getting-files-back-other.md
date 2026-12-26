# Dateien zurückholen

Datei aus Versehen gelöscht? Etwas überschrieben, das du noch brauchst? **Put** hebt alte Versionen deiner Dateien
auf, damit du sie zurückholen kannst.

Ein System aus Teilen macht diese Schnappschüsse nur, wenn das Teil `put` dabei ist. `put list` im Terminal zeigt, was
es gibt. So nimmst du das Teil dazu: `sudo pzadd put`, dann `sudo pzmk`, dann `sudo pzsw`, dann neu starten.

Auf diesem Desktop benutzt du Put im Terminal (das Fenster dazu gehört zu PuzzleOS Base):

- `put back DATEI` holt eine ältere Version zurück. Sie erscheint **neben der jetzigen**, mit der Uhrzeit im Namen.
  Nichts wird überschrieben.
- `put undo` verschiebt diese Kopie wieder in den Papierkorb.
- `put deleted` zeigt gelöschte Dateien, `put changed yesterday`, was sich geändert hat.
- `put snap "vor dem Umzug"` hält einen Stand mit einem Namen fest.
- `put help` zeigt alle Befehle.

Put schützt vor Fehlern. Es ist **keine Sicherung**: Es liegt auf demselben Laufwerk, und wenn das kaputtgeht, ist auch
Put weg.
