#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# setup_usb_gadget.sh — bring up the composite USB gadget the Mazda head unit
# expects from the nav box, using the Linux ConfigFS gadget framework.
#
# The head unit is the USB HOST; the Pi is the DEVICE (gadget). The box presents
# itself as a composite device with four functions:
#     * UVC   video   (480x272, the nav picture)   -> CarPlay frames go here
#     * HID          (touch digitizer + Commander knob)
#     * UAC   audio  (nav prompts / CarPlay audio)
#     * ACM   serial (the PRISM control channel, /dev/ttyGS0)
#
# Run on a Pi 4/5 with dwc2 in peripheral mode:
#     dtoverlay=dwc2   in /boot/config.txt, and `modules-load=dwc2` on cmdline.
#
# STATUS: scaffold. The ACM + skeleton come up as-is; the UVC/HID/UAC function
# descriptors (formats, report maps) must match what the HU accepts — the values
# below are the starting point from the firmware, to be confirmed on hardware.
# Nothing here involves the authentication key.
# ---------------------------------------------------------------------------
set -euo pipefail

G=/sys/kernel/config/usb_gadget/nb1
VID=0x1390      # TomTom         (identity the HU looks for)
PID=0x0006      # NB1 'Fuji' box
UDC=$(ls /sys/class/udc | head -n1)

modprobe libcomposite

# --- device ---------------------------------------------------------------
mkdir -p "$G"
echo "$VID" > "$G/idVendor"
echo "$PID" > "$G/idProduct"
mkdir -p "$G/strings/0x409"
echo "TomTom"      > "$G/strings/0x409/manufacturer"
echo "NB1"         > "$G/strings/0x409/product"
echo "nb1-carplay" > "$G/strings/0x409/serialnumber"

mkdir -p "$G/configs/c.1/strings/0x409"
echo "nb1 composite" > "$G/configs/c.1/strings/0x409/configuration"
echo 500 > "$G/configs/c.1/MaxPower"

# --- ACM (control channel / PRISM over SLIP) ------------------------------
mkdir -p "$G/functions/acm.usb0"
ln -sf "$G/functions/acm.usb0" "$G/configs/c.1/"

# --- UVC (nav video; CarPlay frames) --------------------------------------
# TODO: create functions/uvc.usb0 with a 480x272 (and 960x540) frame descriptor,
#       YUY2/RGBP, framerate the HU accepts. Confirm formats on hardware.
#
# --- HID (touch + knob) ---------------------------------------------------
# TODO: create functions/hid.usb0 with the digitizer + Commander report map.
#
# --- UAC (audio) ----------------------------------------------------------
# TODO: create functions/uac2.usb0 (or uac1) matching the HU's audio class.

# --- bind -----------------------------------------------------------------
echo "$UDC" > "$G/UDC"
echo "nb1 gadget bound to $UDC (ACM up; UVC/HID/UAC are scaffold TODOs)"
