"""The hardware layer: everything that talks to a wheel.

``winapi`` and ``directinput`` are model-independent plumbing. ``profile``,
``thrustmaster`` and ``registry`` are the per-model data and the rule for
picking which attached device to drive. Only ``thrustmaster.py`` names a
specific wheel; a new model gets its own module there.

Kept import-free on purpose: importing wheel data (``wheels.profile``) should
not pull in ctypes and DirectInput, and ``wheels.directinput`` must stay the
only module that does.
"""
