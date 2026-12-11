"""
IMU steering wheel -> virtual Xbox 360 gamepad on Linux (uinput), for testing.

Arduino sends lines like:  Steer:12.5,Throttle:0.0,Brake:34.2
  Steer    -100..100  -> left stick X  (ABS_X)
  Throttle    0..100  -> right trigger (ABS_RZ)
  Brake       0..100  -> left trigger  (ABS_Z)

Setup (Ubuntu 22.04):
  sudo apt install python3-evdev python3-serial joystick jstest-gtk
  sudo modprobe uinput

Usage:
  sudo python3 forza_wheel_bridge_linux.py              # auto-detect Arduino
  sudo python3 forza_wheel_bridge_linux.py /dev/ttyACM0 # or give the port
  sudo python3 forza_wheel_bridge_linux.py --demo       # no Arduino, fake sweep

Then check the result with:  jstest-gtk   or   https://hardwaretester.com/gamepad
(close the Arduino Serial Plotter first, it blocks the port)
"""

import math
import sys
import time

import serial
import serial.tools.list_ports
from evdev import AbsInfo, UInput, ecodes as e

BAUD = 115200
TIMEOUT_S = 0.5   # no data for this long -> release all controls

CAPABILITIES = {
    e.EV_KEY: [
        e.BTN_A, e.BTN_B, e.BTN_X, e.BTN_Y, e.BTN_TL, e.BTN_TR,
        e.BTN_SELECT, e.BTN_START, e.BTN_MODE, e.BTN_THUMBL, e.BTN_THUMBR,
    ],
    e.EV_ABS: [
        (e.ABS_X,  AbsInfo(0, -32768, 32767, 16, 128, 0)),
        (e.ABS_Y,  AbsInfo(0, -32768, 32767, 16, 128, 0)),
        (e.ABS_Z,  AbsInfo(0, 0, 255, 0, 0, 0)),
        (e.ABS_RX, AbsInfo(0, -32768, 32767, 16, 128, 0)),
        (e.ABS_RY, AbsInfo(0, -32768, 32767, 16, 128, 0)),
        (e.ABS_RZ, AbsInfo(0, 0, 255, 0, 0, 0)),
    ],
}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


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
    print("Run again with the port, e.g.  sudo python3 forza_wheel_bridge_linux.py /dev/ttyACM0")
    sys.exit(1)


def parse(line):
    values = dict(part.split(":") for part in line.strip().split(","))
    return float(values["Steer"]), float(values["Throttle"]), float(values["Brake"])


def send(ui, steer, thr, brk):
    ui.write(e.EV_ABS, e.ABS_X, int(clamp(steer / 100.0, -1.0, 1.0) * 32767))
    ui.write(e.EV_ABS, e.ABS_RZ, int(clamp(thr / 100.0, 0.0, 1.0) * 255))
    ui.write(e.EV_ABS, e.ABS_Z, int(clamp(brk / 100.0, 0.0, 1.0) * 255))
    ui.syn()


def run_demo(ui):
    print("Demo mode: steering sweeps, then throttle, then brake. Ctrl+C to stop.")
    t0 = time.time()
    while True:
        t = time.time() - t0
        phase = int(t // 4) % 3
        wave = math.sin((t % 4) / 4 * 2 * math.pi)
        if phase == 0:
            send(ui, wave * 100, 0, 0)
        elif phase == 1:
            send(ui, 0, (wave + 1) * 50, 0)
        else:
            send(ui, 0, 0, (wave + 1) * 50)
        time.sleep(0.01)


def run_serial(ui, port):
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
                    send(ui, 0, 0, 0)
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
            send(ui, steer, thr, brk)
    finally:
        ser.close()


def main():
    args = sys.argv[1:]
    demo = "--demo" in args
    args = [a for a in args if a != "--demo"]

    try:
        ui = UInput(
            CAPABILITIES,
            name="Microsoft X-Box 360 pad",
            vendor=0x045E,
            product=0x028E,
            version=0x0110,
            bustype=e.BUS_USB,
        )
    except PermissionError:
        print("Permission denied on /dev/uinput. Run with sudo, and make sure")
        print("the module is loaded:  sudo modprobe uinput")
        sys.exit(1)

    print("Virtual gamepad created.")
    time.sleep(1)  # let the system register the device

    try:
        if demo:
            run_demo(ui)
        else:
            run_serial(ui, args[0] if args else find_port())
    except KeyboardInterrupt:
        pass
    finally:
        send(ui, 0, 0, 0)
        ui.close()
        print("Stopped.")


if __name__ == "__main__":
    main()
