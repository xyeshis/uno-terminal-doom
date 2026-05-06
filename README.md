# MiniOS Doom Terminal

Doom-like ASCII FPS for `Python terminal`, controlled by `Arduino Uno` over `COM` serial.

This project is focused on squeezing practical performance from Arduino Uno as an input controller while rendering gameplay on PC terminal.

## Features

- Fast binary serial protocol (`0xA5 + bitmask`) between Uno and Python
- WASD movement, strafe, rotation, shooting, exit button
- Raycasting 3D view in terminal (ASCII renderer)
- Enemies with chase behavior, damage and kill score
- HUD with HP, score, enemies alive, FPS
- Minimap, weapon flash effect, restart after death
- Keyboard fallback (can run even without Arduino connected)

## Tech Stack

- `Arduino Uno (ATmega328P)`
- `Python 3.10+`
- `pyserial`

## Project Structure

- `terminal_doom.py` - game runtime, renderer, serial parser, gameplay logic
- `arduino_uno_controller.ino` - firmware for Uno controller
- `requirements.txt` - Python dependencies

## Wiring (Uno)

Connect each button as `pin -> button -> GND` (internal pull-up enabled):

- `D2` -> `W` (forward)
- `D3` -> `A` (strafe left)
- `D4` -> `S` (backward)
- `D5` -> `D` (strafe right)
- `D6` -> `Q` (turn left)
- `D7` -> `E` (turn right)
- `D8` -> `F` (fire)
- `D9` -> `X` (exit)

## Getting Started

### 1) Flash Arduino firmware

Open `arduino_uno_controller.ino` in Arduino IDE and upload to Uno.

Firmware serial settings:

- baud rate: `250000`
- packet format: `[0xA5][mask]`

### 2) Install Python dependencies

```powershell
pip install -r requirements.txt
```

### 3) Run game

```powershell
python terminal_doom.py COM7
```

If your board is on another port:

```powershell
python terminal_doom.py COM5
```

## Controls

- `W A S D` - move/strafe
- `Q E` - rotate
- `F` - fire
- `R` - restart after death
- `X` - exit

You can use keyboard directly, or buttons from Uno, or both.

## Performance Notes

- The renderer auto-fits terminal size. Smaller terminal window = higher FPS.
- Serial protocol is optimized for low overhead (state mask instead of text spam).
- If game feels heavy, reduce terminal size and close other CPU-heavy apps.

## Limitations

- This is a Doom-like project, not an exact vanilla Doom engine port.
- Exact Doom on Uno is impossible due to RAM/Flash/CPU limits of ATmega328P.

## Roadmap

- More enemy types and attacks
- Pickups (ammo/health)
- Level progression and map packs
- Optional color themes and richer HUD

## License

MIT License. See `LICENSE`.
