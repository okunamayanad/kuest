// Loaded only for the lifetime of a headset session. One outstanding D-Bus
// request lets the host issue commands without polling KWin on a timer.
(function () {
    "use strict";
    const assignments = {};
    function name(o) { return o ? String(o.name) : ""; }
    function output(n) { return workspace.screens.find(o => name(o) === n); }
    function id(w) { return String(w.internalId); }
    function find(key) { return workspace.windowList().find(w => id(w) === key); }
    function shell(w) { return /^(org\.kde\.)?plasmashell$/i.test(String(w.resourceClass)); }
    function panel(w) { return w.dock && shell(w); }
    function runner(w) {
        return /^(org\.kde\.)?krunner(?:\.desktop)?$/i.test(String(w.resourceClass)) ||
               /^(org\.kde\.)?krunner(?:\.desktop)?$/i.test(String(w.desktopFileName));
    }
    function captureOverlay(w) {
        const app = /^(org[.]kde[.])?spectacle([.]desktop)?$/i;
        return String(w.tag || "") === "region-editor" &&
            (app.test(String(w.resourceClass)) || app.test(String(w.desktopFileName)));
    }
    function rect(g) {
        return {x: g.x, y: g.y, width: g.width, height: g.height};
    }
    function describe(w) {
        const g = rect(w.frameGeometry);
        g.id = id(w);
        g.title = String(w.caption || "");
        g.dock = !!panel(w);
        g.output = name(w.output);
        g.active = !!w.active;
        g.minimized = !!w.minimized;
        g.pid = Number(w.pid);
        return g;
    }
    function locker(w) {
        const app = /^(org[.]kde[.])?(kscreenlocker[_-]greet|kscreenlocker)([.]desktop)?$/i;
        return app.test(String(w.resourceClass)) || app.test(String(w.desktopFileName));
    }
    function snapshot() {
        const windows = [], popups = [], captureOverlays = [];
        for (const w of workspace.windowList()) {
            if (w.deleted || !w.output || locker(w)) continue;
            // KRunner is a native layer-shell popup even when KWin reports
            // a normal window type. Never allocate it a separate Quest slot.
            if (captureOverlay(w)) {
                if (!w.minimized && name(w.output).startsWith("Virtual-kuest-"))
                    captureOverlays.push(describe(w));
            } else if (runner(w)) {
                if (!w.minimized && w.output.name === "Virtual-kuest-0")
                    popups.push(describe(w));
            } else if (panel(w) || ((w.normalWindow || w.dialog) && !w.specialWindow &&
                              !shell(w) && !w.popupWindow)) {
                windows.push(describe(w));
            } else if (shell(w) && !w.desktopWindow &&
                       !w.minimized && (w.appletPopup || w.popupWindow || w.dialog || w.tooltip)) {
                popups.push(describe(w));
            }
        }
        const outputs = workspace.screens.map(o => {
            const g = rect(o.geometry);
            g.name = name(o);
            return g;
        });
        return {windows: windows, outputs: outputs, popups: popups, capture_overlays:captureOverlays};
    }
    function move(w, o, g) {
        // Never pass a missing or retained output QObject to sendClientToScreen.
        if (!o || !o.geometry || !w.output) return;
        if (name(w.output) !== name(o)) workspace.sendClientToScreen(w, o);
        if (w.fullScreen) return;
        if (w.resizeable !== false) w.frameGeometry = rect(g);
        else {
            const r = rect(w.frameGeometry);
            r.x = g.x + Math.max(0, (g.width - r.width) / 2);
            r.y = g.y + Math.max(0, (g.height - r.height) / 2);
            w.frameGeometry = r;
        }
    }
    function repair(key) {
        const a = assignments[key];
        const w = find(key);
        if (!w || !a || a.busy || w.minimized) return;
        const o = output(a.target);
        if (o && name(w.output) !== a.target) {
            a.busy = true;
            try { move(w, o, o.geometry); }
            finally { a.busy = false; }
        }
    }
    function release(key) {
        const a = assignments[key];
        delete assignments[key];
        const w = find(key);
        if (!a || !w) return;
        if (w.outputChanged) w.outputChanged.disconnect(a.repair);
        const o = (!a.original.startsWith("Virtual-kuest-") && output(a.original)) ||
            workspace.screens.find(s => !name(s).startsWith("Virtual-kuest-"));
        if (!o) return;
        move(w, o, a.original === name(o) ? a.geometry : o.geometry);
        if (a.maxH || a.maxV) w.setMaximize(a.maxV, a.maxH);
    }
    function run(c) {
        if (c.op === "noop") return {};
        if (c.op === "snapshot") return snapshot();
        if (c.op === "repair") { repair(c.id); return {}; }
        if (c.op === "release") { release(c.id); return {}; }
        if (c.op === "restore") { Object.keys(assignments).forEach(release); return {}; }
        const w = find(c.id);
        if (!w) return {gone:true};
        if (panel(w)) throw new Error("Panel placement belongs to Plasma");
        if (c.op === "minimize") { w.minimized = true; return {minimized: w.minimized}; }
        if (c.op === "focus_capture") {
            if (!captureOverlay(w) || w.minimized || !name(w.output).startsWith("Virtual-kuest-"))
                return {focused:false};
            workspace.activeWindow = w;
            return {focused:!!w.active};
        }
        if (c.op === "focus") {
            // Native focus only; a pointer crossing a panel is not activation.
            if (w.minimized || !assignments[c.id]) return {focused:false};
            workspace.activeWindow = w;
            return {focused: !!w.active};
        }
        if (c.op !== "assign") throw new Error("Unknown operation");
        const o = output(c.output);
        if (!o || !o.geometry || !c.output.startsWith("Virtual-kuest-"))
            throw new Error("Missing destination " + c.output);
        if (!assignments[c.id]) {
            const repairWindow = () => repair(c.id);
            assignments[c.id] = {original:name(w.output), geometry:rect(w.frameGeometry),
                                 maxH: c.maxH, maxV:c.maxV, repair:repairWindow, busy:true};
            if (w.outputChanged) w.outputChanged.connect(repairWindow);
        }
        const a = assignments[c.id];
        a.target = c.output;
        a.busy = true;
        try {
            if (!w.fullScreen && (a.maxH || a.maxV)) w.setMaximize(false, false);
            move(w, o, o.geometry);
        } finally { a.busy = false; }
        return {};
    }
    workspace.screensChanged.connect(() => Object.keys(assignments).forEach(repair));
    function exchange(result) {
        callDBus("org.kuest.Desktop", "/org/kuest/Desktop", "org.kuest.Desktop", "Exchange",
                 JSON.stringify(result), function (raw) {
            if (!raw) { run({op:"restore"}); return; }
            let c;
            try { c = JSON.parse(raw); exchange({seq:c.seq, data:run(c)}); }
            catch (e) { exchange({seq:c && c.seq, error:String(e)}); }
        });
    }
    exchange({});
})();
