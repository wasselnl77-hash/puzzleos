// MPRIS. Module: org.kde.plasma.private.mpris (plasma-workspace 6.8.4, libkmpris: Mpris2Model.currentPlayer,
// PlaybackStatus, PlayerContainer track/artist/artUrl/canGoNext/Play()/Pause()/Next()/Previous()).
import QtQuick
import org.kde.plasma.private.mpris as Mpris

Item {
    id: root
    visible: false

    Mpris.Mpris2Model { id: model }

    readonly property var player: model.currentPlayer
    readonly property bool available: !!player && player.playbackStatus > Mpris.PlaybackStatus.Stopped
    readonly property bool playing: !!player && player.playbackStatus === Mpris.PlaybackStatus.Playing
    readonly property string track: player ? player.track : ""
    readonly property string artist: player ? player.artist : ""
    readonly property string identity: player ? player.identity : ""
    readonly property string artUrl: player ? player.artUrl : ""
    readonly property bool canNext: !!player && player.canGoNext
    readonly property bool canPrevious: !!player && player.canGoPrevious
    function playPause() { if (player) { playing ? player.Pause() : player.Play() } }
    function next() { if (player) player.Next() }
    function previous() { if (player) player.Previous() }
}
