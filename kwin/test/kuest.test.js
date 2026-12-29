#!/usr/bin/env node
"use strict";

// Transport harness for the production script. It does not call private helpers
// or expose a test-only API from kuest.js. The only entry point is the same
// callDBus Exchange used by KWin at runtime.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const SCRIPT = fs.readFileSync(path.join(__dirname, "..", "kuest.js"), "utf8");

function signal() {
    const handlers = new Set();
    return {
        connect(fn) { handlers.add(fn); },
        disconnect(fn) { handlers.delete(fn); },
        emit(...args) { for (const fn of [...handlers]) fn(...args); },
    };
}
function output(name, x, y, width, height) {
    return {name, geometry: {x, y, width, height}};
}
function windowObject(id, overrides = {}) {
    return {
        internalId: id, resourceClass: "org.example.App", windowType: "Normal",
        caption: "Example app", pid: 42,
        frameGeometry: {x: 20, y: 30, width: 800, height: 600}, output: null,
        minimized: false, active: false, deleted: false, normalWindow: true,
        dialog: false, specialWindow: false, popupWindow: false, desktopWindow: false,
        appletPopup: false, tooltip: false, fullScreen: false, resizeable: true,
        dock: false, maximizeHorizontal: false, maximizeVertical: false,
        outputChanged: signal(),
        setMaximize(vertical, horizontal) {
            this.maximizeVertical = !!vertical;
            this.maximizeHorizontal = !!horizontal;
        },
        ...overrides,
    };
}
function harness({windows = [], outputs = []} = {}) {
    const events = {
        windowAdded: signal(), windowRemoved: signal(), screensChanged: signal(),
        outputAdded: signal(), outputRemoved: signal(),
    };
    const workspace = {
        screens: outputs, windowList: () => windows,
        set activeWindow(w) { for (const candidate of windows) candidate.active = candidate === w; },
        get activeWindow() { return windows.find(w => w.active); },
        sendClientToScreen(window, destination) {
            window.output = destination;
            window.outputChanged.emit();
        },
        ...events,
    };
    const exchanges = [], commands = [];
    let finish;
    const idle = new Promise(resolve => { finish = resolve; });
    const context = {
        workspace, print() {},
        callDBus(service, dbusPath, iface, method, payload, callback) {
            assert.deepStrictEqual(
                [service, dbusPath, iface, method],
                ["org.kuest.Desktop", "/org/kuest/Desktop", "org.kuest.Desktop", "Exchange"],
                "kuest.js must use the Desktop Exchange contract"
            );
            const request = JSON.parse(payload);
            exchanges.push(request);
            const next = commands.shift();
            setImmediate(() => {
                callback(next === undefined ? "" : JSON.stringify(next));
                if (next === undefined) finish();
            });
        },
    };
    vm.createContext(context);
    return {
        windows, outputs, exchanges,
        queue(...items) { commands.push(...items); },
        start() { vm.runInContext(SCRIPT, context, {filename: "kwin/kuest.js"}); },
        async wait() { await idle; },
    };
}

async function lifecycleThroughExchange() {
    const physical = output("DP-1", 0, 0, 1920, 1080);
    const virtual = output("Virtual-kuest-window:app", 3000, 0, 800, 600);
    const app = windowObject("app", {output: physical, active: true,
        frameGeometry: {x: 111, y: 222, width: 640, height: 480}});
    const h = harness({windows: [app], outputs: [physical, virtual]});
    h.queue(
        {seq: 1, op: "snapshot"},
        {seq: 2, op: "assign", id: "app", output: virtual.name, maxH: true, maxV: false},
        {seq: 3, op: "snapshot"},
        {seq: 4, op: "minimize", id: "app"},
        {seq: 5, op: "snapshot"},
        {seq: 6, op: "release", id: "app"},
        {seq: 7, op: "snapshot"},
        {seq: 8, op: "focus", id: "app"},
    );
    h.start();
    await h.wait();
    assert.strictEqual(h.exchanges.length, 9, "initial request plus one response per command");
    assert.strictEqual(h.exchanges[0].seq, undefined, "script starts with an unsequenced handshake");
    assert.strictEqual(h.exchanges[1].seq, 1);
    assert.strictEqual(h.exchanges[2].seq, 2);
    assert.strictEqual(h.exchanges[3].data.windows[0].output, virtual.name);
    assert.strictEqual(h.exchanges[5].data.windows[0].minimized, true);
    assert.strictEqual(h.exchanges[7].data.windows[0].output, physical.name);
    assert.strictEqual(JSON.stringify(app.frameGeometry), JSON.stringify({x: 111, y: 222, width: 640, height: 480}),
        "release restores the original geometry");
    assert.strictEqual(app.minimized, true, "minimize is retained until the host changes it");
    assert.strictEqual(h.exchanges[8].data.focused, false, "must not activate minimized/unassigned windows");
    assert.strictEqual(app.maximizeHorizontal, true, "release restores the saved maximize state");
}

async function repairAfterMissedOutputSignal() {
    const physical = output("DP-1", 0, 0, 1920, 1080);
    const virtual = output("Virtual-kuest-1", 3000, 0, 800, 600);
    const app = windowObject("app", {output: physical});
    const h = harness({windows: [app], outputs: [physical, virtual]});
    h.queue(
        {seq: 1, op: "assign", id: "app", output: virtual.name},
        {toJSON() {
            app.output = physical; // Hotplug without an outputChanged signal.
            return {seq: 2, op: "repair", id: "app"};
        }},
        {seq: 3, op: "snapshot"},
        {seq: 4, op: "focus", id: "app"},
    );
    h.start();
    await h.wait();
    assert.strictEqual(h.exchanges[4].data.focused, true);
    assert.strictEqual(h.exchanges[2].error, undefined);
    assert.strictEqual(h.exchanges[3].data.windows[0].output, virtual.name);
}

async function snapshotFiltersWindowsAndFindsPopups() {
    const physical = output("DP-1", 0, 0, 1920, 1080);
    const app = windowObject("app", {output: physical});
    const dialog = windowObject("dialog", {output: physical, dialog: true, normalWindow: false});
    const dock = windowObject("dock", {output: physical, dock: true, resourceClass: "plasmashell",
        windowType: "Dock", caption: "Panel"});
    const popup = windowObject("popup", {output: physical, resourceClass: "org.kde.plasmashell",
        normalWindow: false, popupWindow: true, caption: "Applet popup"});
    const tooltip = windowObject("tooltip", {output: physical, resourceClass: "plasmashell",
        normalWindow: false, tooltip: true, caption: "Tooltip"});
    const desktop = windowObject("desktop", {output: physical, resourceClass: "plasmashell",
        normalWindow: false, desktopWindow: true});
    const utility = windowObject("utility", {output: physical, normalWindow: false, windowType: "Utility"});
    const special = windowObject("special", {output: physical, specialWindow: true});
    const hiddenPopup = windowObject("hidden-popup", {output: physical, resourceClass: "plasmashell",
        normalWindow: false, popupWindow: true, minimized: true});
    const h = harness({windows: [app, dialog, dock, popup, tooltip, desktop, utility, special, hiddenPopup],
        outputs: [physical]});
    h.queue({seq: 1, op: "snapshot"});
    h.start();
    await h.wait();
    const state = h.exchanges[1].data;
    assert.deepStrictEqual(state.windows.map(w => w.id).sort(), ["app", "dialog", "dock"]);
    assert.deepStrictEqual(state.popups.map(w => w.id).sort(), ["popup", "tooltip"]);
    assert.strictEqual(state.windows.find(w => w.id === "dock").dock, true);
}

async function runnerIsOnlyARealDockPopup() {
    const physical = output("DP-1", 0, 0, 1920, 1080);
    const dockOutput = output("Virtual-kuest-0", 3000, 0, 1920, 800);
    const runner = windowObject("runner", {output: dockOutput, resourceClass: "org.kde.krunner"});
    const physicalRunner = windowObject("physical-runner", {output: physical, resourceClass: "krunner"});
    const unrelated = windowObject("other", {output: physical});
    const h = harness({windows: [runner, physicalRunner, unrelated], outputs: [physical, dockOutput]});
    h.queue({seq: 1, op: "snapshot"});
    h.start();
    await h.wait();
    assert.deepStrictEqual(h.exchanges[1].data.windows.map(w => w.id), ["other"]);
    assert.deepStrictEqual(h.exchanges[1].data.popups.map(w => w.id), ["runner"]);
    assert.strictEqual(physicalRunner.output, physical);
}
async function errorsAreReturnedThroughExchangeWithoutMutation() {
    const physical = output("DP-1", 0, 0, 1920, 1080);
    const app = windowObject("app", {output: physical});
    const h = harness({windows: [app], outputs: [physical]});
    h.queue(
        {seq: 1, op: "assign", id: "app", output: "DP-1"},
        {seq: 2, op: "snapshot"},
    );
    h.start();
    await h.wait();
    assert.match(h.exchanges[1].error, /Missing destination DP-1/);
    assert.strictEqual(app.output, physical, "a rejected assignment leaves the window untouched");
}

async function spectacleSelectionStaysOnOriginalOutput() {
    const physical=output("DP-1",0,0,1920,1080);
    const virtual=output("Virtual-kuest-1",3000,0,1200,800);
    const app=windowObject("app",{output:virtual});
    const props={resourceClass:"org.kde.spectacle",tag:"region-editor",fullScreen:true};
    const a=windowObject("selection",{...props,output:virtual});
    const b=windowObject("physical-selection",{...props,output:physical});
    const result=windowObject("result",{resourceClass:"org.kde.spectacle",output:physical});
    const h=harness({windows:[app,a,b,result],outputs:[physical,virtual]});
    h.queue({seq:1,op:"snapshot"},{seq:2,op:"focus_capture",id:"selection"});
    h.start(); await h.wait();
    assert.deepStrictEqual(h.exchanges[1].data.windows.map(w=>w.id).sort(),["app","result"]);
    assert.deepStrictEqual(h.exchanges[1].data.capture_overlays.map(w=>w.id),["selection"]);
    assert.strictEqual(h.exchanges[2].data.focused,true);
    assert.strictEqual(b.output,physical);
}
(async () => {
    await lifecycleThroughExchange();
    await repairAfterMissedOutputSignal();
    await snapshotFiltersWindowsAndFindsPopups();
    await runnerIsOnlyARealDockPopup();
    await spectacleSelectionStaysOnOriginalOutput();
    await errorsAreReturnedThroughExchangeWithoutMutation();
    console.log("kwin kuest DBus Exchange tests passed");
})().catch(error => {
    console.error(error.stack || error);
    process.exitCode = 1;
});
