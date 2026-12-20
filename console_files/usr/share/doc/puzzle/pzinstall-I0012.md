# pzinstall-I0012(7): association failed

## MEANING

NetworkManager did not bring the connection up. Usually the passphrase is wrong.

## STEP

`wlctl`.

## RATIONALE

The connection file is removed again, so a wrong passphrase leaves nothing behind.

## STATE

The program reads: nmcli connection up.

## RESOLUTION

Run `wlctl assoc DEVICE SSID` again.

## VERIFICATION

`ping -c 3 ghcr.io` answers.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
