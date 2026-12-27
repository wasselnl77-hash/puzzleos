# DAV, the music bars

DAV (desktop audio visualizer) is nine small bars in the panel that move with your music. It is off until you switch it
on. New in 0.7, only on the Plasma desktop of PuzzleOS Base.

## Switch it on and off

Open **Welcome** from the menu, go to **Fine-tuning**, and choose **On** or **Off** next to **Music bars**. The bars
appear next to the network icon. They lie flat when nothing plays. In a terminal:

```
puzzle-look set dav on
puzzle-look set dav off
```

## Choose what it follows

Click the bars:

| Choice | What moves the bars |
|---|---|
| **My music (automatic)** | the music player that plays; if there is none, the browser; then other apps. Calls (Discord, Zoom, Teams) and notifications are left out. |
| **Everything** | all sound of the computer |
| the name of an app | only this app. An app is in the list while it has sound open. |

Automatic knows music players by name: Plouk, Spotify, Elisa, Strawberry, Rhythmbox, Tidal, Deezer, VLC, mpv,
Audacious, and names with "music". A song in a browser counts as the browser.

## What it costs

Measured on an HP laptop with a Ryzen 5 7520U (four cores): about 9 percent of one core while the bars move, about
nothing while it is quiet or while a full-screen window covers the panel. The program is 0.5 MB and part of the system,
also when it is off; then it does not run.

## What it hears

DAV listens to the sound that apps play, not to the microphone. It keeps the last tenth of a second in memory to work
out the bars, saves nothing, and sends nothing to the internet. The widget and its helper (`/usr/libexec/puzzle-dav`)
talk over a connection inside this computer. It needs a key that only your account can read
(`$XDG_RUNTIME_DIR/puzzle-dav`), so other users and websites cannot ask it what you play. The helper ends by itself
about half a minute after the bars are gone.

## What was tested

- A test sound under the name of a music player, the panel on the left and at the bottom, on, off and undo, English and
  German: in a virtual machine.
- An earlier version with Plouk: on the HP laptop.
- Not tested: Spotify, two users at the same time on a real computer (only the helper, with a made-up sound system).

If the bars stay flat although you hear music, click them and choose **Everything**. If they move then, the app has a
name that automatic leaves out; choose the app in the list.
