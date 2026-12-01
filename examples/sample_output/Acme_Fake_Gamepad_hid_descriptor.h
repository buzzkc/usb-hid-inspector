/*
 * HID report descriptor(s) for: Acme Fake Gamepad
 * USB VID:PID 1234:5678   serial: SN0001
 * Generated 2026-12-01 14:25:35 by usb-hid-inspector 1.0.0
 *
 * Paste-ready for Arduino. Works with:
 *   - Arduino HID / PluggableUSB (Leonardo, Micro, Pro Micro, Due, Zero):
 *       #include <HID.h>
 *       static HIDSubDescriptor node(<NAME>_REPORT_DESCRIPTOR, sizeof(<NAME>_REPORT_DESCRIPTOR));
 *       HID().AppendDescriptor(&node);
 *       HID().SendReport(<report id>, data, len);   // data WITHOUT the report-ID byte
 *     NOTE: Arduino's HID library always sends a report-ID byte. If this descriptor
 *     has no Report IDs, add 0x85, 0x01 right after the first Collection(Application).
 *   - Adafruit TinyUSB (RP2040, ESP32-S2/S3, SAMD, nRF52):
 *       Adafruit_USBD_HID usb_hid;
 *       usb_hid.setReportDescriptor(<NAME>_REPORT_DESCRIPTOR, sizeof(<NAME>_REPORT_DESCRIPTOR));
 *       usb_hid.setPollInterval(<NAME>_POLL_INTERVAL_MS);
 *       usb_hid.begin();
 *       usb_hid.sendReport(<report id or 0>, data, len);
 *     Feature/Output reports: usb_hid.setReportCallback(get_report_cb, set_report_cb);
 *
 * The VID/PID below are the original device's. They belong to that vendor - use your
 * own (or your board's default) for anything you distribute.
 */
#ifndef FAKE_GAMEPAD_HID_DESCRIPTOR_H
#define FAKE_GAMEPAD_HID_DESCRIPTOR_H

#include <stdint.h>
#if defined(ARDUINO_ARCH_AVR)
  #include <avr/pgmspace.h>
#elif !defined(PROGMEM)
  #define PROGMEM
#endif

#define FAKE_GAMEPAD_USB_VID 0x1234
#define FAKE_GAMEPAD_USB_PID 0x5678

/* ----------------------------------------------------------------------
 * Interface 0: Game Pad
 *
 * Input report ID 1: 8 bytes incl. ID
 *   byte 0                 Report ID = 1
 *   bytes 1-2              Button 1 .. Button 16  (16 x 1 bit, 0..1)
 *   byte 3 bits 0-3        Hat Switch  (4 bit, 0..7)
 *   byte 3 bits 4-7        padding/constant (4 bits)
 *   bytes 4-7              X, Y, Z, Rz  (4 x 8 bit, 0..255)
 *
 * Input report ID 3: 64 bytes incl. ID
 *   byte 0                 Report ID = 3
 *   bytes 1-63             Vendor 0xFF00:0x02 x63  (63 x 8 bit, 0..255)
 *
 * Feature report ID 2: 8 bytes incl. ID
 *   byte 0                 Report ID = 2
 *   bytes 1-7              Vendor 0xFF00:0x01 x7  (7 x 8 bit, 0..255)
 */
#define FAKE_GAMEPAD_IF0_POLL_INTERVAL_MS 4
#define FAKE_GAMEPAD_IF0_REPORT_ID_INPUT1 1
#define FAKE_GAMEPAD_IF0_INPUT1_LEN 7   // payload bytes, without report ID
#define FAKE_GAMEPAD_IF0_REPORT_ID_INPUT3 3
#define FAKE_GAMEPAD_IF0_INPUT3_LEN 63   // payload bytes, without report ID
#define FAKE_GAMEPAD_IF0_REPORT_ID_FEATURE2 2
#define FAKE_GAMEPAD_IF0_FEATURE2_LEN 7   // payload bytes, without report ID

static const uint8_t FAKE_GAMEPAD_IF0_REPORT_DESCRIPTOR[] PROGMEM = {
  0x05, 0x01,       // Usage Page (Generic Desktop)
  0x09, 0x05,       // Usage (Game Pad)
  0xA1, 0x01,       // Collection (Application)
  0x85, 0x01,       //   Report ID (1)
  0x05, 0x09,       //   Usage Page (Button)
  0x19, 0x01,       //   Usage Minimum (Button 1)
  0x29, 0x10,       //   Usage Maximum (Button 16)
  0x15, 0x00,       //   Logical Minimum (0)
  0x25, 0x01,       //   Logical Maximum (1)
  0x75, 0x01,       //   Report Size (1)
  0x95, 0x10,       //   Report Count (16)
  0x81, 0x02,       //   Input (Data,Var,Abs)
  0x05, 0x01,       //   Usage Page (Generic Desktop)
  0x09, 0x39,       //   Usage (Hat Switch)
  0x15, 0x00,       //   Logical Minimum (0)
  0x25, 0x07,       //   Logical Maximum (7)
  0x35, 0x00,       //   Physical Minimum (0)
  0x46, 0x3B, 0x01, //   Physical Maximum (315)
  0x65, 0x14,       //   Unit (English Rotation: deg)
  0x75, 0x04,       //   Report Size (4)
  0x95, 0x01,       //   Report Count (1)
  0x81, 0x42,       //   Input (Data,Var,Abs,Null State)
  0x75, 0x04,       //   Report Size (4)
  0x95, 0x01,       //   Report Count (1)
  0x81, 0x01,       //   Input (Const,Array,Abs)
  0x65, 0x00,       //   Unit (none)
  0x09, 0x30,       //   Usage (X)
  0x09, 0x31,       //   Usage (Y)
  0x09, 0x32,       //   Usage (Z)
  0x09, 0x35,       //   Usage (Rz)
  0x15, 0x00,       //   Logical Minimum (0)
  0x26, 0xFF, 0x00, //   Logical Maximum (255)
  0x75, 0x08,       //   Report Size (8)
  0x95, 0x04,       //   Report Count (4)
  0x81, 0x02,       //   Input (Data,Var,Abs)
  0x06, 0x00, 0xFF, //   Usage Page (Vendor Defined 0xFF00)
  0x85, 0x02,       //   Report ID (2)
  0x09, 0x01,       //   Usage (Vendor 0xFF00:0x01)
  0x15, 0x00,       //   Logical Minimum (0)
  0x26, 0xFF, 0x00, //   Logical Maximum (255)
  0x75, 0x08,       //   Report Size (8)
  0x95, 0x07,       //   Report Count (7)
  0xB1, 0x02,       //   Feature (Data,Var,Abs)
  0x85, 0x03,       //   Report ID (3)
  0x09, 0x02,       //   Usage (Vendor 0xFF00:0x02)
  0x95, 0x3F,       //   Report Count (63)
  0x81, 0x02,       //   Input (Data,Var,Abs)
  0xC0              // End Collection
};
// 99 bytes

// Input report as first received (resting state), without report ID:
static const uint8_t FAKE_GAMEPAD_IF0_INPUT1_REST[7] PROGMEM = {
  0x00, 0x00, 0x08, 0x80, 0x80, 0x80, 0x80
};

#endif  // FAKE_GAMEPAD_HID_DESCRIPTOR_H
