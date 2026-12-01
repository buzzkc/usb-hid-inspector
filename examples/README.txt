Example report descriptors for trying the tool without hardware:

  boot_keyboard.bin                 standard 6-key boot keyboard with LEDs
  mouse.bin                         5-button mouse with wheel
  gamepad_with_vendor_reports.bin   16-button gamepad + hat + 4 axes, plus a vendor
                                    feature report and a vendor input report

  usb-hid-inspector --analyze-file examples/mouse.bin --out /tmp

sample_output/ is what a session produces. It was generated from a SIMULATED
device ("Acme Fake Gamepad", made with tools/fake_device.py) during which two
buttons, two axes and the hat were exercised, an undeclared report was sent and
the device was unplugged/replugged. Your real devices will produce the same kinds
of files under ~/usb-hid-inspector-data/devices/.
