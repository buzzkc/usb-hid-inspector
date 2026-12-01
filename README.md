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

---

## Requirements

### Hardware

| | Minimum | Recommended |
|---|---|---|
| Raspberry Pi | Pi 3B / 3B+ (Pi Zero 2 W works with an OTG adapter + hub) | Pi 4 or Pi 5 (2 GB+) |
| PC | Any x86-64 or ARM64 machine that runs a current Linux | — |
| Storage | 8 GB microSD / disk | 16 GB+ |
| Power (Pi) | Official supply (Pi 4: 5 V 3 A, Pi 5: 5 V 5 A) | Plus a **powered USB hub** for the device under test |
| Display | Any monitor; terminal at least 80×24 | 100×30 or larger |
| Keyboard | **A separate keyboard for operating the tool.** The device under test may be blocked from typing. | — |

CPU and RAM needs are small (a few percent of a Pi 3). A powered hub protects the Pi from devices that draw too much current or misbehave electrically.

### Software

| Item | Requirement |
|---|---|
| OS | **Raspberry Pi OS Bookworm or Trixie** (Lite or Desktop, 32- or 64-bit), **Debian 12/13**, **Ubuntu 22.04/24.04 or newer**, **Linux Mint 21/22**. Other distros (Fedora, Arch, …) work, but install python3 + venv + libudev yourself because the installer uses `apt`. |
| Python | **3.9 or newer** (Bookworm 3.11, Trixie 3.13, Ubuntu 22.04 3.10, 24.04 3.12) |
| Kernel | Any stock kernel with `hidraw` and `usbhid`. All of the above have them. |
| udev | systemd-udev (standard on all of the above) |
| Python packages | `rich` ≥ 13 and `pyudev` ≥ 0.22, **bundled in `wheels/`**, so no internet is needed for them |
| Not supported | Windows, macOS, WSL, Bluetooth HID devices (this is USB only) |

The installer may fetch `python3-venv` with `apt` if your system doesn't have it. That's common on Ubuntu desktop and some minimal images.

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
| `--monitor-minutes 60` | Longer monitoring step (default 10). Use long runs for devices you suspect of delayed or timer-based behavior. |
| `--idle-seconds 30` | Longer hands-off step (default 10) |
| `--auto monitor` / `--auto full` | Start sessions without waiting for a key press |
| `--once` | Exit after one session |
| `--inspect 1-1.2` | Inspect an already-connected device by port |
| `--no-grab` | Don't block the device's keystrokes/clicks from this computer |
| `--no-feature-reads` | Never send GET_REPORT(Feature) requests to the device |
| `--data-dir PATH` | Store files somewhere else (default `~/usb-hid-inspector-data`) |
| `--list` | List all recorded devices |
| `--analyze-file desc.bin --name MyPad --out .` | Decode a saved descriptor (binary, or hex text such as `05 01 09 05 …` / `0x05, 0x01, …`) without any device |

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

## Safety notes for unknown devices

- **Input blocking.** By default the tool takes exclusive control of a newly plugged device's keyboard/mouse event nodes (`EVIOCGRAB`) the moment they appear. A "BadUSB" device posing as a keyboard therefore types into the tool's log instead of your shell. The tool even reconstructs the text it typed. This is best-effort: a device that types within a few milliseconds of enumeration could get a few keys through before the grab. For truly suspicious hardware:
  - use a dedicated Pi
  - don't leave a desktop session or root shell logged in
  - keep the Pi off networks you care about
- **Storage interfaces aren't mounted** by this tool. A Raspberry Pi OS **Desktop** session (or any desktop) may auto-mount them, so prefer Raspberry Pi OS **Lite** for suspicious devices.
- **Group access.** Being in the `input` and `plugdev` groups lets programs running as your user read keyboards and raw HID devices. That's fine on a dedicated tool machine, but think twice on a shared PC.
- **Feature-report reads.** The tool reads feature reports (GET_REPORT), a normal and harmless request. Use `--no-feature-reads` if you want the tool to never send anything to the device.

## What it can and can't detect

- **Report descriptors only exist for HID devices.** Non-HID devices (storage, serial, audio, network) still get a full interface/endpoint/power summary and are monitored for re-enumeration, but there's no Arduino descriptor.
- **A device cannot hide its descriptor from the host**, because the host needs it to work. A device can, however:
  - change identity by re-enumerating
  - add interfaces later
  - reveal a hidden hub with extra devices
  - send undeclared reports
  - start typing after a timer

  The tool catches all of those **if they happen while it's watching**. Run longer monitoring (`--monitor-minutes 60` or more) and replug a few times for devices you suspect.
- **Things it cannot see:**
  - behavior triggered only by a specific host OS (a device can tell Windows from Linux)
  - behavior triggered by a date or time far in the future
  - behavior triggered by a secret button combination you never press
  - anything happening inside a vendor-specific interface without a driver
- **Keyboard text** is reconstructed assuming a US layout.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Permission denied (/dev/hidrawN)" | Run `./install.sh`, then log out/in or reboot. Check with `ls -l /dev/hidraw*` (group should be `plugdev`). |
| "Input NOT blocked" | You're not in the `input` group yet: log out/in. |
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
