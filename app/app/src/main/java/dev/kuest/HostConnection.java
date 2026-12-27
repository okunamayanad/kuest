package dev.kuest;

import android.app.ActivityOptions;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.Rect;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Semaphore;
import org.json.JSONObject;

/** One reconnecting connection shared by the dock and all app windows. */
public final class HostConnection {
    public interface Listener {
        void onFrame(int slot, int generation, int width, int height, long ptsUs, byte[] data,
            float[] regions);
        void onSlotOpen(int slot, int generation, String title);
        void onSlotClose(int slot, int generation);
        void onHostOff();
        default void onHostFocus(int slot, int generation, long sequence) {}
        void onConnectionState(boolean connected, String message);
    }
    private static final String TAG = "KUEST";
    private static final HostConnection INSTANCE = new HostConnection();
    private final Map<Integer, Listener> listeners = new ConcurrentHashMap<>();
    // The Activity for a slot can start after the host has already reassigned it.
    private final Map<Integer, Open> desired = new ConcurrentHashMap<>();
    private final Semaphore frameBudget = new Semaphore(24);
    private final long[] lastQueueLog = new long[HostProtocol.MAX_STREAM_ID + 1];
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Object writeLock = new Object();
    private final AudioBridge audio = new AudioBridge();
    private final ExecutorService writer =
        Executors.newSingleThreadExecutor(r -> new Thread(r, "kuest-host-writer"));
    private volatile boolean wanted, connected, hostOff;
    private volatile String host = "127.0.0.1";
    private volatile int port = HostProtocol.DEFAULT_PORT;
    private volatile Socket socket;
    private volatile OutputStream output;
    private volatile long connectionEpoch;
    private Thread thread;
    private Context context;
    private boolean requestLaunchBounds;
    private static final class Open {
        final int generation;
        final String title;
        final int width, height;
        Open(int generation, String title, int width, int height) {
            this.generation = generation;
            this.title = title;
            this.width = width;
            this.height = height;
        }
    }
    public static HostConnection get() {
        return INSTANCE;
    }
    private HostConnection() {}

    public synchronized void configure(Context context, String host, int port,
        boolean testLaunchBounds) {
        this.context = context.getApplicationContext();
        // Android exposes 2D launch bounds, not a Horizon world-space pose.
        // On this headset freeform support is absent; keep native defaults
        // unless the optional diagnostic is explicitly enabled.
        requestLaunchBounds = this.context.getPackageManager().hasSystemFeature(
            PackageManager.FEATURE_FREEFORM_WINDOW_MANAGEMENT)
            || (testLaunchBounds && this.context.getPackageManager().hasSystemFeature(
                PackageManager.FEATURE_PICTURE_IN_PICTURE));
        if (host != null && !host.isEmpty())
            this.host = host;
        if (port > 0 && port <= 65535)
            this.port = port;
        hostOff = false;
        ensureRunning();
    }
    public synchronized void register(int slot, int generation, Listener listener) {
        Open open = desired.get(slot);
        if (slot != 0 && (open == null || open.generation != generation)) {
            listener.onHostOff();
            return;
        }
        listeners.put(slot, listener);
        if (slot == 0 && open != null && generation != open.generation)
            listener.onSlotOpen(slot, open.generation, open.title);
    }
    public void unregister(int slot, Listener listener) {
        listeners.remove(slot, listener);
    }
    public void ready(int slot, int generation) {
        sendSlotJson("ready", slot, generation);
    }
    public void focus(int slot, int generation, long acknowledgedSequence) {
        JSONObject event = base("focus", slot, generation);
        if (acknowledgedSequence != 0) {
            try {
                event.put("ack", acknowledgedSequence);
            } catch (Exception ignored) {}
        }
        sendJson(event.toString());
    }
    public void key(int slot, int generation, int code, boolean down) {
        JSONObject o = base("key", slot, generation);
        try {
            o.put("code", code);
            o.put("down", down);
        } catch (Exception ignored) {}
        sendJson(o.toString());
    }
    public void releaseKeys(int slot, int generation) {
        sendSlotJson("keys_release", slot, generation);
    }
    public void minimize(int slot, int generation) {
        sendSlotJson("minimize", slot, generation);
    }
    public void resize(int slot, int generation, int width, int height) {
        JSONObject o = base("resize", slot, generation);
        try {
            o.put("width", width);
            o.put("height", height);
        } catch (Exception ignored) {
        }
        sendJson(o.toString());
    }
    public void input(
        int slot, int generation, String kind, float x, float y, int button, float dx, float dy) {
        JSONObject o = base("input", slot, generation);
        try {
            o.put("kind", kind);
            o.put("x", x);
            o.put("y", y);
            if (button != 0)
                o.put("button", button);
            if (dx != 0)
                o.put("dx", dx);
            if (dy != 0)
                o.put("dy", dy);
        } catch (Exception ignored) {
        }
        sendJson(o.toString());
    }
    public void setMicrophoneAllowed(boolean allowed) {
        audio.setMicrophoneAllowed(allowed);
    }
    public void microphonePermissionChanged() {
        audio.permissionChanged();
    }
    public void dockClosed(int generation) {
        sendSlotJson("off", 0, generation);
        hostOff = true;
    }
    private JSONObject base(String type, int slot, int generation) {
        JSONObject o = new JSONObject();
        try {
            o.put("type", type);
            o.put("slot", slot);
            o.put("generation", generation);
        } catch (Exception ignored) {
        }
        return o;
    }
    private void sendSlotJson(String type, int slot, int generation) {
        sendJson(base(type, slot, generation).toString());
    }
    private synchronized void ensureRunning() {
        wanted = true;
        if (thread == null || !thread.isAlive()) {
            thread = new Thread(this::run, "kuest-host-connection");
            thread.start();
        }
    }
    private void run() {
        long backoff = 400;
        while (wanted && !hostOff) {
            try {
                Socket candidate = new Socket();
                candidate.setTcpNoDelay(true);
                candidate.connect(new InetSocketAddress(host, port), 2500);
                socket = candidate;
                output = candidate.getOutputStream();
                ++connectionEpoch;
                connected = true;
                backoff = 400;
                writeDirect(candidate.getOutputStream(),
                    "{\"type\":\"hello\",\"version\":1,\"dock_regions\":true,\"focus_sync\":true,\"audio_v1\":true}");
                state(true, "Connected");
                readLoop(candidate);
            } catch (Exception e) {
                if (wanted && !hostOff)
                    Log.w(TAG, "host connection", e);
            } finally {
                audio.stop();
                connected = false;
                desired.clear();
                closeSocket();
            }
            if (wanted && !hostOff) {
                state(false, "Reconnecting");
                try {
                    Thread.sleep(backoff);
                } catch (InterruptedException ignored) {
                    Thread.currentThread().interrupt();
                }
                backoff = Math.min(backoff * 2, 8000);
            }
        }
    }
    private void readLoop(Socket candidate) throws IOException {
        BufferedInputStream in = new BufferedInputStream(candidate.getInputStream());
        while (wanted && !candidate.isClosed()) {
            int first = in.read();
            if (first < 0)
                return;
            if (first == '{')
                readControl(in, (byte) first);
            else if (first == 'K')
                readKst1(in);
            else
                throw new IOException("unknown stream record");
        }
    }
    private void readControl(BufferedInputStream in, byte first) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        b.write(first);
        int n;
        while ((n = in.read()) >= 0 && n != '\n') {
            if (b.size() >= 8192)
                throw new IOException("control record too long");
            b.write(n);
        }
        try {
            handleControl(new JSONObject(new String(b.toByteArray(), StandardCharsets.UTF_8)));
        } catch (Exception e) {
            Log.w(TAG, "bad control message", e);
        }
    }
    private void handleControl(JSONObject o) {
        String type = o.optString("type");
        if ("welcome".equals(type)) {
            Socket active = socket;
            if (active != null && active.getInetAddress().isLoopbackAddress())
                audio.start(context, o.optInt("audio_port", 0), o.optString("audio_token", ""));
        } else if ("slot_open".equals(type)) {
            int slot = o.optInt("slot", -1), gen = o.optInt("generation", 0);
            if (valid(slot)) {
                Open open = new Open(gen, o.optString("title", ""),
                    o.optInt("width", 0), o.optInt("height", 0));
                desired.put(slot, open);
                main.post(() -> {
                    if (desired.get(slot) != open)
                        return;
                    Listener current = listeners.get(slot);
                    if (current != null)
                        current.onSlotOpen(slot, gen, open.title);
                    else
                        launch(slot, open);
                });
            }
        } else if ("slot_close".equals(type)) {
            int slot = o.optInt("slot", -1), gen = o.optInt("generation", 0);
            Open old = desired.get(slot);
            if (old != null && old.generation == gen && desired.remove(slot, old)) {
                main.post(() -> {
                    Listener current = listeners.get(slot);
                    if (current != null)
                        current.onSlotClose(slot, gen);
                });
            }
        } else if ("focus".equals(type)) {
            int slot = o.optInt("slot", -1), gen = o.optInt("generation", 0);
            long seq = o.optLong("seq", 0);
            Open open = desired.get(slot);
            if (valid(slot) && slot != 0 && open != null && open.generation == gen && seq > 0) {
                long epoch = connectionEpoch;
                main.post(() -> {
                    if (epoch != connectionEpoch || desired.get(slot) != open)
                        return;
                    Listener current = listeners.get(slot);
                    if (current != null)
                        current.onHostFocus(slot, gen, seq);
                });
            }
        } else if ("off".equals(type)) {
            hostOff = true;
            wanted = false;
            audio.stop();
            desired.clear();
            closeSocket();
            for (Listener l : listeners.values()) main.post(l::onHostOff);
        } else if ("ping".equals(type))
            sendJson("{\"type\":\"pong\"}");
    }
    private void readKst1(BufferedInputStream in) throws IOException {
        byte[] rest = new byte[3];
        readFully(in, rest);
        if (rest[0] != 'S' || rest[1] != 'T' || rest[2] != '1')
            throw new IOException("invalid KST1 magic");
        byte[] sizes = new byte[6];
        readFully(in, sizes);
        ByteBuffer h = ByteBuffer.wrap(sizes).order(ByteOrder.BIG_ENDIAN);
        int hl = h.getShort() & 0xffff, pl = h.getInt();
        if (hl <= 0 || pl < 0 || pl > HostProtocol.MAX_PAYLOAD)
            throw new IOException("invalid KST1 sizes");
        byte[] hb = new byte[hl], payload = new byte[pl];
        readFully(in, hb);
        readFully(in, payload);
        try {
            JSONObject o = new JSONObject(new String(hb, StandardCharsets.UTF_8));
            int slot = o.optInt("slot", -1), gen = o.optInt("generation", 0);
            if (valid(slot))
                deliver(slot, gen, o.optInt("width", 1280), o.optInt("height", 800),
                    o.optLong("pts_us", System.nanoTime() / 1000), payload, connectionEpoch,
                    slot == 0 ? DockView.parseRegions(o.optJSONArray("regions")) : null);
        } catch (Exception e) {
            throw new IOException("bad KST1 header", e);
        }
    }
    private static void readFully(BufferedInputStream in, byte[] data) throws IOException {
        int p = 0, n;
        while (p < data.length && (n = in.read(data, p, data.length - p)) > 0) p += n;
        if (p != data.length)
            throw new IOException("unexpected EOF");
    }
    private boolean valid(int slot) {
        return slot >= 0 && slot <= HostProtocol.MAX_STREAM_ID;
    }
    private void deliver(int slot, int generation, int width, int height, long pts, byte[] frame,
        long epoch, float[] regions) {
        Listener l = listeners.get(slot);
        if (l == null)
            return;
        // Backpressure the reader instead of queuing unlimited encoded frames.
        // Dropping a random AVC reference picture would corrupt later frames.
        final boolean stats = Log.isLoggable(TAG, Log.DEBUG);
        final long queuedAt = stats ? android.os.SystemClock.elapsedRealtime() : 0;
        frameBudget.acquireUninterruptibly();
        main.post(() -> {
            try {
                if (epoch == connectionEpoch && listeners.get(slot) == l) {
                    if (stats) {
                        long now = android.os.SystemClock.elapsedRealtime();
                        long delay = now - queuedAt;
                        if (delay >= 40 && now - lastQueueLog[slot] > 2000) {
                            lastQueueLog[slot] = now;
                            Log.d(TAG, "frame queue slot=" + slot + " wait_ms=" + delay);
                        }
                    }
                    l.onFrame(slot, generation, width, height, pts, frame, regions);
                }
            } finally {
                frameBudget.release();
            }
        });
    }
    private void launch(int slot, Open open) {
        if (slot == 0 || context == null || !connected || hostOff)
            return;
        Intent i = new Intent(context, StreamActivity.class)
                       .putExtra(StreamActivity.EXTRA_STREAM_ID, slot)
                       .putExtra(StreamActivity.EXTRA_GENERATION, open.generation)
                       .putExtra(StreamActivity.EXTRA_TITLE, open.title);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NEW_DOCUMENT
            | Intent.FLAG_ACTIVITY_MULTIPLE_TASK | Intent.FLAG_ACTIVITY_LAUNCH_ADJACENT);
        i.setData(android.net.Uri.parse("kuest://stream/" + slot + "/" + open.generation));
        if (requestLaunchBounds && validLaunchSize(open.width, open.height)) {
            try {
                // Request the initial pixel extent once; never use it to
                // reposition an existing task. Horizon can ignore the hint.
                ActivityOptions options = ActivityOptions.makeBasic().setLaunchBounds(
                    new Rect(0, 0, open.width, open.height));
                context.startActivity(i, options.toBundle());
                Log.i(TAG, "requested launch bounds slot=" + slot + " "
                    + open.width + "x" + open.height);
                return;
            } catch (IllegalArgumentException | SecurityException e) {
                Log.w(TAG, "launch bounds rejected; use native default", e);
            }
        }
        context.startActivity(i);
    }
    private static boolean validLaunchSize(int width, int height) {
        return width >= 320 && width <= 3840 && height >= 240 && height <= 2160;
    }
    private void sendJson(String json) {
        final byte[] line = (json + "\n").getBytes(StandardCharsets.UTF_8);
        final long enqueuedEpoch = connectionEpoch;
        if (!connected)
            return;
        writer.execute(() -> {
            OutputStream out = output;
            Socket expected = socket;
            long epoch = enqueuedEpoch;
            if (!connected || out == null || expected == null)
                return;
            try {
                synchronized (writeLock) {
                    if (!connected || epoch != connectionEpoch || socket != expected
                        || output != out)
                        return;
                    out.write(line);
                    out.flush();
                }
            } catch (IOException e) {
                Log.w(TAG, "host write", e);
            }
        });
    }
    private void writeDirect(OutputStream out, String json) throws IOException {
        synchronized (writeLock) {
            out.write((json + "\n").getBytes(StandardCharsets.UTF_8));
            out.flush();
        }
    }
    private void state(boolean c, String message) {
        for (Listener l : listeners.values()) main.post(() -> l.onConnectionState(c, message));
    }
    private synchronized void closeSocket() {
        try {
            if (socket != null)
                socket.close();
        } catch (IOException ignored) {
        }
        socket = null;
        output = null;
    }
}
