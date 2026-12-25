#!/usr/bin/python3
"""Plays ostree, rpm-ostree, grub2-editenv, mount, systemctl, loginctl, kscreen-doctor, nmcli, dbus-send and notify-send
for test_unstick.py. What it answers is in $UNSTICK_ROOT/fake.json, every call is logged in calls.log."""
import json
import os
import sys

root = os.environ["UNSTICK_ROOT"]
name, args = os.path.basename(sys.argv[0]), sys.argv[1:]
with open(root + "/fake.json") as f:
    st = json.load(f)
with open(root + "/calls.log", "a") as f:
    f.write(json.dumps([name] + args) + "\n")


def save():
    with open(root + "/fake.json", "w") as f:
        json.dump(st, f)


deps = st["deps"]
if name == "ostree":
    if args[:2] == ["admin", "status"]:
        print(json.dumps({"deployments": [dict(d, index=i, stateroot="default", serial=0) for i, d in enumerate(deps)]}))
    elif args[:2] == ["admin", "set-default"]:
        if st.get("set_default_fails"):
            sys.exit("error: no")
        deps.insert(0, deps.pop(int(args[2])))
        save()
    elif args[0] == "show":
        d = next(x for x in deps if x["checksum"] == args[-1])
        if args[2].endswith("manifest-digest"):
            print("'sha256:%s'" % d["checksum"])
        elif args[2].endswith("image-config"):
            text = '{"config":{"Labels":{"org.opencontainers.image.version":"%s"}}}' % d["version"]
            # as ostree prints it when the value holds an apostrophe
            print('"%s"' % text.replace('"', '\\"') if d.get("quoted") else "'%s'" % text)
        else:
            print("commit %s\nDate:  %s +0000" % (d["checksum"], d["date"]))
    else:
        sys.exit(1)
elif name == "rpm-ostree" and args == ["cleanup", "--pending"]:
    st["deps"] = [d for d in deps if not d.get("staged")]
    save()
elif name == "grub2-editenv":
    env = root + "/boot/grub2/grubenv"
    cur = {}
    if os.path.exists(env):
        cur = dict(line.split("=", 1) for line in open(env).read().splitlines() if "=" in line)
    if args[1] == "list":
        print("".join("%s=%s\n" % kv for kv in cur.items()), end="")
    else:
        for a in args[2:]:
            if args[1] == "set":
                k, v = a.split("=", 1)
                cur[k] = v
            else:
                cur.pop(a, None)
        open(env, "w").write("".join("%s=%s\n" % kv for kv in cur.items()))
elif name == "systemctl":
    if args[-1] == "get-default":
        print(st.get("target", "graphical.target"))
    elif "is-active" in args:
        sys.exit(0 if args[-1] in st.get("active", []) else 3)
    elif "stop" in args and st.get("stop_fails"):
        sys.exit(1)
elif name == "loginctl":
    if args[0] == "list-sessions":
        print(json.dumps(st.get("sessions", [])))
    else:
        print(st.get("session_mono", 0))
elif name == "kscreen-doctor":
    sys.exit(st.get("kscreen_rc", 0))
