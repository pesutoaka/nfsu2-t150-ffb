(function () {
    'use strict';

    if (window.__ffbShim) return;

    // Tuning: edit these, then restart the launcher.
    const INVERT_FORCE = false; // Flip to true if the wheel pulls into turns instead of centering
    const FORCE_GAIN = 0.75;    // 0.75 = balanced strength (0.5 to 1.0)
    const DEADZONE_S8 = 3;      // Filters out tiny +/-1..3 idle jitter

    const BRIDGE_URL = 'http://127.0.0.1:8765/ffb';
    const BINDING_NAME = '__ffbSend'; // Must match BINDING_NAME in ffb_bridge/config.py

    // One entry per wheel model: the USB device to impersonate and how to read
    // its force reports. The Python half of each profile lives in
    // ffb_bridge/wheels/<model>.py; add both halves to support a new wheel.
    //   impersonate  - ids the page must see when the game only drives a sibling model
    //   descriptor   - reports the virtual device declares to the page
    //   forceReport  - legacy report 13 signed 8-bit constant force
    //   effectReport - report 0x60 commands the current game build sends
    //   stopReports  - "release the wheel" reports and stop subtypes
    //   slots        - effect slots the wheel acknowledges to the game
    const PROFILES = [
        {
            id: 'thrustmaster-t150',
            displayName: 'Thrustmaster T150',
            vendorId: 0x044f,
            productId: 0xb677,
            // 0xb677 is not in the game's Thrustmaster list; 0xb66d is a supported sibling
            impersonate: { vendorId: 0x044f, productId: 0xb66d },
            maxForce: 10000,
            descriptor: { outputReportId: 0x60, outputReportBytes: 63 },
            forceReport: { id: 13, offset: 2 },
            effectReport: {
                id: 0x60,
                slotOffset: 1,
                slot: 1,
                commandOffset: 2,
                valueOffset: 3,
                setConstant: 10,
                play: 137,
                fullScale: 16383,
                periodic: {
                    set: 14,
                    slots: { 2: 'square', 3: 'sine' },
                    valueOffset: 4,
                    periodOffset: 10,
                    fullScale: 32764
                }
            },
            stopReports: [
                { id: 81, offset: 1, subtypes: [0x03] },
                { id: 82, offset: 0, subtypes: [0x03, 0x04] }
            ],
            slots: { commit: 21, query: 22, max: 10, queryHeader: [0x16, 0x01], reportBytes: 24 }
        }
    ];

    const SETUP_PREFIXES = [
        'nfsu2.wheel.',
        'nfsu2.wheelbuttons.',
        'nfsu2.wheelgears.',
        'nfsu2.wheelff.',
        'nfsu2.wheelffroad.',
        'nfsu2.shifter.'
    ];

    const S8_MAX = 127;

    let bridgeConnected = false;
    const wrappers = new WeakMap();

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

    function applyForce(profile, signed, fullScale) {
        const deadzone = Math.round((DEADZONE_S8 / S8_MAX) * fullScale);
        if (Math.abs(signed) <= deadzone) return 0;
        const scaled = Math.round((signed / fullScale) * profile.maxForce * FORCE_GAIN);
        const clamped = Math.max(-profile.maxForce, Math.min(profile.maxForce, scaled));
        return INVERT_FORCE ? clamped : -clamped;
    }

    function readInt16(bytes, offset) {
        const value = (bytes[offset] || 0) | ((bytes[offset + 1] || 0) << 8);
        return value << 16 >> 16;
    }

    function readUint16(bytes, offset) {
        return (bytes[offset] || 0) | ((bytes[offset + 1] || 0) << 8);
    }

    /** Unsigned 0..fullScale wave magnitude -> DirectInput magnitude, or 0. */
    function applyWave(profile, unsigned, fullScale) {
        const scaled = Math.round((unsigned / fullScale) * profile.maxForce * FORCE_GAIN);
        return Math.max(0, Math.min(profile.maxForce, scaled));
    }

    /** Signed wheel force -> DirectInput magnitude, or null when the report carries no force. */
    function toMagnitude(profile, reportId, bytes) {
        if (reportId === profile.forceReport.id) {
            const signed = (bytes[profile.forceReport.offset] || 0) << 24 >> 24;
            return applyForce(profile, signed, S8_MAX);
        }
        const effect = profile.effectReport;
        if (effect && reportId === effect.id) {
            if (bytes[effect.slotOffset] !== effect.slot) return null;
            const command = bytes[effect.commandOffset];
            if (command === effect.setConstant) {
                return applyForce(profile, -readInt16(bytes, effect.valueOffset), effect.fullScale);
            }
            if (command === effect.play && bytes[effect.valueOffset] === 0) return 0;
            return null;
        }
        const stop = profile.stopReports.find(function (report) { return report.id === reportId; });
        if (stop && stop.subtypes.indexOf(bytes[stop.offset]) !== -1) return 0;
        return null;
    }

    /** Wave in a report: undefined when not a periodic command, null to stop, else the wave. */
    function toWave(profile, reportId, bytes) {
        const effect = profile.effectReport;
        const periodic = effect && effect.periodic;
        if (!periodic || reportId !== effect.id) return undefined;
        const shape = periodic.slots[bytes[effect.slotOffset]];
        if (!shape) return undefined;
        const command = bytes[effect.commandOffset];
        if (command === periodic.set) {
            const unsigned = readUint16(bytes, periodic.valueOffset);
            if (unsigned === 0) return null;
            return {
                mag: applyWave(profile, unsigned, periodic.fullScale),
                period: Math.max(1, readUint16(bytes, periodic.periodOffset)),
                shape: shape
            };
        }
        if (command === effect.play && bytes[effect.valueOffset] === 0) return null;
        return undefined;
    }

    function sameWave(a, b) {
        if (a === b) return true;
        if (!a || !b) return false;
        return a.mag === b.mag && a.period === b.period && a.shape === b.shape;
    }

    function asBytes(data) {
        return data instanceof ArrayBuffer
            ? new Uint8Array(data)
            : new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
    }

    function hex4(value) {
        return ('000' + value.toString(16)).slice(-4);
    }

    function idKey(vendorId, productId) {
        return hex4(vendorId) + ':' + hex4(productId);
    }

    /** The game keys wheel setup by the ids it sees, so carry the real wheel's setup over. */
    function migrateSetup(profile) {
        if (!profile.impersonate || typeof localStorage === 'undefined') return;
        const from = idKey(profile.vendorId, profile.productId);
        const to = idKey(profile.impersonate.vendorId, profile.impersonate.productId);
        SETUP_PREFIXES.forEach(function (prefix) {
            try {
                const value = localStorage.getItem(prefix + from);
                if (value !== null && localStorage.getItem(prefix + to) === null) {
                    localStorage.setItem(prefix + to, value);
                }
            } catch (error) {}
        });
    }

    function gamepadIdentity(id) {
        if (typeof id !== 'string') return null;
        const pair = /Vendor:\s*([0-9a-f]{1,4})\s*Product:\s*([0-9a-f]{1,4})/i.exec(id)
            || /^([0-9a-f]{1,4})-([0-9a-f]{1,4})-/i.exec(id);
        if (!pair) return null;
        return { vendorId: parseInt(pair[1], 16), productId: parseInt(pair[2], 16) };
    }

    /** The game stores the wheel id from the gamepad, so it must match the virtual HID ids. */
    function rewriteGamepadId(id) {
        const identity = gamepadIdentity(id);
        if (!identity) return id;
        const profile = PROFILES.find(function (candidate) {
            return candidate.impersonate
                && candidate.vendorId === identity.vendorId
                && candidate.productId === identity.productId;
        });
        if (!profile) return id;
        const product = hex4(profile.impersonate.productId);
        if (/Vendor:/i.test(id)) {
            return id.replace(/(Product:\s*)[0-9a-f]{1,4}/i, '$1' + product);
        }
        return id.replace(/^([0-9a-f]{1,4})-[0-9a-f]{1,4}-/i, '$1-' + product + '-');
    }

    function patchGamepads() {
        if (!navigator.getGamepads) return;
        const original = navigator.getGamepads.bind(navigator);
        const proxies = new WeakMap();
        navigator.getGamepads = function () {
            const pads = original();
            if (!pads) return pads;
            return Array.prototype.map.call(pads, function (pad) {
                if (!pad) return pad;
                const id = rewriteGamepadId(pad.id);
                if (id === pad.id) return pad;
                let proxy = proxies.get(pad);
                if (!proxy) {
                    proxy = new Proxy(pad, {
                        get: function (target, key) { return key === 'id' ? id : target[key]; }
                    });
                    proxies.set(pad, proxy);
                }
                return proxy;
            });
        };
    }

    function virtualCollections(profile) {
        const descriptor = profile.descriptor;
        if (!descriptor) return null;
        return [{
            usagePage: 1,
            usage: 4,
            inputReports: [],
            outputReports: [{
                reportId: descriptor.outputReportId,
                items: [{ reportSize: 8, reportCount: descriptor.outputReportBytes }]
            }],
            featureReports: [],
            children: []
        }];
    }

    function wrapVirtualDevice(profile, device) {
        let nextSlot = 1;
        let force = 0;
        let wave = null;
        const listeners = new Map();
        const exposed = profile.impersonate || profile;

        return {
            opened: false,
            vendorId: exposed.vendorId,
            productId: exposed.productId,
            productName: device.productName,
            collections: virtualCollections(profile) || device.collections,
            open: async function () {
                this.opened = true;
                nextSlot = 1;
                console.log('[FFB Shim] Virtual WebHID opened for ' + profile.displayName);
            },
            close: async function () {
                this.opened = false;
                force = 0;
                wave = null;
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
                const bytes = asBytes(data);
                let changed = false;
                const magnitude = toMagnitude(profile, reportId, bytes);
                if (magnitude !== null && magnitude !== force) {
                    force = magnitude;
                    changed = true;
                }
                const nextWave = toWave(profile, reportId, bytes);
                if (nextWave !== undefined && !sameWave(nextWave, wave)) {
                    wave = nextWave;
                    changed = true;
                }
                if (!changed) return;
                const payload = { cmd: 'force', mag: force };
                if (wave) payload.wave = wave;
                sendBridge(payload);
            }
        };
    }

    /** Swap a known real wheel for the virtual one so Chrome never locks the USB handle. */
    function virtualize(devices) {
        if (!devices || devices.length === 0) return devices;
        for (let i = 0; i < devices.length; i++) {
            const profile = selectProfile(devices[i]);
            if (profile) {
                let wrapper = wrappers.get(devices[i]);
                if (!wrapper) {
                    wrapper = wrapVirtualDevice(profile, devices[i]);
                    wrappers.set(devices[i], wrapper);
                }
                return [wrapper];
            }
        }
        return devices;
    }

    /** The game's wheel filter names the impersonated ids; the picker needs the real ones. */
    function translateRequest(options) {
        if (!options || !Array.isArray(options.filters)) return options;
        const filters = options.filters.map(function (filter) {
            const profile = PROFILES.find(function (candidate) {
                const exposed = candidate.impersonate || candidate;
                return filter.vendorId === exposed.vendorId && filter.productId === exposed.productId;
            });
            if (!profile) return filter;
            return Object.assign({}, filter, {
                vendorId: profile.vendorId,
                productId: profile.productId
            });
        });
        return Object.assign({}, options, { filters: filters });
    }

    sendBridge({ cmd: 'force', mag: 0 });
    patchGamepads();

    PROFILES.forEach(function (profile) {
        if (!profile.impersonate) return;
        migrateSetup(profile);
    });

    if (navigator && navigator.hid) {
        const hid = navigator.hid;
        const originalGetDevices = hid.getDevices.bind(hid);
        const originalRequestDevice = hid.requestDevice.bind(hid);

        hid.getDevices = async function () {
            return virtualize(await originalGetDevices());
        };
        hid.requestDevice = async function (options) {
            return virtualize(await originalRequestDevice(translateRequest(options)));
        };
    }

    window.__ffbShim = true;
})();
