#!/bin/bash
# Test keep-awake and the Quick Settings tile's backend in a running Plasma session (on the host, not in a box). Uses a
# runtime copy of the service; nothing is installed. Turn your own inhibitors off first.
set -u
R=$(cd "$(dirname "$0")/../.." && pwd); T=$(mktemp -d); U=$XDG_RUNTIME_DIR/systemd/user; mkdir -p "$U"
trap 'systemctl --user stop puzzleos-keep-awake 2> /dev/null; rm -rf "$U/puzzleos-keep-awake.service" "$T"; systemctl --user daemon-reload' EXIT
export PYTHONDONTWRITEBYTECODE=1
sed "s|/usr/bin/keep-awake|$R/system_files/usr/bin/keep-awake|" $R/system_files/usr/lib/systemd/user/puzzleos-keep-awake.service > $U/puzzleos-keep-awake.service; systemctl --user daemon-reload
K=$R/system_files/usr/bin/keep-awake; lid() { kreadconfig6 --file powerdevilrc --group AC --group SuspendAndShutdown --key LidAction; }
L0="$(lid)"; f=0; t() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: '$2' != '$3'"; f=1; fi; }
n() { systemd-inhibit --list --no-pager | grep -c "Keep awake"; }
t "starts off" "$($K status)" off
$K on; t "on" "$($K status)" on; t "one sleep lock" "$(n)" 1; t "lid ignored" "$(lid)" 0
$K on; t "on twice stays on" "$($K status)$(n)" on1
$K off; t "off" "$($K status)" off; t "lock gone" "$(n)" 0; t "lid setting back" "$(lid)" "$L0"
$K; t "toggle on" "$($K status)" on
systemctl --user kill -s KILL puzzleos-keep-awake.service; sleep 2; t "killed: off" "$($K status)" off; t "killed: lock gone" "$(n)" 0; t "killed: lid setting back" "$(lid)" "$L0"
cat > "$T/ka.py" <<'P'
import sys,subprocess
from PyQt6.QtGui import QGuiApplication; from PyQt6.QtQml import QQmlApplicationEngine,QQmlComponent; from PyQt6.QtCore import QUrl,QTimer
a=QGuiApplication(sys.argv); e=QQmlApplicationEngine(); c=QQmlComponent(e,QUrl.fromLocalFile(sys.argv[1]))
o=c.create()
if not o: print([x.toString() for x in c.errors()]); sys.exit(1)
R=[]
def rd(): R.append(bool(o.property('on')))
QTimer.singleShot(500,lambda:(rd(),o.metaObject(),e.globalObject().setProperty('b',e.newQObject(o)),print('set',e.evaluate('b.set(true)').toString())))
QTimer.singleShot(3000,lambda:(rd(),print('service',subprocess.run(['systemctl','--user','is-active','puzzleos-keep-awake.service'],capture_output=True,text=True).stdout.strip()),e.evaluate('b.set(false)')))
QTimer.singleShot(5500,lambda:(rd(),a.quit())); a.exec(); print('tile states',R); sys.exit(R!=[False,True,False])
P
QT_QPA_PLATFORM=offscreen timeout 30 python3 $T/ka.py $R/system_files/usr/share/plasma/plasmoids/org.puzzleos.quicksettings/contents/ui/backends/KeepAwakeBackend.qml && echo "ok   tile switches it" || f=1
[ $f = 0 ] && echo "keep-awake tests: PASS" || echo "keep-awake tests: FAILED"; exit $f
