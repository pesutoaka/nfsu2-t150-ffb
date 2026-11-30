(function () {
    'use strict';

    // ── Tuning (edit these, then restart the launcher) ──────────────────────
    const INVERT_FORCE = false; // Flip to true if the wheel pulls into turns instead of centering
    const FORCE_GAIN = 0.75;    // 0.75 = balanced strength (0.5 to 1.0)
    const DEADZONE_S8 = 3;      // Filters out tiny +/-1..3 idle jitter

    // ── Bridge plumbing ────────────────────────────────────────────────────
    const BRIDGE_URL = 'http://127.0.0.1:8765/ffb';
    const BINDING_NAME = '__ffbSend'; // Must match BINDING_NAME in ffb_bridge/config.py

    // ── Wheel profiles ─────────────────────────────────────────────────────
    // One entry per wheel model: which USB device to impersonate and how to
    // read its force reports. The Python half of each profile lives in
    // ffb_bridge/wheels/<model>.py; add both halves to support a new wheel.
    //
    //   vendorId / productId  – USB ids; the product id is optional detail
    //   maxForce              – DirectInput magnitude range
    //   forceReport           – constant-force report id and signed 8-bit offset
    //   stopReports           – "release the wheel" reports and stop subtypes
    //   slots                 – effect slots the wheel acknowledges to the game
    const PROFILES = [
        {
            id: 'thrustmaster-t150',
            displayName: 'Thrustmaster T150',
            vendorId: 0x044f,
            productId: 0xb677,
            maxForce: 10000,
            forceReport: { id: 13, offset: 2 },
            stopReports: [
                { id: 81, offset: 1, subtypes: [0x03] },
                { id: 82, offset: 0, subtypes: [0x03, 0x04] }
            ],
            slots: { commit: 21, query: 22, max: 10, queryHeader: [0x16, 0x01], reportBytes: 24 }
        }
    ];

    const S8_MAX = 127;

    let bridgeConnected = false;

    function announce(detail) {
        if (bridgeConnected) return;
        bridgeConnected = true;
        console.log('[FFB Shim] ' + detail);
    }

    function sendBridge(payload) {
        const message = JSON.stringify(payload);
        if (typeof window[BINDING_NAME] === 'function') {
            window[BINDING_NAME](message);
            announce('Connected via direct CDP IPC binding (zero CSP/network limits)!');
            return;
        }
        fetch(BRIDGE_URL, { method: 'POST', body: message, keepalive: true })
            .then(function () { announce('Connected to Python DirectInput bridge!'); })
            .catch(function () {});
    }

    /** 2 = exact product, 1 = same vendor family, 0 = not this profile. */
    function matchScore(profile, device) {
        if (!device || device.vendorId !== profile.vendorId) return 0;
        return device.productId === profile.productId ? 2 : 1;
    }

    /** The known wheel model a device looks like, or null. */
    function selectProfile(device) {
        let best = null;
        let bestScore = 0;
        PROFILES.forEach(function (profile) {
            const score = matchScore(profile, device);
            if (score > bestScore) {
                best = profile;
                bestScore = score;
            }
        });
        return best;
    }

    /** Signed 8-bit wheel force -> DirectInput magnitude, or null when the report carries no force. */
    function toMagnitude(profile, reportId, bytes) {
        if (reportId === profile.forceReport.id) {
            const signed = (bytes[profile.forceReport.offset] || 0) << 24 >> 24;
            if (Math.abs(signed) <= DEADZONE_S8) return 0;
            const scaled = Math.round((signed / S8_MAX) * profile.maxForce * FORCE_GAIN);
            const clamped = Math.max(-profile.maxForce, Math.min(profile.maxForce, scaled));
            return INVERT_FORCE ? -clamped : clamped;
        }
        const stop = profile.stopReports.find(function (report) { return report.id === reportId; });
        if (stop && stop.subtypes.indexOf(bytes[stop.offset]) !== -1) return 0;
        return null;
    }

    function asBytes(data) {
        return data instanceof ArrayBuffer
            ? new Uint8Array(data)
            : new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
    }

    function wrapVirtualDevice(profile, device) {
        let nextSlot = 1;
        let lastMagnitude = 0;
        const listeners = new Map();

        return {
            opened: false,
            vendorId: device.vendorId,
            productId: device.productId,
            productName: device.productName,
            collections: device.collections,
            open: async function () {
                this.opened = true;
                nextSlot = 1;
                console.log('[FFB Shim] Virtual WebHID opened for ' + profile.displayName);
            },
            close: async function () {
                this.opened = false;
                sendBridge({ cmd: 'force', mag: 0 });
            },
            forget: async function () {
                this.opened = false;
            },
            addEventListener: function (type, listener) {
                if (!listeners.has(type)) listeners.set(type, new Set());
                listeners.get(type).add(listener);
            },
            removeEventListener: function (type, listener) {
                if (listeners.has(type)) listeners.get(type).delete(listener);
            },
            dispatchEvent: function () {
                return true;
            },
            sendFeatureReport: async function (reportId) {
                if (reportId === profile.slots.commit && nextSlot > profile.slots.max) nextSlot = 1;
            },
            receiveFeatureReport: async function (reportId) {
                const buffer = new Uint8Array(profile.slots.reportBytes);
                if (reportId === profile.slots.query) {
                    buffer.set(profile.slots.queryHeader.concat(nextSlot++));
                }
                return new DataView(buffer.buffer);
            },
            sendReport: async function (reportId, data) {
                const magnitude = toMagnitude(profile, reportId, asBytes(data));
                if (magnitude === null || magnitude === lastMagnitude) return;
                lastMagnitude = magnitude;
                sendBridge({ cmd: 'force', mag: magnitude });
            }
        };
    }

    /** Swap a known real wheel for the virtual one so Chrome never locks the USB handle. */
    function virtualize(devices) {
        if (!devices || devices.length === 0) return devices;
        for (let i = 0; i < devices.length; i++) {
            const profile = selectProfile(devices[i]);
            if (profile) return [wrapVirtualDevice(profile, devices[i])];
        }
        return devices;
    }

    sendBridge({ cmd: 'force', mag: 0 });

    if (navigator && navigator.hid) {
        const hid = navigator.hid;
        const originalGetDevices = hid.getDevices.bind(hid);
        const originalRequestDevice = hid.requestDevice.bind(hid);

        hid.getDevices = async function () {
            return virtualize(await originalGetDevices());
        };
        hid.requestDevice = async function (options) {
            return virtualize(await originalRequestDevice(options));
        };
    }
})();
