#!/usr/bin/env bash
# USB HID Inspector installer - run as your normal user (it asks for sudo when needed).
#
#   ./install.sh               install / update
#   ./install.sh --autostart   also start the inspector automatically on console login (tty1)
#   ./install.sh --desktop     also add a menu shortcut for desktop systems
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$HERE/venv"
BIN="$HOME/.local/bin"
RULE=/etc/udev/rules.d/70-usb-hid-inspector.rules
AUTOSTART=0
DESKTOP=0
for a in "$@"; do
  case "$a" in
    --autostart) AUTOSTART=1 ;;
    --desktop) DESKTOP=1 ;;
    -h|--help) sed -n 2,7p "$0"; exit 0 ;;
    *) echo "Unknown option: $a"; exit 1 ;;
  esac
done

say()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33mWARNING: %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31mERROR: %s\033[0m\n' "$*"; exit 1; }

[ "$(uname -s)" = "Linux" ] || die "This tool needs Linux."
[ "$(id -u)" -ne 0 ] || die "Run this as your normal user, not with sudo (it will ask for sudo itself)."
[ -d /sys/bus/usb ] || warn "/sys/bus/usb not found - is this a VM/container without USB?"

say "Checking system packages"
if command -v apt-get >/dev/null 2>&1; then
  need=()
  command -v python3 >/dev/null 2>&1 || need+=(python3)
  python3 -c 'import venv, ensurepip' >/dev/null 2>&1 || need+=(python3-venv)
  ldconfig -p 2>/dev/null | grep -q 'libudev.so.1' || need+=(libudev1)
  if [ ${#need[@]} -gt 0 ]; then
    echo "Installing: ${need[*]}"
    sudo apt-get update -qq
    sudo apt-get install -y "${need[@]}"
  fi
else
  warn "apt-get not found. Make sure python3 (3.9+), the python3 venv module and libudev are installed."
fi

python3 - <<'EOF' || die "Python 3.9 or newer is required."
import sys
sys.exit(0 if sys.version_info >= (3, 9) else 1)
EOF
echo "Python $(python3 -c 'import platform; print(platform.python_version())') OK"

say "Creating Python environment in $VENV"
python3 -m venv "$VENV"
if ls "$HERE"/wheels/*.whl >/dev/null 2>&1; then
  "$VENV/bin/pip" install -q --no-index --find-links "$HERE/wheels" -r "$HERE/requirements.txt" \
    || "$VENV/bin/pip" install -q -r "$HERE/requirements.txt"
else
  "$VENV/bin/pip" install -q -r "$HERE/requirements.txt"
fi
"$VENV/bin/python" -c 'import rich, pyudev' || die "Python packages failed to install."

say "Setting device permissions (udev rule + groups)"
sudo mkdir -p /etc/udev/rules.d
sudo tee "$RULE" >/dev/null <<'EOF'
# USB HID Inspector: let members of 'plugdev' (and the logged-in console user) read raw HID devices.
KERNEL=="hidraw*", SUBSYSTEM=="hidraw", MODE="0660", GROUP="plugdev", TAG+="uaccess"
EOF
getent group plugdev >/dev/null || sudo groupadd --system plugdev
getent group input   >/dev/null || sudo groupadd --system input
NEWGROUPS=0
for g in plugdev input; do
  if ! id -nG "$USER" | tr ' ' '\n' | grep -qx "$g"; then
    sudo usermod -aG "$g" "$USER"; NEWGROUPS=1
  fi
done
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=hidraw || true

say "Installing the 'usb-hid-inspector' command"
mkdir -p "$BIN"
cat > "$BIN/usb-hid-inspector" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$HERE\${PYTHONPATH:+:\$PYTHONPATH}"
exec "$VENV/bin/python" -m usb_hid_inspector "\$@"
EOF
chmod +x "$BIN/usb-hid-inspector" "$HERE/run.sh" "$HERE/uninstall.sh" 2>/dev/null || true
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) grep -qs 'HOME/.local/bin' "$HOME/.profile" || \
       printf '\n# added by usb-hid-inspector\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$HOME/.profile"
     echo "Added ~/.local/bin to PATH in ~/.profile" ;;
esac

if [ "$DESKTOP" = 1 ]; then
  say "Adding desktop menu shortcut"
  mkdir -p "$HOME/.local/share/applications"
  cat > "$HOME/.local/share/applications/usb-hid-inspector.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=USB HID Inspector
Comment=Capture and monitor USB HID devices
Exec=$BIN/usb-hid-inspector
Terminal=true
Categories=Utility;Development;
EOF
fi

if [ "$AUTOSTART" = 1 ]; then
  say "Enabling autostart on console login (tty1)"
  if ! grep -qs 'usb-hid-inspector autostart' "$HOME/.bashrc"; then
    cat >> "$HOME/.bashrc" <<EOF

# usb-hid-inspector autostart (remove these lines or run uninstall.sh to disable)
if [ "\$(tty)" = "/dev/tty1" ] && [ -z "\${USBHI_STARTED:-}" ]; then
  export USBHI_STARTED=1; "$BIN/usb-hid-inspector"
fi
EOF
  fi
  echo "Tip: enable console auto-login (Raspberry Pi: sudo raspi-config > System > Boot / Auto Login)."
fi

say "Done"
echo "Data will be stored in: ~/usb-hid-inspector-data"
if [ "$NEWGROUPS" = 1 ]; then
  printf '\033[1;33mYou were added to the plugdev/input groups: LOG OUT AND BACK IN (or reboot) once before first use.\033[0m\n'
fi
echo "Start it with:  usb-hid-inspector      (or ./run.sh from this folder)"
echo "Help:           usb-hid-inspector --help"
