# pzinstall-I0130(7): bootc install failed

## MEANING

`bootc install to-filesystem` exited with an error. The last lines of its output are in the note.

## STEP

`pzdd`.

## RATIONALE

pzdd does not guess what a failed install left behind.

## STATE

The program reads: exit status of podman run ... bootc install to-filesystem.

The command is `podman run --rm --privileged --pid=host --net=host --security-opt label=disable -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v TARGET:/target localhost/puzzleos-custom:current bootc install to-filesystem --target-transport containers-storage --target-imgref localhost/puzzleos-custom:current --enforce-container-sigpolicy --skip-finalize --root-mount-spec UUID=... /target`.

## RESOLUTION

Read the output in /var/log/puzzle-install.log. Wipe and mount the target again before the next `pzdd`.

## VERIFICATION

The log ends with exit 0 after the next run.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
