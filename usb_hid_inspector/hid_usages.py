"""HID usage page / usage name tables (subset of the USB HID Usage Tables)."""

USAGE_PAGES = {
    0x01: "Generic Desktop", 0x02: "Simulation Controls", 0x03: "VR Controls",
    0x04: "Sport Controls", 0x05: "Game Controls", 0x06: "Generic Device Controls",
    0x07: "Keyboard/Keypad", 0x08: "LED", 0x09: "Button", 0x0A: "Ordinal",
    0x0B: "Telephony", 0x0C: "Consumer", 0x0D: "Digitizer", 0x0E: "Haptics",
    0x0F: "Physical Input Device (Force Feedback)", 0x10: "Unicode",
    0x12: "Eye and Head Trackers", 0x14: "Auxiliary Display", 0x20: "Sensors",
    0x40: "Medical Instrument", 0x41: "Braille Display",
    0x59: "Lighting and Illumination", 0x80: "Monitor", 0x81: "Monitor Enumerated",
    0x82: "VESA Virtual Controls", 0x84: "Power Device", 0x85: "Battery System",
    0x8C: "Bar Code Scanner", 0x8D: "Scales", 0x8E: "Magnetic Stripe Reader",
    0x90: "Camera Control", 0x91: "Arcade", 0x92: "Gaming Device",
    0xF1D0: "FIDO Alliance (security key)",
}

GENERIC_DESKTOP = {
    0x01: "Pointer", 0x02: "Mouse", 0x04: "Joystick", 0x05: "Game Pad",
    0x06: "Keyboard", 0x07: "Keypad", 0x08: "Multi-axis Controller",
    0x09: "Tablet PC System Controls", 0x0A: "Water Cooling Device",
    0x0B: "Computer Chassis Device", 0x0C: "Wireless Radio Controls",
    0x0D: "Portable Device Control", 0x0E: "System Multi-Axis Controller",
    0x0F: "Spatial Controller", 0x10: "Assistive Control",
    0x30: "X", 0x31: "Y", 0x32: "Z", 0x33: "Rx", 0x34: "Ry", 0x35: "Rz",
    0x36: "Slider", 0x37: "Dial", 0x38: "Wheel", 0x39: "Hat Switch",
    0x3A: "Counted Buffer", 0x3B: "Byte Count", 0x3C: "Motion Wakeup",
    0x3D: "Start", 0x3E: "Select", 0x40: "Vx", 0x41: "Vy", 0x42: "Vz",
    0x43: "Vbrx", 0x44: "Vbry", 0x45: "Vbrz", 0x46: "Vno",
    0x47: "Feature Notification", 0x48: "Resolution Multiplier",
    0x49: "Qx", 0x4A: "Qy", 0x4B: "Qz", 0x4C: "Qw",
    0x80: "System Control", 0x81: "System Power Down", 0x82: "System Sleep",
    0x83: "System Wake Up", 0x84: "System Context Menu", 0x85: "System Main Menu",
    0x86: "System App Menu", 0x87: "System Menu Help", 0x88: "System Menu Exit",
    0x89: "System Menu Select", 0x8A: "System Menu Right", 0x8B: "System Menu Left",
    0x8C: "System Menu Up", 0x8D: "System Menu Down", 0x8E: "System Cold Restart",
    0x8F: "System Warm Restart", 0x90: "D-pad Up", 0x91: "D-pad Down",
    0x92: "D-pad Right", 0x93: "D-pad Left",
    0xA0: "System Dock", 0xA1: "System Undock", 0xA2: "System Setup",
    0xA7: "System Speaker Mute", 0xA8: "System Hibernate",
}

SIMULATION = {
    0x01: "Flight Simulation Device", 0x02: "Automobile Simulation Device",
    0xB0: "Aileron", 0xBA: "Rudder", 0xBB: "Throttle", 0xC4: "Accelerator",
    0xC5: "Brake", 0xC6: "Clutch", 0xC7: "Shifter", 0xC8: "Steering",
}

GENERIC_DEVICE = {0x20: "Battery Strength", 0x21: "Wireless Channel", 0x22: "Wireless ID"}

LED = {
    0x01: "Num Lock", 0x02: "Caps Lock", 0x03: "Scroll Lock", 0x04: "Compose",
    0x05: "Kana", 0x06: "Power", 0x07: "Shift", 0x08: "Do Not Disturb", 0x09: "Mute",
    0x4B: "Generic Indicator",
}

CONSUMER = {
    0x01: "Consumer Control", 0x02: "Numeric Key Pad", 0x03: "Programmable Buttons",
    0x04: "Microphone", 0x05: "Headphone", 0x06: "Graphic Equalizer",
    0x30: "Power", 0x31: "Reset", 0x32: "Sleep", 0x35: "Illumination",
    0x40: "Menu", 0x41: "Menu Pick", 0x42: "Menu Up", 0x43: "Menu Down",
    0x44: "Menu Left", 0x45: "Menu Right", 0x46: "Menu Escape",
    0x6F: "Brightness Up", 0x70: "Brightness Down",
    0xB0: "Play", 0xB1: "Pause", 0xB2: "Record", 0xB3: "Fast Forward",
    0xB4: "Rewind", 0xB5: "Next Track", 0xB6: "Previous Track", 0xB7: "Stop",
    0xB8: "Eject", 0xB9: "Random Play", 0xCD: "Play/Pause", 0xE0: "Volume",
    0xE2: "Mute", 0xE3: "Bass", 0xE4: "Treble", 0xE9: "Volume Up", 0xEA: "Volume Down",
    0x183: "AL Media Player", 0x18A: "AL Email", 0x192: "AL Calculator",
    0x194: "AL My Computer", 0x196: "AL Web Browser",
    0x221: "AC Search", 0x223: "AC Home", 0x224: "AC Back", 0x225: "AC Forward",
    0x226: "AC Stop", 0x227: "AC Refresh", 0x22A: "AC Bookmarks", 0x238: "AC Pan",
}

DIGITIZER = {
    0x01: "Digitizer", 0x02: "Pen", 0x04: "Touch Screen", 0x05: "Touch Pad",
    0x0E: "Device Configuration", 0x20: "Stylus", 0x22: "Finger",
    0x30: "Tip Pressure", 0x32: "In Range", 0x33: "Touch", 0x42: "Tip Switch",
    0x44: "Barrel Switch", 0x45: "Eraser", 0x47: "Confidence", 0x48: "Width",
    0x49: "Height", 0x51: "Contact Identifier", 0x52: "Device Mode",
    0x53: "Device Identifier", 0x54: "Contact Count", 0x55: "Contact Count Maximum",
    0x56: "Scan Time",
}

BATTERY = {0x66: "Remaining Capacity", 0x68: "Run Time To Empty", 0x44: "Charging", 0x45: "Discharging"}


def _keyboard_names():
    names = {0x00: "No Key", 0x01: "ErrorRollOver", 0x02: "POSTFail", 0x03: "ErrorUndefined"}
    for i in range(26):
        names[0x04 + i] = chr(ord("A") + i)
    for i, ch in enumerate("1234567890"):
        names[0x1E + i] = ch
    extra = {
        0x28: "Enter", 0x29: "Escape", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space",
        0x2D: "-", 0x2E: "=", 0x2F: "[", 0x30: "]", 0x31: "\\", 0x32: "Non-US #",
        0x33: ";", 0x34: "'", 0x35: "`", 0x36: ",", 0x37: ".", 0x38: "/",
        0x39: "Caps Lock", 0x46: "Print Screen", 0x47: "Scroll Lock", 0x48: "Pause",
        0x49: "Insert", 0x4A: "Home", 0x4B: "Page Up", 0x4C: "Delete", 0x4D: "End",
        0x4E: "Page Down", 0x4F: "Right Arrow", 0x50: "Left Arrow", 0x51: "Down Arrow",
        0x52: "Up Arrow", 0x53: "Num Lock", 0x54: "Keypad /", 0x55: "Keypad *",
        0x56: "Keypad -", 0x57: "Keypad +", 0x58: "Keypad Enter", 0x62: "Keypad 0",
        0x63: "Keypad .", 0x64: "Non-US \\", 0x65: "Application", 0x66: "Power",
        0x67: "Keypad =", 0x74: "Execute", 0x75: "Help", 0x76: "Menu", 0x77: "Select",
        0x78: "Stop", 0x79: "Again", 0x7A: "Undo", 0x7B: "Cut", 0x7C: "Copy",
        0x7D: "Paste", 0x7E: "Find", 0x7F: "Mute", 0x80: "Volume Up", 0x81: "Volume Down",
        0xE0: "Left Ctrl", 0xE1: "Left Shift", 0xE2: "Left Alt", 0xE3: "Left GUI",
        0xE4: "Right Ctrl", 0xE5: "Right Shift", 0xE6: "Right Alt", 0xE7: "Right GUI",
    }
    names.update(extra)
    for i in range(12):
        names[0x3A + i] = f"F{i + 1}"
        names[0x68 + i] = f"F{i + 13}"
    for i in range(9):
        names[0x59 + i] = f"Keypad {i + 1}"
    return names


KEYBOARD = _keyboard_names()

PAGE_TABLES = {
    0x01: GENERIC_DESKTOP, 0x02: SIMULATION, 0x06: GENERIC_DEVICE, 0x07: KEYBOARD,
    0x08: LED, 0x0C: CONSUMER, 0x0D: DIGITIZER, 0x85: BATTERY,
}


def page_name(page: int) -> str:
    if page in USAGE_PAGES:
        return USAGE_PAGES[page]
    if 0xFF00 <= page <= 0xFFFF:
        return f"Vendor Defined 0x{page:04X}"
    return f"Unknown Page 0x{page:04X}"


def usage_name(usage: int) -> str:
    """usage is a 32-bit extended usage: (page << 16) | id."""
    page, uid = (usage >> 16) & 0xFFFF, usage & 0xFFFF
    if page == 0x09:
        return "No Button" if uid == 0 else f"Button {uid}"
    if page == 0x0A:
        return f"Instance {uid}"
    table = PAGE_TABLES.get(page)
    if table and uid in table:
        return table[uid]
    if 0xFF00 <= page <= 0xFFFF:
        return f"Vendor 0x{page:04X}:0x{uid:02X}"
    return f"{page_name(page)}:0x{uid:02X}"


AXIS_USAGES = {0x010030, 0x010031, 0x010032, 0x010033, 0x010034, 0x010035, 0x010036,
               0x010037, 0x010038, 0x010040, 0x010041, 0x010042, 0x010043, 0x010044,
               0x010045, 0x010046}


def classify(usage, size: int, is_constant: bool) -> str:
    """Rough capability category for one report element."""
    if is_constant:
        return "padding"
    if usage is None:
        return "undefined"
    page, uid = (usage >> 16) & 0xFFFF, usage & 0xFFFF
    if page == 0x09:
        return "button"
    if page == 0x07:
        return "modifier" if 0xE0 <= uid <= 0xE7 else "key"
    if page == 0x08:
        return "led"
    if page == 0x01:
        if uid == 0x39:
            return "hat"
        if usage in AXIS_USAGES:
            return "axis"
        if 0x90 <= uid <= 0x93:
            return "button"
        if 0x80 <= uid <= 0xB7:
            return "system"
        return "other"
    if page in (0x02, 0x03, 0x04, 0x05):
        return "axis" if size > 1 else "button"
    if page == 0x0C:
        return "consumer"
    if page == 0x0D:
        return "digitizer"
    if page == 0x0F:
        return "force-feedback"
    if page in (0x84, 0x85) or usage == 0x060020:
        return "battery/power"
    if page == 0x20:
        return "sensor"
    if page == 0xF1D0:
        return "fido"
    if 0xFF00 <= page <= 0xFFFF:
        return "vendor"
    return "other"


USB_CLASSES = {
    0x00: "Defined per interface", 0x01: "Audio", 0x02: "Communications (CDC)",
    0x03: "HID", 0x05: "Physical", 0x06: "Image (camera)", 0x07: "Printer",
    0x08: "Mass Storage", 0x09: "Hub", 0x0A: "CDC Data", 0x0B: "Smart Card",
    0x0D: "Content Security", 0x0E: "Video", 0x0F: "Personal Healthcare",
    0x10: "Audio/Video", 0x11: "Billboard", 0x12: "USB Type-C Bridge",
    0xDC: "Diagnostic", 0xE0: "Wireless Controller (e.g. Bluetooth)",
    0xEF: "Miscellaneous", 0xFE: "Application Specific (DFU/IrDA/Test)",
    0xFF: "Vendor Specific",
}


def usb_class_name(cls: int, sub: int = 0, proto: int = 0) -> str:
    name = USB_CLASSES.get(cls, f"Class 0x{cls:02X}")
    if cls == 0x03:
        if sub == 1:
            name += {1: " (Boot Keyboard)", 2: " (Boot Mouse)"}.get(proto, " (Boot)")
    elif cls == 0x02:
        name += {2: " ACM serial", 6: " Ethernet (ECM)", 0x0D: " Network (NCM)"}.get(sub, "")
    elif cls == 0xE0 and sub == 1 and proto == 3:
        name = "Wireless Controller (RNDIS network)"
    elif cls == 0xFE and sub == 1:
        name = "Device Firmware Upgrade (DFU)"
    return name
