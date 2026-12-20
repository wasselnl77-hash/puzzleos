# pzinstall-I0010(7): no wireless device

## MEANING

`wlctl` found no Wi-Fi device, or NetworkManager did not accept the device name.

## STEP

`wlctl`.

## RATIONALE

No device, no scan. The console ships firmware for common cards only.

## STATE

The program reads: nmcli -t -f DEVICE,TYPE device.

## RESOLUTION

Check that the card is supported (`dmesg`, `ip link`). A cable needs no Wi-Fi.

## VERIFICATION

`nmcli device` lists a device of type wifi.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
