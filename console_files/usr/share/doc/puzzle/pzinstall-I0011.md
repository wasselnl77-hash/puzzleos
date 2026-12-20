# pzinstall-I0011(7): network not in the scan results

## MEANING

The network named in `wlctl assoc` is not in the last scan.

## STEP

`wlctl`.

## RATIONALE

A passphrase is only asked for a network that exists, so nothing is stored for a typing error.

## STATE

The program reads: nmcli -t -f SSID,SIGNAL,SECURITY device wifi list.

## RESOLUTION

Run `wlctl scan DEVICE`, then `wlctl ls DEVICE`, and type the name as listed.

## VERIFICATION

`wlctl ls DEVICE` shows the name.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
