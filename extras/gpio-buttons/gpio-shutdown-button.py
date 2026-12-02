#!/usr/bin/env python3
"""Shut the Raspberry Pi down when a button is held for HOLD seconds.

Runs as a systemd service (usb-hid-shutdown-button.service), installed by
setup-gpio-buttons.sh. Button wired between the GPIO pin and GND; the internal
pull-up is used, so no resistor is needed.
"""
import os
import signal
import subprocess
import syslog

from gpiozero import Button

PIN = int(os.environ.get("SHUTDOWN_GPIO", "26"))
HOLD = float(os.environ.get("SHUTDOWN_HOLD_SECONDS", "3"))


def shutdown():
    syslog.syslog(f"shutdown button on GPIO{PIN} held {HOLD:g}s - powering off")
    try:
        with open("/dev/tty1", "w") as tty:
            tty.write("\n\n*** Shutdown button held - powering off. Wait for the green LED to stop "
                      "flashing before removing power. ***\n")
    except OSError:
        pass
    subprocess.run(["systemctl", "poweroff"], check=False)


button = Button(PIN, pull_up=True, hold_time=HOLD)
button.when_held = shutdown
syslog.syslog(f"shutdown button ready on GPIO{PIN} (hold {HOLD:g}s)")
signal.pause()
