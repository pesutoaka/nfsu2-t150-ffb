"""Force-feedback bridge for the Thrustmaster T150 on nfsu2.xyz.

The package separates the four jobs this project does:

* ``winapi`` / ``wheel``  -- talk to the wheel through DirectInput8.
* ``state`` / ``control`` -- decide which force to apply and when.
* ``server``              -- accept force samples from the in-page shim.
* ``browser`` / ``cdp`` / ``launcher`` -- run the game and relay its calls.

The two top-level scripts stay as thin entry points.
"""
