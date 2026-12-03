# USB HID Inspector

Plug in a USB device and this tool will:

1. **Show what was found right away**: name, vendor and product IDs (VID:PID), serial number, every interface (HID, storage, serial, network and so on), the driver bound to each, power use and polling rate.
2. **Read the HID report descriptor** for every HID interface and save it as an **Arduino-ready `.h` file**. Every byte gets a decoded comment, and the file includes report layouts, report IDs and lengths, the device's resting input report, and the feature-report (settings) values read from the device.
3. **Write a plain-English summary `.txt`** covering:
   - capabilities
   - number of buttons, axes, hats, keys, LEDs and media keys
   - declared value ranges and resting/default values
   - feature reports (settings)
   - anything non-default, such as extra configurations, alternate settings, composite interfaces, vendor-defined data, boot protocol or high power draw
4. **Walk you through testing it**. It tells you what to press or move (buttons, keys, sticks, hat, media keys, touch, "everything else") and shows live what it detects: a button grid filling in, axis bars with observed ranges, keys typed.
5. **Monitor the device for a while** (10 minutes by default). It flags:
   - activity with nobody touching it
   - report IDs the descriptor never declared
   - new interfaces or devices appearing behind a built-in hub
   - the device disconnecting and reconnecting itself
   - reappearing with a different identity or descriptor
   - feature/settings values changing on their own
   - keystrokes typed with nobody prompting it
6. **Remember the device.** The next time it's plugged in, the tool says *"KNOWN device, first seen …, seen N times"* and **only rewrites the files if new capabilities turn up**. Older versions are kept in `history/`.

### Screen example

![USB HID Inspector running on a Raspberry Pi 5" display, monitoring a 3Dconnexion SpaceMouse Pro](docs/screen-example.jpg)

*A 3Dconnexion SpaceMouse Pro in step 5 of 5 (long monitoring) on a Raspberry Pi with a 5" display. From top to bottom:*

- **Device panel:** the name, VID:PID, port and interface. It says this is a known device that has been seen 3 times, and that its input is blocked from the computer (press **g** to toggle).
- **Step panel:** the current test step, the time left and the keys you can press.
- **Live data:** the buttons pressed so far (15 of 15) and a bar for each of the six axes, with the range seen so far next to the declared range.
- **Findings:** time-stamped events. Here the device changed feature reports 9 and 10 by itself, which is worth looking at in the summary.

---

## What this tool is - and isn't

**It is** a hobbyist / maker tool for **understanding USB HID devices you own**: reading and decoding their report descriptors, documenting their buttons, axes and settings, and producing a starting point for your own Arduino or microcontroller projects. The monitoring features exist to show how a device *really* behaves over time (e.g. a controller that changes mode, a device that reconnects, values that drift), so the generated files are complete and accurate.

**It is not:**

- **A security product or malware analysis tool.** It is not intended or designed for analyzing hostile, malicious or untrusted USB devices. Its input blocking and monitoring are best-effort conveniences, not a protective barrier. **Do not plug in a device you believe is malicious** on the assumption that this tool will keep your computer safe. That kind of work needs dedicated, isolated hardware, a hardware USB analyzer and proper security expertise.
- **An operating-system emulator.** It cannot pretend to be Windows, macOS or anything else. The device is always set up ("enumerated") by the Linux kernel, so any behavior a device shows only on another operating system will not be seen.
- **A complete USB analyzer.** It reads what Linux exposes after enumeration (descriptors, HID reports, feature reports). It does not capture low-level USB traffic, timing or electrical behavior, and it does not talk to non-HID interfaces (storage, serial, audio, network, vendor-specific) beyond listing them.
- **A tool for cloning or impersonating products.** The Arduino output is for learning and for building your own compatible hardware. Copying another company's VID/PID, name or firmware behavior into something you distribute may infringe their rights - use your own identifiers.
- **A guarantee of completeness or accuracy.** Descriptors are decoded with a subset of the USB HID usage tables, behavior is only recorded while the tool is watching, and keyboard text is reconstructed assuming a US layout.

---

## Requirements

### Hardware

| | Minimum | Recommended |
|---|---|---|
| Raspberry Pi | Pi 3B / 3B+ (Pi Zero 2 W works with an OTG adapter + hub) | Pi 4 or Pi 5 (2 GB+) |
| PC | Any x86-64 or ARM64 machine that runs a current Linux | — |
| Storage | 8 GB microSD / disk | 16 GB+ |
| Power (Pi) | Official supply (Pi 4: 5 V 3 A, Pi 5: 5 V 5 A) | Plus a **powered USB hub** for the device under test |
| Display | **Required.** A monitor connected to the Pi/PC; terminal at least 80×24 | 100×30 or larger |
| Keyboard | **Required.** A keyboard connected to the Pi/PC for operating the tool, **separate from the device under test** (which may be blocked from typing) | — |

**A locally connected display and keyboard are required.** The tool is designed to be run at the machine the device is plugged into: you watch the screen and press buttons on the device at the same time, and the optional autostart runs on the local console. Running it over SSH or headless is not designed for or tested, and is not supported.

CPU and RAM needs are small (a few percent of a Pi 3). A powered hub protects the Pi from devices that draw too much current or misbehave electrically.

### Software

| Item | Requirement |
|---|---|
| OS | **The latest release with all updates installed** (see below): **Raspberry Pi OS Bookworm or Trixie** (Lite or Desktop; 64-bit recommended), **Debian 12/13**, **Ubuntu 22.04/24.04 or newer**, **Linux Mint 21/22**. Other distros (Fedora, Arch, …) work, but install python3 + venv + libudev yourself because the installer uses `apt`. |
| Python | **3.9 or newer** (Bookworm 3.11, Trixie 3.13, Ubuntu 22.04 3.10, 24.04 3.12) |
| Kernel | Any stock kernel with `hidraw` and `usbhid`. All of the above have them. |
| udev | systemd-udev (standard on all of the above) |
| Python packages | `rich` ≥ 13 and `pyudev` ≥ 0.22, **bundled in `wheels/`**, so no internet is needed for them |
| Not supported | Windows, macOS, WSL, Bluetooth HID devices (this is USB only) |

The installer may fetch `python3-venv` with `apt` if your system doesn't have it. That's common on Ubuntu desktop and some minimal images.

### Keep the OS and kernel up to date

Use the **latest OS release** and install **all updates before first use and regularly afterwards**, then reboot so a new kernel actually runs:

```bash
sudo apt update && sudo apt full-upgrade -y
sudo reboot
uname -r          # check the running kernel version
```

This matters because the Linux kernel handles every USB device **before** this tool sees it - and this tool cannot protect against kernel flaws. For example, [CVE-2026-98232](https://security-tracker.debian.org/tracker/CVE-2026-98232) ("USB2Shell") is a kernel bug in the SCSI code used for USB storage: a crafted USB device can exploit it during the kernel's automatic scan of the device, with no login, mount or user action needed. Upstream fixes are in kernels 6.6.158, 6.12.112, 6.18.54 and 7.2.8 (and later in each series); distribution kernels may carry the fix under a different version number, so rely on your distribution's security advisory rather than the version alone. Only an updated kernel fixes problems like this.

---

## Install (new Pi or PC)

Copy this folder to the machine with a USB stick, `scp`, `git clone` or similar, then:

```bash
cd usb-hid-inspector
./install.sh                 # basic install
./install.sh --autostart     # + start automatically when you log in on the console (tty1)
./install.sh --desktop       # + menu shortcut on desktop systems
```

Then **log out and back in once** (or reboot) so the new group permissions apply.

The installer:
- creates a private Python environment in `./venv` from the bundled wheels
- adds a udev rule (`/etc/udev/rules.d/70-usb-hid-inspector.rules`) so you can read `/dev/hidraw*` without root
- adds you to the `plugdev` and `input` groups
- installs the `usb-hid-inspector` command into `~/.local/bin`

For a dedicated "plug in and look" Pi: enable console auto-login (`sudo raspi-config` → System Options → Boot / Auto Login → Console Autologin) and use `--autostart`. The Pi then boots straight into the inspector.

To remove: `./uninstall.sh` (your recorded device files are kept).

---

## Use

```bash
usb-hid-inspector
```

1. The waiting screen lists what's already connected. **Plug in a device**, or press **1–9** to inspect one that's already connected.
2. The device panel appears immediately. Choose:
   - **Enter**: guided test (recommended the first time)
   - **m**: monitor only
   - **s**: save descriptor info only

   If you don't answer within 2 minutes it starts monitor-only by itself.
3. Follow the yellow **STEP** box. Press **Enter** to go to the next step, **s** to skip a step, **q** to finish early and save. Findings scroll in the bottom panel. `!!` lines in red are the ones worth a closer look.
4. If the device disconnects and comes back during the session, the tool asks whether **you** re-plugged it. If you didn't, it's recorded as the device re-enumerating itself.
5. At the end the tool reports either **"New device recorded"**, **"NEW CAPABILITIES FOUND – files updated"** or **"nothing new – files left unchanged"**.

### Useful options

| Option | Meaning |
|---|---|
| `--monitor-minutes 60` | Longer monitoring step (default 10). Useful for devices with delayed or timer-based behavior (sleep modes, auto-calibration, mode switching). |
| `--idle-seconds 30` | Longer hands-off step (default 10) |
| `--auto monitor` / `--auto full` | Start sessions without waiting for a key press |
| `--once` | Exit after one session |
| `--inspect 1-1.2` | Inspect an already-connected device by port |
| `--learn-ports` | Learn and save one or more **test ports** by plugging devices into them (see below) |
| `--port 1-1.3` | Only watch this port, and anything behind it, for this run (repeatable) |
| `--all-ports` | Watch all ports for this run, ignoring saved test ports |
| `--clear-ports` | Forget saved test ports and go back to watching all ports |
| `--no-grab` | Don't block the device's keystrokes/clicks from this computer |
| `--no-feature-reads` | Never send GET_REPORT(Feature) requests to the device |
| `--data-dir PATH` | Store files somewhere else (default `~/usb-hid-inspector-data`) |
| `--list` | List all recorded devices |
| `--analyze-file desc.bin --name MyPad --out .` | Decode a saved descriptor (binary, or hex text such as `05 01 09 05 …` / `0x05, 0x01, …`) without any device |

### Keys

Use the keyboard you run the tool with, not the device being tested (that one is usually blocked). Keys are lowercase.

| Screen | Key | Action |
|---|---|---|
| Waiting | **1–9** | Inspect an already-connected device |
| | **r** | Release all blocked devices back to the computer |
| | **q** | Quit |
| New device ("What next?") | **Enter** | Start the guided test |
| | **m** | Monitor only, no prompts |
| | **s** | Skip testing, just save the descriptor information |
| During a session | **Enter** | Finish this step, go to the next |
| | **s** | Skip this step |
| | **q** | End the session now and save |
| | **f** | Re-read the device's feature reports (settings) now |
| | **g** | Turn input blocking for this device off/on (also on the "What next?" screen) |
| Reconnect question | **y / n** | Did *you* unplug/replug it? (no answer = **n** after 20 s) |
| Results | **Enter** | Back to waiting, or start the next queued device |
| | **1–9 / r / q** | Same as the waiting screen |
| Anywhere | **Ctrl+C** | Quit (an active session is saved first) |

### Test ports (optional)

By default **every USB port is watched**. To make the tool react to only one socket (handy so your own keyboard and mouse are never touched), run:

```bash
usb-hid-inspector --learn-ports
```

and plug a device into each socket you want to use, press Enter, and confirm. The ports are saved in `~/.config/usb-hid-inspector/config.ini` and used every time the tool starts (including with `--autostart`); the header then shows e.g. `ports: 1-1.3`, and devices on other ports are listed as "not a test port" and left alone.

- **USB 3 (blue) sockets have two names**: one for USB 2 devices and one for USB 3 devices. Plug in one of each, or plug in a USB 3 hub, which appears under both names at once.
- **A hub as a test station**: learn the port the hub is plugged into, and every socket on the hub is included.
- Port names follow the physical socket (and hub), not the device, and can differ between Pi models. Re-learn if you change hubs or move to another machine.
- `--clear-ports` returns to watching all ports; `--port` / `--all-ports` override the saved setting for one run.

### Several devices at once

If several devices are plugged in at once, they are inspected one at a time in the order they connected; the others are listed as "waiting their turn". Devices already connected when the tool starts are listed but left alone until you press their number.

---

## Files produced

```
~/usb-hid-inspector-data/
  index.json                                  every device ever seen (times seen, last seen, fingerprints)
  devices/046d_c21d_Logitech_Gamepad_F310/
      Logitech_Gamepad_F310_hid_descriptor.h  Arduino header (paste into your sketch)
      Logitech_Gamepad_F310_summary.txt       human-readable summary
      capabilities.json                       machine-readable record of everything learned
      history/20261201-153012/                previous versions, saved whenever files are updated
  logs/20261201-152800_046d_c21d_noserial.log full timestamped log of every session (always written)
```

See `examples/sample_output/` for a complete set generated from a simulated gamepad.

### When are files updated?

Each device has a *capability checklist* (listed at the bottom of its summary). Items on the list include:
- each interface and configuration
- each report descriptor (by hash)
- each report ID used
- each control that responded
- each key or media usage seen
- feature-report values
- behaviors such as self re-enumeration, typing by itself, or extra devices behind a hub

When you plug a known device in again, the session's checklist is compared with the stored one. Only if **something new** appears does the tool:
1. merge everything learned (nothing is lost)
2. move the old files to `history/`
3. rewrite the summary, header and JSON

Otherwise the files stay as they are, and only `index.json` (last seen / times seen) and the session log change.

### Using the header in Arduino

The header's top comment shows exact snippets for:
- **Arduino HID / PluggableUSB** (Leonardo, Micro, Pro Micro, Due, Zero): `HIDSubDescriptor` + `HID().SendReport()`
- **Adafruit TinyUSB** (RP2040, ESP32-S2/S3, SAMD, nRF52): `Adafruit_USBD_HID` + `setReportDescriptor()`

Arduino's HID library always sends a report-ID byte. If the captured descriptor has no report IDs, follow the note in the header. Use your own VID/PID for anything you distribute.

---

## Optional: hardware buttons (Raspberry Pi GPIO)

Four momentary push-buttons can stand in for the most-used keys, handy with a small touchscreen and no keyboard nearby:

| Button | Does | GPIO (BCM) | Physical pin | Ground pin |
|---|---|---|---|---|
| **Enter** | same as the Enter key | GPIO5 | 29 | 30 |
| **s** | same as the `s` key (skip step) | GPIO6 | 31 | 30 or 34 |
| **m** | same as the `m` key (monitor only, on the "What next?" screen) | GPIO13 | 33 | 34 |
| **Power** | **hold 3 s** to shut the Pi down | GPIO26 | 37 | 39 |

These use only pins 29–40, so they fit alongside a display that occupies pins 1–26.

```
 Pi 40-pin header, bottom end (pin 1 is at the SD-card end)
        odd            even
  27  ID_SD  ·   ·  ID_SC  28     <- 27/28 are reserved: don't use them
  29  GPIO5  ●   ●  GND    30     Enter  -> 29 + 30
  31  GPIO6  ●   ·  GPIO12 32     s      -> 31 + 30 (or 34)
  33  GPIO13 ●   ●  GND    34     m      -> 33 + 34
  35  GPIO19 ·   ·  GPIO16 36
  37  GPIO26 ●   ·  GPIO20 38     Power  -> 37 + 39
  39  GND    ●   ·  GPIO21 40
```

**Wiring:** connect one leg of each button to its GPIO pin and the other leg to a ground (GND) pin. Several buttons can share a GND pin. No resistors are needed (the Pi's internal pull-ups are used). **Never connect a button to a 3.3 V or 5 V pin.**

**Setup** (Raspberry Pi OS only):

```bash
sudo extras/gpio-buttons/setup-gpio-buttons.sh
sudo reboot
```

- **Enter / s / m** are turned into real keyboard keys by the kernel's `gpio-key` overlay (added to `config.txt` between clearly marked lines; a backup is kept as `config.txt.bak-usbhi`). The inspector needs no special support: they act exactly like key presses on the console it runs on. In a desktop session, they go to whichever window has focus.
- **Power** is a small background service (`usb-hid-shutdown-button`) that runs `poweroff` when the button is held for 3 seconds, so a brief bump does nothing. If the inspector is mid-session, the session is saved first.
- **Turning back on:** after a shutdown a Pi 3B can only be woken by GPIO3 (pin 5), which the display uses, so restart it by unplugging and replugging power. Wait until the green LED has stopped flashing before removing power.
- **Different pins or hold time:** edit the numbers at the top of `setup-gpio-buttons.sh` (they are BCM GPIO numbers, not physical pin numbers) and run it again. Spare pins in this range: GPIO12 (32), GPIO19 (35), GPIO16 (36), GPIO20 (38), GPIO21 (40).
- **Check your display first:** some displays or HATs use pins beyond 26 (for touch, audio or a backlight). The setup script warns if a chosen GPIO is already mentioned in `config.txt`, but check your display's documentation too.
- **Remove:** `sudo extras/gpio-buttons/setup-gpio-buttons.sh --remove` and reboot.
- The tool ignores a second press of the same button within 0.3 s, so contact bounce can't skip two steps at once.

## Precautions

- **Input blocking is a convenience, not protection.** By default the tool takes exclusive control of a newly plugged device's keyboard/mouse event nodes (`EVIOCGRAB`) shortly after they appear, so pressing buttons or typing on the device under test doesn't also act on your computer. It is best-effort: input sent in the first moments after connection can get through, and it does nothing for non-HID interfaces. See [What this tool is - and isn't](#what-this-tool-is---and-isnt).
- **Storage interfaces aren't mounted** by this tool, but a desktop session (e.g. Raspberry Pi OS Desktop) may auto-mount them. Raspberry Pi OS **Lite** avoids that.
- **Group access.** The installer adds you to the `input` and `plugdev` groups, which lets programs running as your user read keyboards and raw HID devices. That's fine on a dedicated tool machine, but think twice on a shared PC. `uninstall.sh` removes the udev rule; remove the group memberships yourself if you no longer want them.
- **The tool talks to the device.** Besides reading, it sends standard GET_REPORT(Feature) requests to read settings. These are normal, read-only requests, but use `--no-feature-reads` if you want nothing sent. It never sends output reports, firmware or configuration changes.
- **Power.** Use a powered USB hub for devices that draw a lot of current, to avoid brown-outs or damage to the Pi's USB ports.

## What it can and can't detect

- **Report descriptors only exist for HID devices.** Non-HID devices (storage, serial, audio, network) still get an interface/endpoint/power summary and are watched for re-connection, but there's no Arduino descriptor.
- **Behavior over time** is recorded only **while the tool is watching**: re-connections, interfaces that appear later, extra devices behind a built-in hub, report IDs the descriptor doesn't declare, values that change by themselves, and settings (feature reports) that change. Use longer monitoring (`--monitor-minutes 60`) for devices whose behavior changes slowly.
- **Things it cannot see:**
  - behavior that only happens on another operating system (the tool can't emulate Windows, macOS, etc.)
  - behavior triggered later than the monitoring period, or by a button combination you never press
  - anything inside vendor-specific or non-HID interfaces
  - low-level USB protocol details and timing (that needs a hardware USB analyzer)
- **Keyboard text** is reconstructed assuming a US layout.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Permission denied (/dev/hidrawN)" | Run `./install.sh`, then log out/in or reboot. Check with `ls -l /dev/hidraw*` (group should be `plugdev`). |
| "Input NOT blocked … (Permission denied)" | Check `groups` lists `input`; if not, log out/in or reboot. |
| "Input NOT blocked … (Device or resource busy)" | Another program holds the device (e.g. `spacenavd` for 3Dconnexion mice). Stop it while testing. |
| Nothing happens when plugging in | Check `lsusb` shows it. The tool falls back to polling if udev events aren't available. |
| Device not in the list | USB hubs are hidden from the list on purpose. Devices behind a hub show normally. |
| Screen looks garbled | Make the terminal larger (at least 80×24), or use a terminal with UTF-8 support. |
| Internal error message | Details are in `~/usb-hid-inspector-data/errors.log`. |

## Testing without hardware

`tools/fake_device.py` builds a fake sysfs tree with a simulated device so you can try the whole flow:

```bash
python3 tools/fake_device.py /tmp/fake create examples/gamepad_with_vendor_reports.bin --storage
USBHI_SYSFS_ROOT=/tmp/fake/sys USBHI_DEV_ROOT=/tmp/fake/dev ./run.sh --data-dir /tmp/fake-data
# in another terminal, send input reports:
python3 tools/fake_device.py /tmp/fake send 01 01 00 08 80 80 80 80
```

---

## Disclaimer

This software is provided **"as is", without warranty of any kind**, express or implied, including but not limited to the warranties of merchantability, fitness for a particular purpose and non-infringement. The author(s) are not liable for any claim, damages or other liability arising from the use of this software, including damage to hardware, loss of data, or security incidents.

- **Use it only with devices you own** or are explicitly authorized to examine.
- **You are responsible** for complying with the laws, license agreements and terms of use that apply to the devices you examine and to anything you build from the results (including rules on reverse engineering, and on vendor/product IDs, trademarks and copyrighted firmware or descriptors).
- **Not a security tool.** It must not be relied on to detect, contain or analyze malicious USB devices.
- **Not affiliated** with the USB Implementers Forum, Arduino, Adafruit, Raspberry Pi Ltd, 3Dconnexion or any device manufacturer. All product names and trademarks belong to their respective owners and are used only to identify compatibility.

This disclaimer is a plain-language summary and is not legal advice; the binding terms are in [LICENSE](LICENSE).

## Third-party software

The `wheels/` folder bundles unmodified copies of these Python packages so installation works offline. Each remains under its own license; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

| Package | License |
|---|---|
| rich | MIT |
| pyudev | LGPL-2.1-or-later |
| Pygments | BSD-2-Clause |
| markdown-it-py | MIT |
| mdurl | MIT |

## License

USB HID Inspector is released under the [MIT License](LICENSE). Copyright (c) 2026 buzzkc.

The bundled third-party packages in `wheels/` keep their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
