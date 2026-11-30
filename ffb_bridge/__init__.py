"""Force-feedback bridge for nfsu2.xyz: the game in, a real wheel out.

Two layers, so wheel support and app plumbing change independently:

* ``ffb_bridge.wheels`` -- the hardware layer: DirectInput plumbing, the
  generic constant-force device, and one small data module per wheel model.
* everything else -- the application layer: force policy (``state`` /
  ``control``), the local server, the launcher, the CDP relay and the shim.

The two top-level scripts stay as thin entry points.
"""
