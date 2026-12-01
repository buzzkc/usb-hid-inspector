#!/usr/bin/env python3
"""Developer/test helper: builds a fake sysfs + /dev tree containing a simulated
USB HID device, so the inspector can be exercised without real hardware.

    python3 tools/fake_device.py /tmp/fake create examples/gamepad_with_vendor_reports.bin
    USBHI_SYSFS_ROOT=/tmp/fake/sys USBHI_DEV_ROOT=/tmp/fake/dev ./run.sh
    python3 tools/fake_device.py /tmp/fake send 01 01 00 08 80 80 80 80   # write an input report
    python3 tools/fake_device.py /tmp/fake remove
"""
import os
import shutil
import struct
import sys


def build(root, rdesc, port="1-1", vid=0x1234, pid=0x5678, product="Fake Gamepad",
          extra_mass_storage=False):
    sysd = os.path.join(root, "sys/bus/usb/devices", port)
    devd = os.path.join(root, "dev")
    os.makedirs(os.path.join(devd, "input"), exist_ok=True)
    os.makedirs(sysd, exist_ok=True)
    attrs = {"idVendor": f"{vid:04x}", "idProduct": f"{pid:04x}", "manufacturer": "Acme",
             "product": product, "serial": "SN0001", "speed": "12", "version": " 2.00",
             "bcdDevice": "0100", "bConfigurationValue": "1", "bNumConfigurations": "1",
             "bMaxPower": "100mA", "removable": "removable", "bDeviceClass": "00"}
    for k, v in attrs.items():
        with open(os.path.join(sysd, k), "w") as fh:
            fh.write(v + "\n")
    n_if = 2 if extra_mass_storage else 1
    dev = struct.pack("<BBHBBBBHHHBBBB", 18, 1, 0x0200, 0, 0, 0, 64, vid, pid, 0x0100, 1, 2, 3, 1)
    body = struct.pack("<BBBBBBBBB", 9, 4, 0, 0, 1, 3, 0, 0, 0)
    body += struct.pack("<BBHBBBH", 9, 0x21, 0x0111, 0, 1, 0x22, len(rdesc))
    body += struct.pack("<BBBBHB", 7, 5, 0x81, 3, 64, 4)
    if extra_mass_storage:
        body += struct.pack("<BBBBBBBBB", 9, 4, 1, 0, 2, 8, 6, 0x50, 0)
        body += struct.pack("<BBBBHB", 7, 5, 0x82, 2, 64, 0)
        body += struct.pack("<BBBBHB", 7, 5, 0x02, 2, 64, 0)
    cfg = struct.pack("<BBHBBBBB", 9, 2, 9 + len(body), n_if, 1, 0, 0xA0, 50) + body
    with open(os.path.join(sysd, "descriptors"), "wb") as fh:
        fh.write(dev + cfg)
    intf = os.path.join(sysd, f"{port}:1.0")
    hid = os.path.join(intf, f"0003:{vid:04X}:{pid:04X}.0001")
    os.makedirs(os.path.join(hid, "hidraw", "hidraw0"), exist_ok=True)
    os.makedirs(os.path.join(hid, "input", "input5", "event5"), exist_ok=True)
    with open(os.path.join(hid, "report_descriptor"), "wb") as fh:
        fh.write(rdesc)
    with open(os.path.join(intf, "bAlternateSetting"), "w") as fh:
        fh.write(" 0\n")
    fifo = os.path.join(devd, "hidraw0")
    if not os.path.exists(fifo):
        os.mkfifo(fifo)
    if extra_mass_storage:
        os.makedirs(os.path.join(sysd, f"{port}:1.1"), exist_ok=True)


def main():
    root, cmd = sys.argv[1], sys.argv[2]
    if cmd == "create":
        rdesc = open(sys.argv[3], "rb").read()
        build(root, rdesc, extra_mass_storage="--storage" in sys.argv)
    elif cmd == "send":
        data = bytes(int(x, 16) for x in sys.argv[3:])
        fd = os.open(os.path.join(root, "dev/hidraw0"), os.O_WRONLY | os.O_NONBLOCK)
        os.write(fd, data)
        os.close(fd)
    elif cmd == "remove":
        shutil.rmtree(os.path.join(root, "sys/bus/usb/devices/1-1"), ignore_errors=True)


if __name__ == "__main__":
    main()
