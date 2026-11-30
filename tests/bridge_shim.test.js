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

/** Force the shim would send for a signed 8-bit report value. */
function scaled(signed) {
    return Math.round((signed / 127) * 10000 * 0.75);
}

/**
 * Load the shim with the given devices attached. Each call gets a fresh
 * context, so slot counters and dedupe state never leak between tests.
 */
function loadShim(devices) {
    const calls = [];
    const attached = { list: devices || [] };
    const sandbox = {
        console: { log: function () {} },
        fetch: function () { return Promise.reject(new Error('offline')); },
        navigator: {
            hid: {
                getDevices: async function () { return attached.list; },
                requestDevice: async function () { return attached.list[0] || null; }
            }
        },
        __ffbSend: function (message) { calls.push(JSON.parse(message)); }
    };
    sandbox.window = sandbox;
    vm.runInNewContext(SHIM_SOURCE, sandbox, { filename: 'bridge.js' });

    return {
        calls: calls,
        attached: attached,
        sandbox: sandbox,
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

test('releases the wheel on both stop reports', async function () {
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
    assert.equal(await shim.hid.requestDevice(), null);
});
