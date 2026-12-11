"""
IMU steering wheel -> virtual Xbox 360 controller (for Forza Horizon).

Arduino sends lines like:  Steer:12.5,Throttle:0.0,Brake:34.2
  Steer    -100..100  -> left stick X
  Throttle    0..100  -> right trigger
  Brake       0..100  -> left trigger

Setup (Windows):
  pip install pyserial vgamepad
  (vgamepad installs the ViGEmBus driver on first install; accept the prompt)

Usage:
  python forza_wheel_bridge.py            # auto-detects the Arduino port
  python forza_wheel_bridge.py COM5       # or pass the port yourself

Close the Arduino IDE Serial Plotter/Monitor first, it blocks the port.
"""

import sys
import time

import serial
import serial.tools.list_ports
import vgamepad as vg

BAUD = 115200
TIMEOUT_S = 0.5   # no data for this long -> release all controls


def find_port():
    ports = list(serial.tools.list_ports.comports())
    for p in ports:
        desc = f"{p.description} {p.manufacturer}".lower()
        if any(k in desc for k in ("arduino", "ch340", "usb serial", "usb-serial")):
            return p.device
    if len(ports) == 1:
        return ports[0].device
    print("Could not auto-detect the Arduino. Available ports:")
    for p in ports:
        print(f"  {p.device}: {p.description}")
    print("Run again with the port name, e.g.  python forza_wheel_bridge.py COM5")
    sys.exit(1)


def parse(line):
    values = dict(part.split(":") for part in line.strip().split(","))
    return float(values["Steer"]), float(values["Throttle"]), float(values["Brake"])


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else find_port()
    pad = vg.VX360Gamepad()

    print(f"Opening {port} at {BAUD} baud...")
    ser = serial.Serial(port, BAUD, timeout=0.1)

    # Opening the port resets the Uno, which then calibrates for ~1.5 s.
    print("Hold the board in your neutral wheel position (calibrating)...")
    time.sleep(3)
    ser.reset_input_buffer()
    print("Running. Press Ctrl+C to stop.")

    last_data = time.time()
    try:
        while True:
            line = ser.readline()
            if not line:
                if time.time() - last_data > TIMEOUT_S:
                    pad.reset()
                    pad.update()
                continue

            # Drain the buffer and use the newest line to avoid lag.
            while ser.in_waiting:
                newer = ser.readline()
                if newer:
                    line = newer

            try:
                steer, thr, brk = parse(line.decode("ascii", errors="ignore"))
            except (ValueError, KeyError):
                continue  # partial or garbled line

            last_data = time.time()
            pad.left_joystick_float(
                x_value_float=clamp(steer / 100.0, -1.0, 1.0), y_value_float=0.0
            )
            pad.right_trigger_float(value_float=clamp(thr / 100.0, 0.0, 1.0))
            pad.left_trigger_float(value_float=clamp(brk / 100.0, 0.0, 1.0))
            pad.update()
    except KeyboardInterrupt:
        pass
    finally:
        pad.reset()
        pad.update()
        ser.close()
        print("Stopped.")


if __name__ == "__main__":
    main()
