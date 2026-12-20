# Thrustmaster T150 Force Feedback Bridge for `nfsu2.xyz`

Play the browser version of *Need for Speed: Underground 2* (`nfsu2.xyz`) on Windows with real force feedback on a **Thrustmaster T150** racing wheel.

The wheel pushes back when you steer, like a real steering wheel. Windows and the game do not do this for the T150 out of the box, so this tool fills the gap.

---

## Why Do I Need This?

When you plug a T150 into a Windows PC, three things stop `nfsu2.xyz` from moving the wheel's motor:

1. **Model list:** The game's built-in force feedback only drives a fixed list of wheel ids. The T150 (`044f:b677`) is not on that list, so the page never starts its motor.
2. **Protocol change:** The current game build talks to Thrustmaster wheels with output report `0x60`, not the older report `13`. A helper that only knows report `13` sends no force.
3. **Windows driver lock:** Windows' Thrustmaster driver blocks browsers (WebHID) from using the motor directly. It also turns off DirectInput if Chrome opens the USB device itself.

This project fixes all three automatically:

* **`launch_nfsu2_ffb.py` (launcher):** Starts the bridge server, opens `nfsu2.xyz` in its own Chrome app window, and injects `bridge.js` into the page. It uses Chrome's built-in debugging channel, so you do not need browser extensions or Chrome security changes.
* **`bridge.js` (shim):** Runs in the page. It tells the game the wheel is a supported Thrustmaster model (`044f:b66d`), declares the `0x60` force report, reads the game's force commands, and sends them to Python. Chrome never opens the real USB device, so DirectInput keeps control of the motor.
* **`t150_ffb_bridge.py` (DirectInput server):** Receives the force values and drives the T150 through Windows' DirectInput driver.

---

## What You Need Before Starting

* **OS:** Windows 10 or Windows 11
* **Wheel:** Thrustmaster T150 with the [official Thrustmaster PC drivers](https://thrustmaster.com) installed
* **Browser:** Google Chrome or Microsoft Edge
* **Python:** [Python 3.8 or newer](https://python.org), with **"Add Python to PATH"** checked during install
* **One Python package:** open Command Prompt or PowerShell and run:
  ```bash
  pip install websockets
  ```
  The launcher and the debug tool need it. The bridge server (`t150_ffb_bridge.py`) runs on its own without it.
* **Node.js (optional):** needed only to run the shim tests in `tests/`.

---

## How to Play

### Step 1: Set Your Wheel to PC Mode

1. Look at the bottom-right corner of your Thrustmaster T150 wheel base.
2. Set the physical sliding switch to **`PS3`**. This is PC mode. `PS4` mode does not work correctly on a PC.
3. Plug the wheel into your PC and wait for it to finish spinning and calibrating.

> **Safety note:** The wheel moves on its own during the startup test and while you play. Keep hands, cables and objects clear of the wheel during the test kick.

### Step 2: Launch the Game

1. Start the launcher. Double-click **`Launch_NFSU2.bat`**, or open Command Prompt or PowerShell in the project folder and run:
   ```bash
   python launch_nfsu2_ffb.py
   ```
2. **Confirmation kick:** The T150 jerks **right** and then **left** to confirm that DirectInput works. The game opens in its own borderless app window.
3. **First time only: connect your wheel.** Open **Controls** in the `nfsu2.xyz` menu, set the wheel up, and click **Turn on** under **Force feedback**. If Chrome asks which device to use, pick the **Thrustmaster T150** and allow it.
   The launcher saves a dedicated `.browser_profile` folder, so it remembers your wheel on future runs.
   The terminal must print `[Launcher] FFB shim active in the game page.` before you play. Without that line, the page sees the real wheel id `044f:b677`, and the game's own drivers refuse the T150. The shim shows the game `044f:b66d` instead, and it changes the gamepad id to match, because the game looks up one from the other. A wheel setup saved under the old id is copied to the new id automatically.
4. Go to Free Roam or a race and start driving.
5. Close the game window when you finish. The launcher stops the FFB server and releases the wheel.

### Step 3: Another Site

`launch_nfsmw_ffb.py` opens `https://nfsrevived.com/mw/` (NFS Most Wanted) with the same bridge and shim. Run `python launch_nfsmw_ffb.py` or double-click `Launch_NFSMW.bat`. It keeps its own `.browser_profile_mw` folder, so Chrome asks once for the wheel on that site. To add another site, add an entry to `config.GAMES` and a small entry script that calls `launcher.main("<key>")`.

---

## Customizing Force Feedback Strength and Direction

You can tune how the wheel feels by editing the three tuning lines at the top of **`bridge.js`**, then restarting the launcher:

```javascript
const INVERT_FORCE = false; // Change to true if the wheel pulls INTO turns instead of centering
const FORCE_GAIN = 0.75;    // Strength multiplier (0.5 = light, 0.75 = balanced, 1.0 = strong)
const DEADZONE_S8 = 3;      // Ignores tiny jitter when driving in a straight line
```

`FORCE_GAIN` scales both the steering force and the road-surface vibration.

Do not edit the other two constants at the top of `bridge.js`, `BRIDGE_URL` and `BINDING_NAME`. The launcher sets the URL for the port the bridge opened, and the binding name must match `ffb_bridge/config.py`.

> **Pro Tip (Steering Angle):** By default, the T150 rotates 1080 degrees (3 full turns), which feels slow for an arcade racer like *Underground 2*. Open Windows Run (`Win + R`), type `joy.cpl`, open **Thrustmaster T150 Properties**, and lower the **Rotation Angle** to **270-360 degrees** for snappy arcade handling!

---

## Troubleshooting

| Problem | Fix |
| :--- | :--- |
| **Wheel doesn't do the right/left test kick on startup** | Make sure the switch on the T150 base is set to **PS3**, close the Windows `joy.cpl` Properties window if it's open, and replug the USB cable. |
| **Game opens, but there is no force feedback while driving** | Check the terminal printed `[Launcher] FFB shim active in the game page.`. If it printed `ERROR`, the shim is not in the page. If it printed the shim line, open **Controls** and confirm the wheel picked in Chrome's prompt and **Force feedback** is on. For the game's own reason, run `python tools/cdp_debug.py console -s 20 -f "[ff]"`: a working wheel logs `Thrustmaster: report 0x60`, while `HID PID` and `the wheel did not take force feedback` mean the shim was not active. |
| **`Error: 127.0.0.1:9222 is already in use`** | Another Chrome window or debugger owns the launcher's debug port. Close it, or close the extra Chrome completely, then run the launcher again. |
| **Wheel pulls *into* turns instead of pushing back to center** | Open `bridge.js` and change `const INVERT_FORCE = false;` to `true`, then restart the launcher. |
| **Terminal freezes and stops updating forces** | Avoid clicking inside the PowerShell/Command Prompt text area; Windows Terminal pauses Python whenever text is highlighted. Click the terminal window and press `Esc` or `Enter` to unpause it. |

---

## Words Used in This Guide

| Word | Simple meaning |
| :--- | :--- |
| Force feedback (FFB) | The wheel pushes back against your hands. |
| DirectInput | The Windows system that lets a program control a gaming device, including the wheel motor. |
| WebHID | The browser feature that lets a web page talk to USB devices such as the wheel. |
| HID report | A small packet of bytes that a USB device sends or receives. The game sends force in report `0x60`. |
| Shim | A small script between the game and the real wheel that translates messages in both directions. |
| Launcher | The Python script that starts everything and opens the game window. |
| CDP (Chrome DevTools Protocol) | Chrome's control channel. The launcher uses it to inject the shim and receive the shim's force calls. |
| App window | A Chrome window that shows only the game page, with no tabs or address bar. |
| HID PID | A generic force feedback standard. The game falls back to it when the Thrustmaster driver is not matched. |

---

## Configure it with `.env`

Copy `.env.example` to `.env` and edit. The shell environment wins over `.env`, so one run can differ: `FFB_PORT=9000 python launch_nfsu2_ffb.py`.

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `FFB_HOST` | `127.0.0.1` | Loopback address the bridge binds. |
| `FFB_PORT` | `8765` | First port the bridge tries. |
| `FFB_AUTO_PORT` | `1` | Take the next free port when `FFB_PORT` is busy. |
| `FFB_PORT_TRIES` | `20` | How many ports above `FFB_PORT` to try. |
| `FFB_FORCE_PATH` | `/ffb` | Path the shim posts to. |
| `FFB_DEBUG_PORT` | `9222` | Chrome remote debugging port. |
| `FFB_GAME_URL_NFSU2`, `FFB_GAME_URL_NFSMW` | the two game pages | Site each launcher opens. |
| `FFB_DEFAULT_GAME` | `nfsu2` | Game used when a script calls `launcher.main()` with no argument. The two launchers name their game. |
| `FFB_BROWSER` | empty | Full path to `chrome.exe` or `msedge.exe`. Empty means search. |
| `FFB_BROWSER_ARGS` | empty | Extra browser flags, space separated. |
| `FFB_FORCE_HOLD_WINDOW`, `FFB_FORCE_REFRESH_INTERVAL`, `FFB_TICK_INTERVAL` | `0.035`, `0.15`, `0.016` | Force timing, in seconds. |

A busy bridge port does not stop a session. The bridge climbs to the next free port, writes it to `.ffb_port`, and the launcher points the injected shim at that port. Force strength, inversion and the deadzone stay at the top of `bridge.js`, because the page needs those values.

---

## For Developers

The sections below matter only if you want to change the code. For the layer map, the numbered invariants and the wheel contract, read `ARCHITECTURE.md`.

### Project Files

Keep this folder structure:

```text
nfsu2-t150-ffb/
+-- launch_nfsu2_ffb.py   # Run this to start the FFB bridge + nfsu2.xyz window
+-- Launch_NFSU2.bat      # Double-click launcher for nfsu2.xyz
+-- launch_nfsmw_ffb.py   # Same bridge, for nfsrevived.com/mw/
+-- Launch_NFSMW.bat      # Double-click launcher for Most Wanted
+-- t150_ffb_bridge.py    # Entry point for the Windows DirectInput FFB server
+-- bridge.js             # Virtual WebHID shim injected into the game
+-- .env.example          # Settings template; copy to .env to change defaults
+-- ffb_bridge/           # Implementation: app layer + wheels/ hardware layer
+-- tests/                # unittest + node:test suites (no wheel needed)
+-- tools/cdp_debug.py    # Script the running game page over Chrome DevTools
+-- DEBUGGING.md          # Debug session tool and chrome-devtools-mcp setup
+-- ARCHITECTURE.md       # Layer map, invariants and wheel contract
+-- README.md
```

### How the package is organised

Each file owns one job, so a change in one area does not ripple through the others:

| Module | Responsibility |
| :--- | :--- |
| `ffb_bridge/config.py` | Paths, host/port, CDP binding name and timings (no wheel data), read from `.env` |
| `ffb_bridge/ports.py` | Port candidates, the free-port probe and the `.ffb_port` file |
| `ffb_bridge/state.py` | Thread-safe "what force and wave did the page last ask for" |
| `ffb_bridge/control.py` | The loop that pushes state to the wheel and keeps it alive |
| `ffb_bridge/server.py` | The local HTTP endpoint the shim/relay posts to |
| `ffb_bridge/bridge.py` | Wires wheel + state + server together (`t150_ffb_bridge.py` calls this) |
| `ffb_bridge/browser.py` | Locates Chrome/Edge and builds the app-window arguments |
| `ffb_bridge/cdp.py` | Chrome DevTools client, shim injection and force relay |
| `ffb_bridge/launcher.py` | Orchestrates bridge process + game window (`launch_nfsu2_ffb.py` calls this) |

Everything that talks to a wheel sits behind one seam, `ffb_bridge/wheels/`:

| Module | Responsibility |
| :--- | :--- |
| `ffb_bridge/wheels/winapi.py` | ctypes structures, GUIDs, vtable lookup, hidden message window |
| `ffb_bridge/wheels/directinput.py` | Finds a wheel and owns its DirectInput constant-force and periodic effects |
| `ffb_bridge/wheels/profile.py` | `WheelProfile`: the data that differs between wheels |
| `ffb_bridge/wheels/registry.py` | Known profiles and which attached device to drive |
| `ffb_bridge/wheels/thrustmaster.py` | The T150's numbers; the only model-specific Python file |

### Adding another wheel

Wheel support is data, not code branches. To support a new model:

1. Add `ffb_bridge/wheels/<model>.py` with its `WheelProfile` (product-name hints, force range, self-test kick) next to `thrustmaster.py`.
2. Add its report layout to the `PROFILES` array at the top of `bridge.js` (USB ids, `impersonate`, `descriptor`, `maxForce`, `effectReport`, stop reports, effect slots).
3. Register the profile in `registry.PROFILES`, ordered by preference: earliest entry wins. Never register a half-finished profile. An unknown wheel already works through `DEFAULT_PROFILE`, so a partial profile would take a device it cannot drive.
4. Add its row to the module tables in this README.
5. Run both suites. `ShimContractTest` tells you when the two halves disagree.

If the new wheel needs a DirectInput feature that no wheel has needed yet (extra axes, a periodic effect), extend `wheels/directinput.py`, and `wheels/winapi.py` for new constants. Nothing else in the project refers to a specific model.

### Running the tests

Neither suite needs a wheel or a browser. The Python suite uses only the standard library. The shim suite needs Node.js with its built-in test runner.

```bash
python -m unittest discover -s tests -v -b   # profiles, selection, motor logic, endpoint, shim contract
node --test "tests/*.test.js"              # the shim against a fake navigator.hid
```

Both suites also run before every commit through `githooks/pre-commit`. Git does not version hook wiring, so enable it once per clone:

```bash
git config core.hooksPath githooks
```

Use `git commit --no-verify` to skip the hook.

The Python tests cover wheel-profile resolution and device selection, force and wave clamping and the acquire retry, the self-test policy, the local HTTP endpoint, and that the Python profile agrees with the shim's copy. The Node tests evaluate `bridge.js` in a VM context and check device impersonation, game identity, report decoding, the wave path, the deadzone, stop reports, effect-slot numbering and motor release. DirectInput itself still needs real hardware to exercise.

### Debugging the game runtime

The launcher already opens Chrome with a debug port, so an agent can inspect the live page. Start the game, then attach from another terminal:

```bash
python tools/cdp_debug.py start
python tools/cdp_debug.py doctor
python tools/cdp_debug.py console -s 20 -f "[ff]"
```

`tools/cdp_debug.py` needs `websockets`. It can also evaluate JavaScript, list HID devices and gamepads, take screenshots and open an interactive console. `DEBUGGING.md` documents every command, the force-injection recipes, and the `.mcp.json` setup for Google's chrome-devtools-mcp server.
