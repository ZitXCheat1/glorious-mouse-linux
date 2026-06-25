# Glorious Mouse Linux

A Python GUI configurator for **Glorious Model O / Model D** (and Dream Machines DM5) gaming mice on Linux.

Same functionality and protocol as [gloriousctl](https://github.com/enkore/gloriousctl) by Marian Beermann — rewritten as a native desktop app with the same look and feel as the official Glorious software.

![screenshot](screenshot.png)

---

## Features

| Feature | Detail |
|---|---|
| 6 DPI profiles | Enable/disable, set value 100–12 000, set per-slot LED color |
| Active DPI slot | Pick which profile is active |
| 9 RGB effects | Off, Glorious, Single, Breathing, 7-Color Breathing, Single Breathing, Tail, Rave, Wave |
| Brightness & Speed | Per-effect sliders |
| Effect colors | Full RGB color picker for each color slot |
| Debounce time | 4–16 ms (even values) |
| Lift-off distance | 2 mm or 3 mm |
| Battery status | Wireless models — level, charging state, voltage |
| Firmware version | Shown on connect |
| DPI listen mode | Real-time DPI profile change events from mouse hardware |

## Supported Devices

| Mouse | VID | PID |
|---|---|---|
| Glorious Model D | 258A | 0033 |
| Glorious Model O / O- | 258A | 0036 |
| Dream Machines DM5 | 258A | 0027 |

Other Sinowealth-based mice may work — these all share the same firmware protocol.

---

## Installation

### 1. Install Python dependency

```bash
pip install hid
# or (Debian / Ubuntu):
sudo apt install python3-hid libhidapi-hidraw0
```

### 2. Udev rule — access without sudo (one-time)

```bash
echo 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="258a", MODE="0666"' \
     | sudo tee /etc/udev/rules.d/99-glorious.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

### 3. Run

```bash
python3 gloriousctl_gui.py
```

---

## Usage

1. Plug in your mouse and launch the app — it auto-detects and reads the config.
2. Edit settings across the tabs: **Performance**, **Lighting**, **Advanced**.
3. Click **APPLY** to write to the mouse's EEPROM.
4. Click **LISTEN** to watch real-time DPI profile changes as you press the DPI button.

> ⚠️ This modifies the mouse's flash/EEPROM. While tested on the Model D, always keep the original firmware in mind. Use at your own risk.

---

## Protocol

Based on reverse engineering of the Sinowealth HID protocol documented in [gloriousctl.c](https://github.com/enkore/gloriousctl/blob/master/gloriousctl.c). The 520-byte config blob is parsed using the same field offsets from the original C packed struct.

## License

EUPL-1.2 — same as the original gloriousctl.

Credit: [Marian Beermann (enkore)](https://github.com/enkore/gloriousctl) for the original reverse engineering.
