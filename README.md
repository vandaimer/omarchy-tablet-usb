# Tablet USB

Use an Android tablet as a second monitor for Omarchy over a USB data cable.
The bar button creates a virtual Hyprland display and opens it in AVNC through
an ADB reverse tunnel. You can move windows onto the tablet and keep using
your computer's keyboard and mouse.

![Illustration of an Omarchy laptop connected by USB to an Android tablet showing a second desktop](preview.png)

## Requirements

- Omarchy with Hyprland, shell plugins and Python 3.
- ADB on the computer, either on your PATH or in `~/Android/Sdk/platform-tools`.
- [AVNC](https://f-droid.org/packages/com.gaurav.avnc/) on Android.
- USB debugging enabled and the computer authorized on the tablet.

## Install

Run the command below and paste this repository's HTTPS clone URL when prompted.

```sh
omarchy plugin add --enable
```

Connect the unlocked tablet, click the tablet icon in the bar and select
the device. If WayVNC is missing, the plugin offers to install it on the
computer using pacman and asks for administrator authorization.

Click the icon again to disconnect, close the AVNC connection or unplug
the cable. The plugin stops its WayVNC process, removes its ADB tunnel
and removes the virtual display.

## Uninstall

Disconnect the tablet from the bar menu or unplug the USB cable. Wait for
the virtual display to close, then run the following command and confirm
the removal.

```sh
omarchy plugin remove tablet-usb
```

This removes the plugin from Omarchy. If you linked a development checkout,
Omarchy removes only the symlink and keeps the checkout. WayVNC, ADB and
AVNC remain installed.

## How it works

- Only authorized USB devices are offered. The plugin uses the selected
  ADB transport ID to keep other devices and emulators separate.
- The display uses the tablet's landscape aspect ratio, up to 1600 pixels
  wide. WayVNC is capped at 60 fps. Actual frame rate depends on the devices.
- The plugin disables remote input and automatic resizing. The AVNC
  connection is view-only.
- WayVNC listens on a temporary loopback port. ADB forwards that port over
  USB. No Wi-Fi, USB tethering or browser is required.
- The VNC session has no separate password. Use trusted devices and
  computers, since local processes may be able to reach the forwarded port.
- The bar tooltip supports English and Portuguese. The menus and
  notifications are in Portuguese.

## Troubleshooting

Run `adb devices -l` to check USB authorization. Session diagnostics are in
`$XDG_RUNTIME_DIR/tablet-usb.log` and `$XDG_RUNTIME_DIR/tablet-usb-wayvnc.log`.

## Development

```sh
python3 -B -m unittest -v
omarchy plugin validate "$PWD"
```

The tests simulate device selection, connection and cleanup. To check the
full display path, connect a real tablet and move a window to `TABLET-USB`.

## License

[MIT](LICENSE)
