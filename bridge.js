(function () {
    'use strict';

    // ── Tuning (edit these, then restart the launcher) ──────────────────────
    const INVERT_FORCE = false; // Flip to true if the wheel pulls into turns instead of centering
    const FORCE_GAIN = 0.75;    // 0.75 = balanced strength (0.5 to 1.0)
    const DEADZONE_S8 = 3;      // Filters out tiny +/-1..3 idle jitter

    // ── Bridge plumbing ────────────────────────────────────────────────────
    const BRIDGE_URL = 'http://127.0.0.1:8765/ffb';
    const BINDING_NAME = '__t150Send'; // Must match BINDING_NAME in t150_ffb/config.py

    // ── T150 report protocol ───────────────────────────────────────────────
    const MAX_FORCE = 10000;
    const S8_MAX = 127;
    const REPORT_CONSTANT_FORCE = 13;  // signed 8-bit magnitude lives at byte 2
    const REPORT_STOP_PRIMARY = 81;    // stop-effect subtype lives at byte 1
    const REPORT_STOP_SECONDARY = 82;  // stop-effect subtype lives at byte 0
    const STOP_SUBTYPES = [0x03, 0x04];
    const FEATURE_SLOT_COMMIT = 21;
    const FEATURE_SLOT_QUERY = 22;
    const MAX_SLOTS = 10;              // the game only expects slots 1..10
    const SLOT_QUERY_HEADER = [0x16, 0x01];
    const FEATURE_REPORT_BYTES = 24;

    const THRUSTMASTER_VENDOR_ID = 0x044f;
    const T150_PRODUCT_ID = 0xb677;
    const DEFAULT_DEVICE = Object.freeze({
        vendorId: THRUSTMASTER_VENDOR_ID,
        productId: T150_PRODUCT_ID,
        productName: 'B677',
        collections: []
    });

    let bridgeConnected = false;

    function announce(detail) {
        if (bridgeConnected) return;
        bridgeConnected = true;
        console.log('[T150 Shim] ' + detail);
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

    /** Signed 8-bit wheel force -> DirectInput magnitude, or null when the report carries no force. */
    function toMagnitude(reportId, bytes) {
        if (reportId === REPORT_CONSTANT_FORCE) {
            const signed = (bytes[2] || 0) << 24 >> 24;
            if (Math.abs(signed) <= DEADZONE_S8) return 0;
            const scaled = Math.round((signed / S8_MAX) * MAX_FORCE * FORCE_GAIN);
            const clamped = Math.max(-MAX_FORCE, Math.min(MAX_FORCE, scaled));
            return INVERT_FORCE ? -clamped : clamped;
        }
        if (reportId === REPORT_STOP_PRIMARY) return bytes[1] === 0x03 ? 0 : null;
        if (reportId === REPORT_STOP_SECONDARY) {
            return STOP_SUBTYPES.indexOf(bytes[0]) !== -1 ? 0 : null;
        }
        return null;
    }

    function asBytes(data) {
        return data instanceof ArrayBuffer
            ? new Uint8Array(data)
            : new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
    }

    function wrapVirtualDevice(realDevice) {
        const device = realDevice || DEFAULT_DEVICE;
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
                console.log('[T150 Shim] Virtual WebHID opened (real USB handle untouched)');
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
                if (reportId === FEATURE_SLOT_COMMIT && nextSlot > MAX_SLOTS) nextSlot = 1;
            },
            receiveFeatureReport: async function (reportId) {
                const buffer = new Uint8Array(FEATURE_REPORT_BYTES);
                if (reportId === FEATURE_SLOT_QUERY) {
                    buffer.set(SLOT_QUERY_HEADER.concat(nextSlot++));
                }
                return new DataView(buffer.buffer);
            },
            sendReport: async function (reportId, data) {
                const magnitude = toMagnitude(reportId, asBytes(data));
                if (magnitude === null || magnitude === lastMagnitude) return;
                lastMagnitude = magnitude;
                sendBridge({ cmd: 'force', mag: magnitude });
            }
        };
    }

    function isThrustmaster(device) {
        return !!device && device.vendorId === THRUSTMASTER_VENDOR_ID;
    }

    /** Swap the real wheel for the virtual one so Chrome never locks the USB handle. */
    function virtualize(devices) {
        const wheel = devices.find(isThrustmaster);
        return wheel ? [wrapVirtualDevice(wheel)] : devices;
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
