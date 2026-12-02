#!/usr/bin/env bash
# GPIO buttons for USB HID Inspector on a Raspberry Pi.
#
#   sudo ./setup-gpio-buttons.sh            install (then reboot)
#   sudo ./setup-gpio-buttons.sh --remove   uninstall (then reboot)
#
# Default wiring (each button between the GPIO pin and a GND pin; no resistors needed):
#   Enter     GPIO5   physical pin 29   (GND pin 30)
#   s         GPIO6   physical pin 31   (GND pin 30 or 34)
#   m         GPIO13  physical pin 33   (GND pin 34)
#   Shutdown  GPIO26  physical pin 37   (GND pin 39)   hold 3 s
#
# Enter/s/m become real keyboard keys (kernel "gpio-key" overlay), so they work in the
# inspector exactly like pressing the keys on a keyboard. Change the numbers below to
# use other pins (BCM GPIO numbers, not physical pin numbers).
set -euo pipefail

GPIO_ENTER=5
GPIO_S=6
GPIO_M=13
GPIO_SHUTDOWN=26
HOLD_SECONDS=3

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BEGIN="# >>> usb-hid-inspector gpio buttons >>>"
END="# <<< usb-hid-inspector gpio buttons <<<"
UNIT=/etc/systemd/system/usb-hid-shutdown-button.service
SCRIPT=/usr/local/bin/usb-hid-shutdown-button.py

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo: sudo $0 $*"; exit 1; }
if [ -f /boot/firmware/config.txt ]; then CFG=/boot/firmware/config.txt
elif [ -f /boot/config.txt ]; then CFG=/boot/config.txt
else echo "config.txt not found - is this Raspberry Pi OS?"; exit 1; fi

remove_block() {
  if grep -qF "$BEGIN" "$CFG"; then
    cp "$CFG" "$CFG.bak-usbhi"
    sed -i "/^$BEGIN\$/,/^$END\$/d" "$CFG"
  fi
}

if [ "${1:-}" = "--remove" ]; then
  remove_block
  systemctl disable --now usb-hid-shutdown-button.service 2>/dev/null || true
  rm -f "$UNIT" "$SCRIPT"
  systemctl daemon-reload
  echo "Removed. Reboot to free the GPIO pins: sudo reboot"
  exit 0
fi

for g in "$GPIO_ENTER" "$GPIO_S" "$GPIO_M" "$GPIO_SHUTDOWN"; do
  if grep -v '^\s*#' "$CFG" | grep -v -e "usb-hid-inspector" -e "label=usbhi-" | grep -Eq "(gpio|gpio_pin|gpiopin)=$g([^0-9]|\$)"; then
    echo "WARNING: GPIO$g already appears in $CFG - check it isn't used by something else."
  fi
done

echo "==> Adding key buttons to $CFG (backup: $CFG.bak-usbhi)"
remove_block
cp "$CFG" "$CFG.bak-usbhi"
cat >> "$CFG" <<CFGEOF
$BEGIN
[all]
dtoverlay=gpio-key,gpio=$GPIO_ENTER,active_low=1,gpio_pull=up,label=usbhi-enter,keycode=28
dtoverlay=gpio-key,gpio=$GPIO_S,active_low=1,gpio_pull=up,label=usbhi-skip,keycode=31
dtoverlay=gpio-key,gpio=$GPIO_M,active_low=1,gpio_pull=up,label=usbhi-monitor,keycode=50
$END
CFGEOF

echo "==> Installing the hold-to-shutdown service (GPIO$GPIO_SHUTDOWN, ${HOLD_SECONDS}s)"
apt-get install -y -qq python3-gpiozero python3-lgpio >/dev/null
install -m 0755 "$HERE/gpio-shutdown-button.py" "$SCRIPT"
cat > "$UNIT" <<UNITEOF
[Unit]
Description=USB HID Inspector shutdown button (hold GPIO$GPIO_SHUTDOWN for ${HOLD_SECONDS}s)
After=multi-user.target

[Service]
Environment=SHUTDOWN_GPIO=$GPIO_SHUTDOWN
Environment=SHUTDOWN_HOLD_SECONDS=$HOLD_SECONDS
ExecStart=/usr/bin/python3 $SCRIPT
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
UNITEOF
systemctl daemon-reload
systemctl enable --now usb-hid-shutdown-button.service
sleep 1
systemctl --no-pager --lines=0 status usb-hid-shutdown-button.service || true

echo
echo "Done. Reboot to activate the Enter/s/m buttons:  sudo reboot"
echo "The shutdown button already works (hold ${HOLD_SECONDS}s)."
