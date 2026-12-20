# Debugging the game runtime

The launcher already opens Chrome with `--remote-debugging-port=9222` and the
dedicated `.browser_profile`, so every tool below attaches to the same page the
game runs in. Start a debug session before investigating, not after.

## Session tool

`tools/cdp_debug.py` is the default. It needs `websockets`, which the launcher
already installs.

Start the game as usual in one terminal:

```bash
python launch_nfsu2_ffb.py
```

Attach from another terminal:

```bash
python tools/cdp_debug.py start
python tools/cdp_debug.py doctor
python tools/cdp_debug.py console -s 20 -f "[ff]"
python tools/cdp_debug.py hid
python tools/cdp_debug.py eval "document.title"
```

To let the tool start its own debug Chrome, with the shim injected, run:

```bash
python tools/cdp_debug.py start --launch --shim --navigate
```

`start --game nfsmw` uses the Most Wanted URL and profile instead of the default. The bridge must already be running for the shim to reach the wheel; start
`python t150_ffb_bridge.py` in another terminal first. The tool writes the
target to `.freebuff/cdp_session.json`, which git ignores.

| Command | What it does |
| :--- | :--- |
| `start` | Attach to the debug port, optionally launch Chrome, inject the shim and navigate. |
| `doctor` | Print the page URL, bundle build hash, shim marker, wheel storage keys, gamepads and HID availability. |
| `hid` | Print every HID device and gamepad the page sees, with vendor and product ids. |
| `console -s N -f TEXT` | Print console and exception events for N seconds, filtered by TEXT. |
| `eval JS` | Evaluate one expression with promises awaited and the value returned. |
| `shell` | Interactive JavaScript console against the page. |
| `shot FILE` | Save a PNG screenshot. |
| `reload` | Reload the page. |

## Recipes

**Is the shim in the page?** `doctor` prints `shim: true` when `bridge.js` ran. If `shim` is false, the
game sees the real `044f:b677`, falls back to HID PID and its own log ends
with `the wheel did not take force feedback`.

**Why is force feedback off?** Run `console -s 20 -f "[ff]"` while turning force
feedback on in Controls. The game's own driver logs the reason: a missing
driver, a report shape, or `forces on`. `Thrustmaster: report 0x60` means the
shim's identity and descriptor were accepted; `HID PID` means they were not.

**Which wheel identity does the page see?** `doctor` shows the gamepad id the
game stores, and `hid` shows the virtual HID device. Both must expose the same
vendor and product ids, because the game looks the HID device up by the gamepad
id. The shim deliberately reports `044f:b66d` while the attached wheel is a
T150 (`044f:b677`).

**Send a constant force by hand.** This bypasses the game and exercises the
shim and the Python actuator:

```bash
python tools/cdp_debug.py eval "navigator.hid.getDevices().then(d => d[0].sendReport(0x60, new Uint8Array([0,1,10,1,192])))"
```

`1,192` is -16383 little-endian, full force one way. Send zeros to stop:

```bash
python tools/cdp_debug.py eval "navigator.hid.getDevices().then(d => d[0].sendReport(0x60, new Uint8Array([0,1,137,0])))"
```

**Send a road vibration by hand.** Slot 3 is the sine wave, slot 2 the square
wave. Command 14 sets magnitude (unsigned 16-bit, 0..32764) and period (ms):

```bash
python tools/cdp_debug.py eval "navigator.hid.getDevices().then(d => d[0].sendReport(0x60, new Uint8Array([0,3,14,15,255,127,0,0,0,0,50,0])))"
python tools/cdp_debug.py eval "navigator.hid.getDevices().then(d => d[0].sendReport(0x60, new Uint8Array([0,3,137,1])))"
```

`255,127` is 32767, almost full wave magnitude, with a 50 ms period. The sine
slot maps to `sine`, the square slot to `square`. Stop it with:

```bash
python tools/cdp_debug.py eval "navigator.hid.getDevices().then(d => d[0].sendReport(0x60, new Uint8Array([0,3,137,0])))"
```

## Chrome DevTools MCP

Agents with MCP support can use Google's `chrome-devtools-mcp` against the same
debug port. The repository ships `.mcp.json`:

```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "npx",
      "args": ["-y", "chrome-devtools-mcp@latest", "--browser-url=127.0.0.1:9222"]
    }
  }
}
```

It needs Node `^20.19`, `^22.12` or `>=23`, and Chrome stable. The server
exposes navigation, script evaluation, console, network, performance and
screenshot tools; it is a fuller replacement for the CLI when the agent's
client can load MCP servers. The CLI remains the dependency-free fallback.

Enabling the debug port lets any local process drive the browser profile. Use
the dedicated `.browser_profile`, never a daily-use Chrome profile.
