# 🏎️ Thrustmaster T150 Force Feedback Bridge for `nfsu2.xyz`

Get real, working **Force Feedback (FFB)** on your **Thrustmaster T150** racing wheel while playing the browser version of *Need for Speed: Underground 2* (`nfsu2.xyz`) on Windows!

---

## 🤔 Why Do I Need This?

When you plug a Thrustmaster T150 into a Windows PC, two things stop `nfsu2.xyz` from moving your wheel's motor:

1. **Index Mismatch:** The T150 numbers its force feedback memory slots starting at `0`, while the game expects them to start at `1`—causing the game to give up on FFB immediately.
2. **Windows Driver Lock:** Windows' Thrustmaster driver blocks web browsers (WebHID) from talking directly to the wheel's motor, and mutes DirectInput if Chrome opens the USB device directly.

**How this project fixes it automatically:**
* **`launch_nfsu2_ffb.py` (PWA Launcher):** Opens `nfsu2.xyz` in a standalone desktop app window and injects `bridge.js` over a direct Chrome DevTools IPC channel—no browser extensions or Chrome security settings tweaks needed.
* **`bridge.js` (Virtual WebHID Shim):** Tricks `nfsu2.xyz` into talking to a *virtual* T150 so Chrome never locks the real USB device, then streams steering forces straight to Python.
* **`t150_ffb_bridge.py` (Windows DirectInput Server):** Receives those forces and sends them to your T150 through Windows' official DirectInput driver.

---

## 📁 Project Files

Make sure all files are in the same folder:

```text
nfsu2-t150-ffb/
├── launch_nfsu2_ffb.py   # Run this to start the FFB bridge + game window
├── t150_ffb_bridge.py    # Entry point for the Windows DirectInput FFB server
├── bridge.js             # Virtual WebHID shim injected into the game
├── ffb_bridge/           # Implementation: app layer + wheels/ hardware layer
├── tests/                # unittest + node:test suites (no wheel needed)
└── README.md
```

### 🧩 How the package is organised

Each file owns one job, so a change in one area does not ripple through the others:

| Module | Responsibility |
| :--- | :--- |
| `ffb_bridge/config.py` | Paths, host/port, CDP binding name and timings — no wheel data |
| `ffb_bridge/state.py` | Thread-safe "what force did the page last ask for" |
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
| `ffb_bridge/wheels/directinput.py` | Finds a wheel and owns its DirectInput constant-force effect |
| `ffb_bridge/wheels/profile.py` | `WheelProfile`: the data that differs between wheels |
| `ffb_bridge/wheels/registry.py` | Known profiles and which attached device to drive |
| `ffb_bridge/wheels/thrustmaster.py` | The T150's numbers — the only model-specific Python file |

### 🎡 Adding another wheel

Wheel support is data, not code branches. To support a new model:

1. Add `ffb_bridge/wheels/<model>.py` with its `WheelProfile` (product-name hints, force range, self-test kick) next to `thrustmaster.py`, and list it in `registry.PROFILES` — earliest entry wins.
2. Add its report layout to the `PROFILES` array at the top of `bridge.js` (USB ids, constant-force report, stop reports, effect slots).
3. If it needs a DirectInput feature no wheel has needed yet (extra axes, a periodic effect), extend `wheels/directinput.py`; nothing else in the project refers to a specific model.

### 🧪 Running the tests

Neither suite needs a wheel, a browser or anything beyond the standard library:

```bash
python -m unittest discover -s tests -v -b   # profiles, selection, motor logic, endpoint, shim contract
node --test "tests/*.test.js"              # the shim against a fake navigator.hid
```

Both suites also run before every commit through `githooks/pre-commit`. Git does not version hook wiring, so enable it once per clone:

```bash
git config core.hooksPath githooks
```

Use `git commit --no-verify` to skip the hook.

The Python tests cover wheel-profile resolution and device selection, force clamping and the acquire retry, the self-test policy, the local HTTP endpoint, and that the Python profile agrees with the shim's copy. The Node tests evaluate `bridge.js` in a VM context and check device impersonation, report decoding, the deadzone, stop reports, effect-slot numbering and motor release. DirectInput itself still needs real hardware to exercise.

---

## 📋 What You Need Before Starting

* **OS:** Windows 10 or Windows 11
* **Wheel:** Thrustmaster T150 with the [official Thrustmaster PC drivers](https://thrustmaster.com) installed
* **Browser:** Google Chrome or Microsoft Edge
* **Python:** [Python 3.8 or newer](https://python.org) *(make sure **"Add Python to PATH"** is checked during install)*
* **One Python Package:** Open Command Prompt or PowerShell and run:
  ```bash
  pip install websockets
  ```

---

## 🎮 How to Play

### Step 1: Set Your Wheel to PC Mode
1. Look at the bottom-right corner of your Thrustmaster T150 wheel base.
2. Make sure the physical sliding switch is set to **`PS3`** (this is PC mode—`PS4` mode will not work properly on PC).
3. Plug the wheel into your PC and wait for it to finish spinning/calibrating.

### Step 2: Launch the Game
1. Open **Command Prompt** or **PowerShell** inside the project folder and run:
   ```bash
   python launch_nfsu2_ffb.py
   ```
2. **Confirmation Kick:** Your T150 will quickly jerk **right** and then **left** to confirm DirectInput is working, and `nfsu2.xyz` will open in a clean borderless app window.
3. **First-Time Only — Connect Your Wheel:** On your very first launch, open **Controls → Controller** on the `nfsu2.xyz` menu, select **B677** in the popup, and click **Connect**. *(The launcher saves a dedicated `.browser_profile` folder, so it will remember your wheel automatically on every future run!)*
4. Jump into Free Roam or a race and start driving!
5. When you close the game window, the launcher automatically shuts down the FFB server and releases your wheel cleanly.

---

## 🎛️ Customizing Force Feedback Strength & Direction

You can tune how the wheel feels by editing the three settings at the top of **`bridge.js`** and restarting the launcher:

```javascript
const INVERT_FORCE = false; // Change to true if the wheel pulls INTO turns instead of centering
const FORCE_GAIN = 0.75;    // Strength multiplier (0.5 = light, 0.75 = balanced, 1.0 = strong)
const DEADZONE_S8 = 3;      // Ignores tiny jitter when driving in a straight line
```

> **Pro Tip (Steering Angle):** By default, the T150 rotates 1080° (3 full turns), which feels slow for an arcade racer like *Underground 2*. Open Windows Run (`Win + R`), type `joy.cpl`, open **Thrustmaster T150 Properties**, and lower the **Rotation Angle** to **270°–360°** for snappy arcade handling!

---

## 🛠️ Troubleshooting

| Problem | Fix |
| :--- | :--- |
| **Wheel doesn't do the right/left test kick on startup** | Make sure the switch on the T150 base is set to **PS3**, close the Windows `joy.cpl` Properties window if it's open, and replug the USB cable. |
| **Game opens, but there is no force feedback while driving** | Click **Controls → Controller** on the `nfsu2.xyz` menu and make sure **B677** is selected and connected. Check the terminal window to verify `[Bridge] Chrome connected!` appeared. |
| **Wheel pulls *into* turns instead of pushing back to center** | Open `bridge.js` and change `const INVERT_FORCE = false;` to `true`, then restart the launcher. |
| **Terminal freezes and stops updating forces** | Avoid clicking inside the PowerShell/Command Prompt text area—Windows Terminal pauses Python whenever text is highlighted. Click the terminal window and press `Esc` or `Enter` to unpause it. |
