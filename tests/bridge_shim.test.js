'use strict';

// The in-page shim, evaluated in a fresh VM context with a fake navigator.hid,
// so its device impersonation and report decoding are exercised without Chrome.

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const SHIM_SOURCE = fs.readFileSync(path.join(__dirname, '..', 'bridge.js'), 'utf8');

const T150 = {
    vendorId: 0x044f,
    productId: 0xb677,
    productName: 'Thrustmaster T150',
    collections: [1]
};

const T150_ID = 'Thrustmaster T150 (STANDARD GAMEPAD Vendor: 044f Product: b677)';

/** Force the legacy shim would send for a signed 8-bit report value. */
function scaled(signed) {
    return -Math.round((signed / 127) * 10000 * 0.75);
}

/** Report 0x60, command 10: constant force, little-endian signed 16-bit value. */
function constantForce(value) {
    return new Uint8Array([0, 1, 10, value & 255, (value >> 8) & 255]);
}

/** Report 0x60, command 14: periodic magnitude, offset 0, period in ms. */
function periodicForce(slot, value, periodMs) {
    return new Uint8Array([
        0, slot, 14, 15,
        value & 255, (value >> 8) & 255,
        0, 0, 0, 0,
        periodMs & 255, (periodMs >> 8) & 255
    ]);
}

/** Report 0x60, command 107: startup effect setup for a periodic slot. */
function periodicSetup(slot, type) {
    return new Uint8Array([
        0, slot, 107,
        0, 0, 0, 0, 0, 0, 50, 0,
        0, 128,
        0, 0, 0, 0, 0, 0, 0, 0,
        type,
        79, 255, 255, 0, 0, 0, 0, 0, 255, 255
    ]);
}

function wheelPad(id) {
    return {
        index: 0,
        id: id || T150_ID,
        connected: true,
        mapping: '',
        axes: [0, 0, 0, 0],
        buttons: []
    };
}

/**
 * Load the shim with the given devices attached. Each call gets a fresh
 * context, so slot counters and dedupe state never leak between tests.
 */
function loadShim(devices, pads, saved) {
    const calls = [];
    const requests = [];
    const attached = { list: devices || [] };
    const gamepads = { list: pads || [] };
    const store = Object.assign({}, saved);
    const storage = {
        getItem: function (key) {
            return Object.prototype.hasOwnProperty.call(store, key) ? store[key] : null;
        },
        setItem: function (key, value) { store[key] = String(value); }
    };
    const sandbox = {
        console: { log: function () {} },
        fetch: function () { return Promise.reject(new Error('offline')); },
        localStorage: storage,
        navigator: {
            getGamepads: function () { return gamepads.list; },
            hid: {
                getDevices: async function () { return attached.list; },
                requestDevice: async function (options) {
                    requests.push(options);
                    return attached.list.slice(0, 1);
                }
            }
        },
        __ffbSend: function (message) { calls.push(JSON.parse(message)); }
    };
    sandbox.window = sandbox;
    if (saved === null) delete sandbox.localStorage;
    vm.runInNewContext(SHIM_SOURCE, sandbox, { filename: 'bridge.js' });

    return {
        calls: calls,
        requests: requests,
        attached: attached,
        gamepads: gamepads,
        sandbox: sandbox,
        store: store,
        hid: sandbox.navigator.hid,
        async openWheel(device) {
            attached.list = [device || T150];
            const devices = await sandbox.navigator.hid.getDevices();
            await devices[0].open();
            return devices[0];
        }
    };
}

test('announces zero force on startup', async function () {
    const shim = loadShim();
    assert.deepEqual(shim.calls, [{ cmd: 'force', mag: 0 }]);
});

test('marks the page so a second injection is ignored', function () {
    const shim = loadShim([T150], [wheelPad()]);
    const patched = shim.sandbox.navigator.getGamepads;

    vm.runInNewContext(SHIM_SOURCE, shim.sandbox, { filename: 'bridge.js' });

    assert.equal(shim.sandbox.__ffbShim, true);
    assert.equal(shim.sandbox.navigator.getGamepads, patched);
    assert.equal(shim.sandbox.navigator.getGamepads()[0].id, 'Thrustmaster T150 (STANDARD GAMEPAD Vendor: 044f Product: b66d)');
});

test('copies the wheel setup saved under the real ids to the virtual ids', function () {
    const shim = loadShim([], [], {
        'nfsu2.wheel.044f:b677': '{"steer":0}',
        'nfsu2.wheelbuttons.044f:b677': '{"shiftUp":1}',
        'nfsu2.wheelff.044f:b677': '50',
        'nfsu2.wheelffroad.044f:b677': '40',
        'nfsu2.shifter.044f:b677': '{"kind":"none"}'
    });

    assert.equal(shim.store['nfsu2.wheel.044f:b66d'], '{"steer":0}');
    assert.equal(shim.store['nfsu2.wheelbuttons.044f:b66d'], '{"shiftUp":1}');
    assert.equal(shim.store['nfsu2.wheelff.044f:b66d'], '50');
    assert.equal(shim.store['nfsu2.wheelffroad.044f:b66d'], '40');
    assert.equal(shim.store['nfsu2.shifter.044f:b66d'], '{"kind":"none"}');
    assert.equal(shim.store['nfsu2.wheel.044f:b677'], '{"steer":0}');
});

test('keeps a setup already saved under the virtual ids', function () {
    const shim = loadShim([], [], {
        'nfsu2.wheel.044f:b677': 'old',
        'nfsu2.wheel.044f:b66d': 'new'
    });

    assert.equal(shim.store['nfsu2.wheel.044f:b66d'], 'new');
});

test('migrates nothing when storage is unavailable', function () {
    assert.doesNotThrow(function () { loadShim([], [], null); });
});

test('virtualises the known wheel and keeps its identity', async function () {
    const shim = loadShim([T150]);
    const devices = await shim.hid.getDevices();

    assert.equal(devices.length, 1);
    assert.equal(typeof devices[0].sendReport, 'function');
    assert.equal(devices[0].productName, 'Thrustmaster T150');
    assert.equal(devices[0].opened, false);

    await devices[0].open();
    assert.equal(devices[0].opened, true);
});

test('shows the game a Thrustmaster product its driver list accepts', async function () {
    const shim = loadShim([T150]);
    const devices = await shim.hid.getDevices();

    assert.equal(devices[0].vendorId, 0x044f);
    assert.equal(devices[0].productId, 0xb66d);
});

test('declares the 0x60 output report the game reads its force length from', async function () {
    const shim = loadShim([T150]);
    const devices = await shim.hid.getDevices();
    const reports = [];
    devices[0].collections.forEach(function (collection) {
        (collection.outputReports || []).forEach(function (report) { reports.push(report); });
    });
    const report = reports.find(function (item) { return item.reportId === 0x60; });

    assert.ok(report, 'no 0x60 output report declared');
    const bytes = report.items.reduce(function (total, item) {
        return total + item.reportSize * item.reportCount;
    }, 0) / 8;
    assert.equal(bytes, 63);
});

test('keeps one virtual device per real device', async function () {
    const shim = loadShim([T150]);

    assert.equal((await shim.hid.getDevices())[0], (await shim.hid.getDevices())[0]);
});

test('rewrites the wheel gamepad id to the virtual product', function () {
    const shim = loadShim([T150], [wheelPad()]);
    const id = shim.sandbox.navigator.getGamepads()[0].id;

    assert.match(id, /Vendor: 044f Product: b66d/);
});

test('rewrites the id Chrome reports for the attached T150', function () {
    const shim = loadShim([T150], [wheelPad('B677 (Vendor: 044f Product: b677)')]);
    const id = shim.sandbox.navigator.getGamepads()[0].id;

    assert.equal(id, 'B677 (Vendor: 044f Product: b66d)');
});

test('rewrites the hyphenated gamepad id too', function () {
    const shim = loadShim([T150], [wheelPad('044f-b677-Thrustmaster T150')]);
    const id = shim.sandbox.navigator.getGamepads()[0].id;

    assert.equal(id, '044f-b66d-Thrustmaster T150');
});

test('leaves gamepads of other wheels alone', function () {
    const shim = loadShim([T150], [wheelPad('Logitech G29 (Vendor: 046d Product: c24f)')]);
    const id = shim.sandbox.navigator.getGamepads()[0].id;

    assert.match(id, /Product: c24f/);
});

test('translates the pickup filter back to the real wheel ids', async function () {
    const shim = loadShim([T150]);
    const devices = await shim.hid.requestDevice({
        filters: [{ vendorId: 0x044f, productId: 0xb66d }]
    });

    assert.equal(shim.requests[0].filters[0].vendorId, 0x044f);
    assert.equal(shim.requests[0].filters[0].productId, 0xb677);
    assert.equal(devices[0].productId, 0xb66d);
});

test('drives a known driver family by vendor id', async function () {
    const shim = loadShim([
        { vendorId: 0x044f, productId: 0xb65d, productName: 'Thrustmaster T300', collections: [] }
    ]);
    const devices = await shim.hid.getDevices();

    assert.equal(typeof devices[0].sendReport, 'function');
    assert.equal(devices[0].productName, 'Thrustmaster T300');
});

test('leaves unrelated devices untouched', async function () {
    const shim = loadShim([
        { vendorId: 0x1234, productId: 1, productName: 'Gamepad', collections: [] }
    ]);
    const devices = await shim.hid.getDevices();

    assert.equal(devices[0].productName, 'Gamepad');
    assert.equal(devices[0].sendReport, undefined);
});

test('scales signed reports to both force extremes and ignores jitter', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    shim.calls.length = 0;

    await wheel.sendReport(13, new Uint8Array([0, 0, 127]));
    await wheel.sendReport(13, new Uint8Array([0, 0, 128]));
    await wheel.sendReport(13, new Uint8Array([0, 0, 2]));
    await wheel.sendReport(13, new Uint8Array([0, 0, 100]));

    assert.deepEqual(shim.calls, [
        { cmd: 'force', mag: scaled(127) },
        { cmd: 'force', mag: scaled(-128) },
        { cmd: 'force', mag: 0 },
        { cmd: 'force', mag: scaled(100) }
    ]);
});

test('decodes the 0x60 constant force report in both directions', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    shim.calls.length = 0;

    await wheel.sendReport(0x60, constantForce(-16383));
    await wheel.sendReport(0x60, constantForce(16383));
    await wheel.sendReport(0x60, constantForce(-8192));
    await wheel.sendReport(0x60, constantForce(-164));

    assert.deepEqual(shim.calls, [
        { cmd: 'force', mag: -7500 },
        { cmd: 'force', mag: 7500 },
        { cmd: 'force', mag: -3750 },
        { cmd: 'force', mag: 0 }
    ]);
});

test('ignores the game start sequence and applies the first play', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    shim.calls.length = 0;

    const start = [
        [1, 4], [1, 5], [2, 191], [8, 4, 1, 0], [8, 3, 0, 0],
        [0, 1, 106, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 79, 255, 255, 0, 0, 0, 0, 0, 255, 255],
        [0, 2, 100, 1, 0, 0, 0], [0, 3, 100, 1, 0, 0, 0],
        [0, 4, 100, 1, 0, 0, 0], [0, 5, 100, 1, 0, 0, 0],
        periodicSetup(2, 1), periodicSetup(3, 3),
        [3, 8, 0, 0, 0, 0, 0], [19, 11, 0, 0, 0, 0, 0], [35, 12, 0, 0, 0, 0, 255],
        [0, 1, 137, 0], [0, 2, 137, 0], [0, 3, 137, 0], [0, 4, 137, 0], [0, 5, 137, 0]
    ];
    for (const body of start) {
        await wheel.sendReport(0x60, new Uint8Array(body));
    }
    assert.deepEqual(shim.calls, []);

    await wheel.sendReport(0x60, constantForce(-16383));
    await wheel.sendReport(0x60, new Uint8Array([0, 1, 137, 1]));

    assert.deepEqual(shim.calls, [{ cmd: 'force', mag: -7500 }]);
});

test('releases the wheel when the game stops the effect', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();

    await wheel.sendReport(0x60, constantForce(-16383));
    await wheel.sendReport(0x60, new Uint8Array([0, 1, 137, 0]));

    assert.deepEqual(shim.calls[shim.calls.length - 1], { cmd: 'force', mag: 0 });
});

test('ignores effect start and non-constant effects', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    await wheel.sendReport(0x60, constantForce(-16383));
    const before = shim.calls.length;

    await wheel.sendReport(0x60, new Uint8Array([0, 1, 137, 1]));
    await wheel.sendReport(0x60, new Uint8Array([0, 4, 100, 1, 2]));

    assert.equal(shim.calls.length, before);
});

test('decodes the sine wave on periodic slot 3', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    shim.calls.length = 0;

    await wheel.sendReport(0x60, periodicForce(3, 32764, 50));

    assert.deepEqual(shim.calls, [
        { cmd: 'force', mag: 0, wave: { mag: 7500, period: 50, shape: 'sine' } }
    ]);
});

test('decodes the square wave on periodic slot 2', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    shim.calls.length = 0;

    await wheel.sendReport(0x60, periodicForce(2, 8191, 25));

    assert.deepEqual(shim.calls, [
        { cmd: 'force', mag: 0, wave: { mag: 1875, period: 25, shape: 'square' } }
    ]);
});

test('keeps the wave beside the constant force and clears it on stop', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    shim.calls.length = 0;

    await wheel.sendReport(0x60, constantForce(-16383));
    await wheel.sendReport(0x60, periodicForce(3, 32764, 50));
    await wheel.sendReport(0x60, constantForce(-8192));
    await wheel.sendReport(0x60, new Uint8Array([0, 3, 137, 1]));
    await wheel.sendReport(0x60, new Uint8Array([0, 3, 137, 0]));

    assert.deepEqual(shim.calls, [
        { cmd: 'force', mag: -7500 },
        { cmd: 'force', mag: -7500, wave: { mag: 7500, period: 50, shape: 'sine' } },
        { cmd: 'force', mag: -3750, wave: { mag: 7500, period: 50, shape: 'sine' } },
        { cmd: 'force', mag: -3750 }
    ]);
});

test('drops a repeated wave and ignores periodic setup reports', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    shim.calls.length = 0;

    await wheel.sendReport(0x60, periodicSetup(2, 1));
    await wheel.sendReport(0x60, periodicSetup(3, 3));
    await wheel.sendReport(0x60, periodicForce(3, 16382, 50));
    await wheel.sendReport(0x60, periodicForce(3, 16382, 50));

    assert.deepEqual(shim.calls, [
        { cmd: 'force', mag: 0, wave: { mag: 3750, period: 50, shape: 'sine' } }
    ]);
});

test('releases the wave when the page closes the device', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();

    await wheel.sendReport(0x60, periodicForce(3, 32764, 50));
    shim.calls.length = 0;
    await wheel.close();

    assert.deepEqual(shim.calls, [{ cmd: 'force', mag: 0 }]);
});

test('drops repeated samples', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    shim.calls.length = 0;

    await wheel.sendReport(13, new Uint8Array([0, 0, 127]));
    await wheel.sendReport(13, new Uint8Array([0, 0, 127]));

    assert.equal(shim.calls.length, 1);
});

test('accepts an ArrayBuffer payload', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();
    shim.calls.length = 0;

    const payload = vm.runInNewContext('new Uint8Array([0, 0, 100]).buffer', shim.sandbox);
    await wheel.sendReport(13, payload);

    assert.deepEqual(shim.calls, [{ cmd: 'force', mag: scaled(100) }]);
});

test('releases the wheel on both legacy stop reports', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();

    await wheel.sendReport(13, new Uint8Array([0, 0, 100]));
    await wheel.sendReport(81, new Uint8Array([0, 0x03, 0]));
    assert.deepEqual(shim.calls[shim.calls.length - 1], { cmd: 'force', mag: 0 });

    await wheel.sendReport(13, new Uint8Array([0, 0, 100]));
    await wheel.sendReport(82, new Uint8Array([0x04, 0, 0]));
    assert.deepEqual(shim.calls[shim.calls.length - 1], { cmd: 'force', mag: 0 });
});

test('ignores reports that are not stop events', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();

    await wheel.sendReport(13, new Uint8Array([0, 0, 100]));
    const before = shim.calls.length;
    await wheel.sendReport(82, new Uint8Array([0x01, 0, 0]));

    assert.equal(shim.calls.length, before);
});

test('numbers effect slots from 1 and wraps at the profile limit', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();

    const seen = [];
    for (let i = 0; i < 10; i++) {
        const report = await wheel.receiveFeatureReport(22);
        assert.equal(report.getUint8(0), 0x16);
        assert.equal(report.getUint8(1), 0x01);
        seen.push(report.getUint8(2));
    }
    assert.deepEqual(seen, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);

    await wheel.sendFeatureReport(21);
    assert.equal((await wheel.receiveFeatureReport(22)).getUint8(2), 1);
});

test('releases the motor when the page closes the device', async function () {
    const shim = loadShim();
    const wheel = await shim.openWheel();

    await wheel.sendReport(13, new Uint8Array([0, 0, 100]));
    shim.calls.length = 0;
    await wheel.close();

    assert.deepEqual(shim.calls, [{ cmd: 'force', mag: 0 }]);
});

test('handles no devices and a cancelled picker without throwing', async function () {
    const shim = loadShim();

    assert.deepEqual(await shim.hid.getDevices(), []);
    assert.deepEqual(await shim.hid.requestDevice(), []);
});
