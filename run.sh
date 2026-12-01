#!/usr/bin/env bash
# Run straight from this folder (uses the installer's venv if present).
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$HERE${PYTHONPATH:+:$PYTHONPATH}"
if [ -x "$HERE/venv/bin/python" ]; then
  exec "$HERE/venv/bin/python" -m usb_hid_inspector "$@"
fi
exec python3 -m usb_hid_inspector "$@"
