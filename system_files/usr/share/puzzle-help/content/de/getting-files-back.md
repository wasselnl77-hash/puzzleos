# Dateien zurückholen

Datei aus Versehen gelöscht? Etwas überschrieben, das du noch brauchst? **Put** hebt alte Versionen deiner Dateien
auf, damit du sie zurückholen kannst.

PuzzleOS macht still jede Stunde einen Schnappschuss deines persönlichen Ordners, und einen vor jedem
System-Update. Dafür musst du nichts tun.

## Eine Datei zurückholen

1. Öffne **Put** aus dem Menü. (Oder klick in Dolphin mit der rechten Maustaste auf eine Datei und wähle
   **Frühere Versionen …**.)
2. **Zieh den Regler zurück** in die Vergangenheit. Der Ordner darunter zeigt deine Dateien, wie sie damals waren.
3. Such die Datei, **klick sie mit der rechten Maustaste an** und wähle **Zurückholen**.

Die alte Version erscheint **neben der jetzigen**, mit der Uhrzeit im Namen, zum Beispiel `Brief (Di 14:00).odt`.
Nichts wird überschrieben und nichts gelöscht. Willst du die Kopie doch nicht, verschiebt `put undo` im Terminal sie in den Papierkorb.

## Eine gelöschte Datei

Klick in Dolphin mit der rechten Maustaste auf den Ordner und wähle **Hier gelöschte Dateien zeigen**. Gelöschte
Dateien erscheinen blass; ein Doppelklick holt eine zurück. In Put selbst schaltest du dafür **Gelöschte zeigen** ein.

## Was hat sich geändert?

Ein Klick auf **Was ist anders?** zeigt, welche Dateien zwischen zwei Zeitpunkten neu, geändert oder gelöscht sind.

## Einen Stand für immer behalten

Alte Schnappschüsse werden mit der Zeit aufgeräumt: Die letzten 24 bleiben, danach einer pro Tag für eine Woche und
einer pro Woche für vier Wochen. Soll einer für immer bleiben, **klick mit der rechten Maustaste auf seine Stelle am
Regler** und wähle **Anheften**. Mit **Umbenennen …** im selben Menü gibst du ihm einen Namen, etwa „vor dem Umzug“.

## Einen großen Ordner ausnehmen

Spiele und virtuelle Festplatten können das Laufwerk füllen, weil die Schnappschüsse ihre alten Daten behalten.
`put skip ~/Spiele` im Terminal nimmt den Ordner aus. Danach gibt es für die Dateien darin **keinen Weg zurück** über Put.
Ältere Schnappschüsse enthalten die alten Dateien noch, bis sie gelöscht werden. `put skip --list` zeigt, was ausgenommen
ist, und `put unskip ~/Spiele` nimmt den Ordner wieder auf.

## Gut zu wissen

- Put schützt vor Fehlern. Es ist **keine Sicherung**: Es liegt auf demselben Laufwerk, und wenn das kaputtgeht, ist
  auch Put weg. Bewahre von allem Wichtigen zusätzlich eine Kopie auf einer externen Festplatte auf.
- Sagt Put, dass es auf deinem Computer nicht geht, ist mit deinen Dateien alles in Ordnung. Es braucht die
  persönlichen Ordner auf einem btrfs-Laufwerk, und so wird PuzzleOS normalerweise installiert.
- Im Terminal: `put list`, `put back DATEI`, `put undo`, `put changed yesterday`, `put deleted`, `put snap "Notiz"`.
  Mit `--json` dahinter ist die Ausgabe für Skripte.
