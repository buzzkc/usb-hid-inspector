#!/usr/bin/env bash
# Removes the command, udev rule, shortcuts and autostart. Your recorded device files are kept.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rm -f "$HOME/.local/bin/usb-hid-inspector" "$HOME/.local/share/applications/usb-hid-inspector.desktop"
if grep -qs 'usb-hid-inspector autostart' "$HOME/.bashrc"; then
  python3 - "$HOME/.bashrc" <<'EOF'
import re, sys
p = sys.argv[1]
s = open(p).read()
s = re.sub(r"\n# usb-hid-inspector autostart.*?\nfi\n", "\n", s, flags=re.S)
open(p, "w").write(s)
EOF
fi
sudo rm -f /etc/udev/rules.d/70-usb-hid-inspector.rules && sudo udevadm control --reload-rules
rm -rf "$HERE/venv"
echo "Removed. Device files in ~/usb-hid-inspector-data were kept."
echo "(Group memberships plugdev/input were left as they are.)"
