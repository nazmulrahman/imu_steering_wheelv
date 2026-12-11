# IMU Motion Steering Wheel

Play driving games such as Forza Horizon 5/6 by holding an Arduino + IMU board like a steering wheel.

- Rotate the board like a wheel to steer, proportionally.
- Tilt the top away from you for throttle, toward you for brake. Both are proportional.
- A free zone between gas and brake means a shaky hand doesn't trigger either.

## Status

| Part | State |
|---|---|
| Arduino sketch (IMU, filters, Serial Plotter output) | Working and tuned |
| Linux test bridge (virtual gamepad via uinput) | Written, pending test on Ubuntu |
| Windows bridge (virtual Xbox 360 via ViGEmBus) | Written, pending test in Forza |
| In-game tuning | Not started |

## Architecture

```
 +------------------+   I2C    +-----------+   USB serial   +-----------------+
 | Adafruit 9-DOF   | -------> | Arduino   | -------------> | PC bridge       |
 | LSM303DLHC accel |          | Uno       | Steer:..,      | (Python)        |
 | L3GD20 gyro      |          | filters   | Throttle:..,   | parse + scale   |
 +------------------+          | + mapping | Brake:..       +--------+--------+
                               +-----------+                         |
                                                                     v
                                                          Virtual Xbox 360 pad
                                                     (ViGEmBus on Windows,
                                                      uinput on Linux)
                                                                     |
                                                                     v
                                                          Game (Forza / tester)
```

**Why a PC bridge?** The Uno cannot act as a USB gamepad by itself. It streams values over serial, and a Python script turns them into a virtual controller that the game sees as a real Xbox 360 pad.

### Signal processing (on the Arduino)

1. Read accelerometer (0x19) and gyroscope (0x6B) over I2C.
2. Compute the wheel angle from gravity using `atan2(ax, ay)`, and the tilt angle using `atan2(az, sqrt(ax² + ay²))`.
3. Fuse with the gyro in a complementary filter (`ALPHA = 0.98`) for stable angles.
4. Subtract the neutral pose captured at power-on (about 1.5 s calibration).
5. Apply the steering deadzone, scale and response curve, and the gas/brake free zone.
6. Low-pass smooth the outputs (`SMOOTH = 0.15`) and print them.

Yaw and the magnetometer are not used.

### Serial protocol

One line per sample at 115200 baud, about 100 Hz:

```
Steer:12.50,Throttle:0.00,Brake:34.20
```

This format also plots as three traces in the Arduino IDE Serial Plotter.

| Field | Range | Gamepad output |
|---|---|---|
| Steer | -100 to 100 | Left stick X |
| Throttle | 0 to 100 | Right trigger |
| Brake | 0 to 100 | Left trigger |

## Hardware

- Arduino Uno
- Adafruit 9-DOF IMU (LSM303DLHC accel/mag + L3GD20 gyro)
- USB cable
- Optional: breadboard, a wheel-shaped mount for the board

### Wiring

| IMU | Uno |
|---|---|
| VIN | 5V |
| GND | GND |
| SDA | A4 |
| SCL | A5 |
| GIN, LIN | not connected |

### Holding orientation

Hold the board upright like a wheel, face toward you, pin header facing down. If steering reads backwards, set `FLIP = -1` in the sketch, or flip `STEER_SIGN` or `PITCH_SIGN` for a single axis.

## Control mapping

| Motion | Result |
|---|---|
| Rotate clockwise | Steer right |
| Rotate counter-clockwise | Steer left |
| Tilt top away from you | Throttle |
| Tilt top toward you | Brake |
| Stay within the free zone | No gas, no brake |

Forza's default controller layout already uses left stick for steering, RT for accelerate and LT for brake.

## Tuning

Constants at the top of the Arduino sketch:

| Constant | Meaning | Current |
|---|---|---|
| `ALPHA` | Complementary filter, higher trusts the gyro more | 0.98 |
| `SMOOTH` | Output low-pass, lower is smoother but laggier | 0.15 |
| `STEER_DEAD` | Steering deadzone in degrees | 5 |
| `STEER_MAX` | Rotation for full lock in degrees | about 90 |
| `PITCH_FREE` | Free zone either side of neutral, in degrees | 12 |
| `PITCH_MAX` | Tilt for full gas or brake, in degrees | 40 |
| `STEER_SIGN`, `PITCH_SIGN` | Direction flips | `PITCH_SIGN = -1` |

The steering mapping is `applyDead(angle, STEER_DEAD) / (STEER_MAX - STEER_DEAD) * 100`, clamped to ±100, with a squared response curve so small rotations give small steering.

## Files

| File | Purpose |
|---|---|
| Arduino sketch (`.ino`) | IMU reading, filtering, mapping, serial output |
| `bridge_win.py` | Windows bridge using `vgamepad` and ViGEmBus |
| `bridge_linux.py` | Linux bridge using `python-evdev` and uinput, with a `--demo` mode |

## Dependencies

**Arduino**
- Arduino IDE
- `Wire` library (built in), no other libraries needed

**Windows bridge**
- Python 3
- `pip install pyserial vgamepad`
- ViGEmBus driver (installed with `vgamepad`, accept the prompt)

**Linux bridge (Ubuntu 22.04)**
- `sudo apt install python3-evdev python3-serial joystick jstest-gtk`
- `sudo modprobe uinput`

## Run guide

### 1. Flash and check the Arduino

1. Wire the IMU as above and upload the sketch.
2. Open Tools, then Serial Plotter, at 115200 baud.
3. Keep the board still in your neutral pose for the first 1.5 s after power-on.
4. Rotate and tilt, and confirm three traces behave as in the control mapping table.
5. Close the Serial Plotter. It blocks the serial port.

### 2. Test on Linux (no game needed)

```bash
sudo modprobe uinput
sudo python3 bridge_linux.py --demo     # fake sweep, no Arduino
sudo python3 bridge_linux.py            # real board
sudo python3 bridge_linux.py /dev/ttyACM0   # if auto-detect fails
```

Check it with `jstest-gtk`, or open `hardwaretester.com/gamepad` in a browser and move the board once to wake the gamepad.

### 3. Play on Windows

```bat
pip install pyserial vgamepad
python bridge_win.py
python bridge_win.py COM5
```

1. Run the script and hold neutral for the first 3 s (the Uno resets and recalibrates when the port opens).
2. Optionally confirm in `joy.cpl` that a controller appears and responds.
3. Start Forza and drive.

Press Ctrl+C to stop. The bridge also releases all controls if serial data stops for half a second.

## Troubleshooting

| Problem | Fix |
|---|---|
| Port busy or permission error | Close the Serial Plotter and Monitor. On Linux, add your user to `dialout` or use `sudo`. |
| `/dev/uinput` permission denied | Run with `sudo` and `sudo modprobe uinput`. |
| Steering reversed | Flip `STEER_SIGN` or set `FLIP = -1`. |
| Gas and brake reversed | Flip `PITCH_SIGN`. |
| Steering too sensitive | Raise `STEER_MAX` and `STEER_DEAD`. |
| Output jumps on slow rotation | Check the gyro Z sign in the filter. |
| Drifting or off-centre at rest | Power-cycle and hold neutral during calibration. |
| Gas/brake triggers on a shaky hand | Raise `PITCH_FREE` or `SMOOTH` smaller. |
| Forza does not see a controller | Check `joy.cpl` and that ViGEmBus is installed. |

## Next steps

- Test the Linux bridge, then the Windows bridge in Forza.
- Tune sensitivity in game.
- Possible additions: a recenter or calibration button, buttons for gear shifts, ESP32 Bluetooth for a wireless version, or an Arduino Leonardo / Pro Micro as a native USB gamepad (no PC bridge needed).
