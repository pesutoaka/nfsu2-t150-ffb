# Architecture

Force feedback for `nfsu2.xyz`: the page's shim says what the wheel should do, Python drives the wheel's DirectInput constant-force and periodic effects to do it.

Read this before changing a module boundary, adding a wheel model, or teaching the shim new behaviour.

## Terms

| Term | Meaning in this repo |
| :--- | :--- |
| Application layer | Every module outside `ffb_bridge/wheels/`: force policy, HTTP, browser control, orchestration. |
| Hardware layer | `ffb_bridge/wheels/`: DirectInput plumbing, the generic device class, per-model data. |
| Profile | Frozen `WheelProfile` carrying every value that differs between models. Data only, no I/O. |
| Registry | `wheels/registry.py`: the ordered profile tuple plus the rules for resolving a product name and choosing a device. |
| Twin halves | One model is described twice, as a Python `WheelProfile` and as a `PROFILES` entry in `bridge.js`. Neither half works alone. |
| Shim | `bridge.js`, injected into the page. Impersonates the wheel's HID device toward the game, decodes the game's force reports toward Python. |
| Game identity | The vendor/product pair the shim shows the page. It may be a supported sibling of the attached wheel, never the Python device choice. |
| Binding | The CDP name `__ffbSend` the shim calls. The relay forwards each call to the bridge. |
| Relay | `cdp.ForceRelay`: one loopback HTTP POST per binding call. |
| Force sample | Signed integer the game asks for, in the active profile's DirectInput units. |
| Wave sample | Periodic vibration the game asks for: DirectInput magnitude, period in ms and waveform. |
| Actuator | `control.ForceActuator`: the loop that turns samples into motor writes. The only writer to the wheel. |
| Composition root | `bridge.main` and `launcher.main`: the only places that construct and wire collaborators. |
| Port file | `.ffb_port`: the port the bridge bound. The bridge writes it, the launcher reads it, and the shim gets that port. |
| Seam | The wheel contract: an object with `pump()`, `set_force(magnitude)`, `set_wave(magnitude, period_ms, shape)`, `close()` and a `profile`. |

## Dependency rule

Each level may import the levels below it, never above.

```text
entry scripts: t150_ffb_bridge.py, launch_nfsu2_ffb.py, launch_nfsmw_ffb.py
  bridge    -> control, server, state, ports, wheels.directinput
  launcher  -> browser, cdp, ports
  server    -> config, state, ports
  cdp       -> config (and websockets)
  wheels.directinput -> wheels.registry, wheels.profile, wheels.winapi
  wheels.registry    -> wheels.thrustmaster, wheels.profile
  config, ports, wheels.winapi: leaves
```

`ffb_bridge/__init__.py` and `ffb_bridge/wheels/__init__.py` stay import-free so importing data never drags in ctypes.

## Invariants

Numbered so a reviewer can cite them. Each one is checkable by reading the import graph, the diff, or a test.

1. The hardware layer never imports the application layer. `wheels/` knows nothing about HTTP, browsers, threads or the launcher.
2. Wheel data lives only in `wheels/`. `config.py` stays model-free, so supporting a new wheel never edits it.
3. A profile is data. Behaviour that acts on a wheel belongs in `wheels/directinput.py`, and it must stay model-independent.
4. `registry.PROFILES` is ordered by preference: earlier profiles win when several devices are attached. `DEFAULT_PROFILE` catches anything unclaimed so an unknown wheel still gets force feedback.
5. ctypes, COM and DirectInput stay in `wheels/winapi.py` and `wheels/directinput.py`. Nothing else calls `ctypes.windll`.
6. Force policy lives in `state.ForceState`, and `control.ForceActuator` is the only writer to the wheel. HTTP handlers record samples; they never touch the device.
7. The binding name has one definition per half: `config.BINDING_NAME` and `BINDING_NAME` in `bridge.js`. They must stay equal.
8. The bridge binds `127.0.0.1` only, and the shim posts to the same loopback URL. Nothing listens on a public interface. A busy port is not an error: the bridge climbs to the next free port, publishes it in `.ffb_port`, and the launcher rewrites `BRIDGE_URL` in the injected shim to match.
9. The entry script names (`t150_ffb_bridge.py`, `launch_nfsu2_ffb.py`, `Launch_NFSU2.bat`, `launch_nfsmw_ffb.py`, `Launch_NFSMW.bat`) are the product boundary. Their names stay; everything behind them is free to move.
10. Twin halves must agree: a profile's `key`, product hints, force range and self test match the shim's entry for the same model. `tests/test_wheel_profiles.py::ShimContractTest` enforces the parts it can read from `bridge.js`.
11. The bridge process does not import `websockets`. Only the launcher path needs it, so playing without the launcher still works if the package is missing.
12. `DirectInputForceFeedbackWheel.close()` is idempotent and stops the effect before releasing interfaces, because the wheel stays where it was left otherwise.
13. The shim may show the page a sibling product id the game's driver list accepts, but it must expose the same pair through the HID device and the gamepad id, because the game looks one up by the other. The mapping lives in the profile's `impersonate` field. The setup keys the game stored under the real pair move to the exposed pair, or the player loses the calibration.
14. The launcher owns the debug port. It refuses to start when something already answers there, and it checks the shim marker after navigation. A page that did not run the shim is reported as a failure, never continued silently.
15. A launcher names its game and nothing else: `config.GAMES` holds each page's URL and Chrome profile, and the bridge itself is game-agnostic, because the shim only needs a page to run in.

## Why it is shaped this way

- **Profiles are data, not subclasses.** A wheel that differs only in numbers needs no code, so a new model cannot break an existing one by overriding behaviour.
- **Two halves, one model.** HID reports and motor control are different problems on different sides of the boundary: JavaScript owns what the page sees, Python owns what Windows does. The seam is data because only data can be checked across languages.
- **Force samples cross as HTTP on loopback.** It keeps the bridge process independent of Chrome, so a browser crash or reload cannot take the motor loop down with it.
- **The state object holds samples, the actuator polls.** Threads never share globals: HTTP threads submit, one loop reads `target()`, and the hold window smooths gaps between game frames.
- **The device class reads only its profile.** `set_force` and `set_wave` clamp to `profile.max_force`, so the same code drives a different wheel once a profile exists.

## Where a change belongs

| Change | Touch |
| :--- | :--- |
| Support a new wheel | `wheels/<model>.py`, `registry.PROFILES`, the `PROFILES` array in `bridge.js`, the tables in `README.md`. |
| A wheel needs capability no model has used yet (extra axes, another effect type) | `wheels/directinput.py`, plus `winapi.py` for new constants or structures. |
| Change how force feels (hold, refresh, tick) | `config.py` timings, `state.py` policy, `control.py` loop. |
| Add or change an HTTP field | `server.py` for parsing, `bridge.js` for sending, `tests/test_force_endpoint.py`. |
| Change how the game window opens | `browser.py` (arguments), `launcher.py` (ordering). |
| Change a port, URL, tuning default or its name | `.env.example` (documented default), `config.py` (the reader), the setting table in `README.md`. |
| Change how the shim reads reports | `bridge.js` decoding only, with a `PROFILES` entry to carry the layout. |
| The game changes its force protocol | `bridge.js` `PROFILES` and decoding, `tests/bridge_shim.test.js`; the Python force range only changes if the game's scale does. |
| Change what the page is told about the device | `bridge.js` impersonation and setup migration, plus the shim contract test. |
| Change how the shim reaches the page | `cdp.py` injection and marker check, `launcher.py` port check. |

## Adding a wheel: order of work

1. Write the Python profile in `wheels/<model>.py`: `key`, `display_name`, `product_name_hints`, `max_force`, `self_test_force`.
2. Register it in `registry.PROFILES`, positioned by preference.
3. Add the matching `bridge.js` entry: USB ids, `maxForce`, `forceReport`, `stopReports`, `slots`.
4. Add its row to the module tables in `README.md`.
5. Run both suites; the shim contract test tells you when the halves disagree.

An unknown wheel already works through `DEFAULT_PROFILE`, so a half-finished profile must never be registered: it would claim a device it cannot drive.

## What the tests protect

| Suite | Covers |
| :--- | :--- |
| `tests/test_wheel_profiles.py` | Name resolution, registry preference, unknown-wheel fallback, clamping, acquire retry, wave policy, self test policy, twin-half agreement. |
| `tests/test_force_endpoint.py` | Payload parsing, wave parsing, malformed and unknown payloads, CORS preflight, GET, first-contact callback. |
| `tests/bridge_shim.test.js` | Device impersonation, game identity, declared reports, constant and periodic report decoding, deadzone, stop reports, effect-slot numbering, motor release, profile matching. |

DirectInput itself, meaning enumeration, cooperative level and effect creation against real hardware, is outside every suite. Any change there is verified by hand with a wheel attached.

## Rejected patterns

- One device subclass or import per wheel model. Profiles are data; a subclass buys nothing and multiplies code paths.
- `if model == ...` branches in `bridge.py`, `control.py` or `server.py`. If a branch is tempting there, the missing piece is a profile field.
- Wheel-specific literals in `config.py`. Timings are shared; numbers that describe hardware are not.
- Module-level mutable globals for force. `ForceState` exists so the policy is testable and lock-protected.
- A second way to talk to the wheel (raw HID, vendor SDK) inside the application layer. It belongs behind the seam.

## Layout rule for wheel models

One module per profile, directly in `wheels/`, named after what it covers. A module covers one model, or a vendor family that speaks the same constant-force protocol:

```text
wheels/thrustmaster.py  # T150 profile, deliberately also claims the T300/T500
wheels/logitech.py      # next family, same shape
```

A profile is a single data object, so a directory per model adds depth and import ceremony without isolating anything. The bid to revisit this:

- a model needs executable code of its own (vendor init sequence, calibration, an effect type only it supports), or
- a vendor accumulates several models sharing vendor-level data, or
- `registry.PROFILES` stops being readable at a glance.

Then split by vendor first (`wheels/<vendor>/<model>.py`) and only reach for a package per model if that model really owns code. Until a bid fires, keep the flat module.
