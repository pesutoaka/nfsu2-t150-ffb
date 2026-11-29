(function() {
    'use strict';

    const BRIDGE_URL = 'http://127.0.0';
    const INVERT_FORCE = false; // Flip to true if wheel pulls into turns instead of centering
    const FORCE_GAIN = 0.75;    // 0.75 = balanced strength (0.5 to 1.0)
    const DEADZONE_S8 = 3;      // Filters out tiny +/-1..3 idle jitter

    let bridgeConnected = false;

    function sendBridge(payload) {
        const msg = JSON.stringify(payload);
        if (typeof window.__t150Send === 'function') {
            window.__t150Send(msg);
            if (!bridgeConnected) {
                bridgeConnected = true;
                console.log('[T150 Shim] Connected via direct CDP IPC binding (zero CSP/network limits)!');
            }
            return;
        }
        fetch(BRIDGE_URL, {
            method: 'POST',
            body: msg,
            keepalive: true
        }).then(() => {
            if (!bridgeConnected) {
                bridgeConnected = true;
                console.log('[T150 Shim] Connected to Python DirectInput bridge!');
            }
        }).catch(() => {});
    }

    sendBridge({ cmd: 'force', mag: 0 });

    let nextSlot = 1;
    let lastMag = 0;
    const listeners = new Map();

    function wrapVirtualDevice(realDev) {
        return {
            opened: false,
            vendorId: realDev ? realDev.vendorId : 0x044f,
            productId: realDev ? realDev.productId : 0xb677,
            productName: realDev ? realDev.productName : 'B677',
            collections: realDev ? realDev.collections : Array.of(),
            open: async function() {
                this.opened = true;
                nextSlot = 1;
                console.log('[T150 Shim] Virtual WebHID opened (real USB handle untouched)');
            },
            close: async function() {
                this.opened = false;
                sendBridge({ cmd: 'force', mag: 0 });
            },
            forget: async function() {
                this.opened = false;
            },
            addEventListener: function(t, fn) {
                if (!listeners.has(t)) listeners.set(t, new Set());
                listeners.get(t).add(fn);
            },
            removeEventListener: function(t, fn) {
                if (listeners.has(t)) listeners.get(t).delete(fn);
            },
            dispatchEvent: function() {
                return true;
            },
            sendFeatureReport: async function(id) {
                if (id === 21 && nextSlot > 10) nextSlot = 1;
            },
            receiveFeatureReport: async function(id) {
                const buf = new Uint8Array(24);
                if (id === 22) buf.set(Uint8Array.of(0x16, 0x01, nextSlot++));
                return new DataView(buf.buffer);
            },
            sendReport: async function(id, data) {
                const src = data instanceof ArrayBuffer
                    ? new Uint8Array(data)
                    : new Uint8Array(data.buffer, data.byteOffset, data.byteLength);

                if (id === 13) {
                    const raw8 = src.at(2) || 0;
                    const s8 = (raw8 << 24) >> 24;
                    let diMag = 0;
                    if (Math.abs(s8) > DEADZONE_S8) {
                        diMag = Math.round((s8 / 127) * 10000 * FORCE_GAIN);
                        diMag = Math.max(-10000, Math.min(10000, diMag));
                        if (INVERT_FORCE) diMag = -diMag;
                    }
                    if (diMag !== lastMag) {
                        lastMag = diMag;
                        sendBridge({ cmd: 'force', mag: diMag });
                    }
                }

                if ((id === 81 && src.at(1) === 0x03) ||
                    (id === 82 && (src.at(0) === 0x03 || src.at(0) === 0x04))) {
                    if (lastMag !== 0) {
                        lastMag = 0;
                        sendBridge({ cmd: 'force', mag: 0 });
                    }
                }
            }
        };
    }

    if (navigator && navigator.hid) {
        const origGetDevices = navigator.hid.getDevices.bind(navigator.hid);
        const origRequestDevice = navigator.hid.requestDevice.bind(navigator.hid);

        navigator.hid.getDevices = async function() {
            const realList = await origGetDevices();
            const tm = realList.find(d => d.vendorId === 0x044f);
            return tm ? Array.of(wrapVirtualDevice(tm)) : realList;
        };

        navigator.hid.requestDevice = async function(opts) {
            const realList = await origRequestDevice(opts);
            const tm = realList.find(d => d.vendorId === 0x044f);
            return tm ? Array.of(wrapVirtualDevice(tm)) : realList;
        };
    }
})();
