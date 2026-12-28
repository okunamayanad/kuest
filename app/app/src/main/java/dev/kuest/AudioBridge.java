package dev.kuest;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;
import android.os.Process;
import android.util.Log;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;

/** One USB or pinned TLS authenticated duplex PCM connection, separate from video/control. */
final class AudioBridge {
    private static final String TAG = "KUEST-AUDIO";
    private static final int RATE = 48000, SPEAKER_BYTES = 3840, MIC_BYTES = 1920;
    private static final byte[] MAGIC = {'K', 'U', 'A', '1'};
    private Context context;
    private boolean microphoneAllowed = true;
    private int port;
    private byte[] token;
    private TransportPairing pairing;
    private Worker worker;

    synchronized void start(Context context, int port, String tokenHex, TransportPairing pairing) {
        stop();
        if (context == null || port <= 0 || port > 65535 || tokenHex.length() != 64)
            return;
        byte[] key = new byte[32];
        for (int i = 0; i < key.length; i++) {
            int hi = Character.digit(tokenHex.charAt(i * 2), 16);
            int lo = Character.digit(tokenHex.charAt(i * 2 + 1), 16);
            if (hi < 0 || lo < 0) return;
            key[i] = (byte)((hi << 4) | lo);
        }
        this.context = context.getApplicationContext();
        this.port = port;
        this.token = key;
        this.pairing = pairing;
        launch();
    }

    private boolean micGranted() {
        return microphoneAllowed && context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
            == PackageManager.PERMISSION_GRANTED;
    }

    private void launch() {
        worker = new Worker(port, token, micGranted(), pairing);
        worker.thread.start();
    }

    synchronized void setMicrophoneAllowed(boolean allowed) {
        microphoneAllowed = allowed;
        permissionChanged();
    }

    synchronized void permissionChanged() {
        if (token != null && worker != null && worker.micRequested != micGranted()) {
            worker.stop();
            launch();
        }
    }

    synchronized void stop() {
        if (worker != null) worker.stop();
        worker = null;
        token = null;
        pairing = null;
        context = null;
    }

    private static final class Worker implements Runnable {
        final int port;
        final byte[] token;
        final boolean micRequested;
        final TransportPairing pairing;
        final Thread thread;
        volatile boolean stopped;
        volatile Socket socket;
        private volatile boolean micFailed;

        Worker(int port, byte[] token, boolean micRequested, TransportPairing pairing) {
            this.port = port;
            this.token = token;
            this.micRequested = micRequested;
            this.pairing = pairing;
            thread = new Thread(this, "kuest-audio-playback");
        }

        void stop() {
            stopped = true;
            close(socket);
            thread.interrupt();
        }

        private static void close(Socket s) {
            if (s != null) {
                try { s.close(); } catch (IOException ignored) {}
            }
        }

        @Override public void run() {
            Process.setThreadPriority(Process.THREAD_PRIORITY_AUDIO);
            long delay = 400;
            while (!stopped) {
                Socket s = null;
                try {
                    if (stopped) return;
                    s = pairing != null ? pairing.connect(port) : new Socket();
                    socket = s;
                    if (stopped) return;
                    s.setTcpNoDelay(true);
                    s.setReceiveBufferSize(16384);
                    s.setSendBufferSize(8192);
                    // Only USB uses plaintext loopback. Wi-Fi is already pinned TLS.
                    if (pairing == null)
                        s.connect(new InetSocketAddress("127.0.0.1", port), 2500);
                    s.setSoTimeout(7000);
                    duplex(s);
                    delay = 400;
                } catch (Exception e) {
                    if (!stopped) Log.i(TAG, "audio disconnected");
                } finally {
                    close(s);
                    socket = null;
                }
                if (!stopped) {
                    try { Thread.sleep(delay); }
                    catch (InterruptedException ignored) { return; }
                    delay = Math.min(4000, delay * 2);
                }
            }
        }

        private void duplex(Socket s) throws IOException {
            AudioRecord record = null;
            if (micRequested && !micFailed) {
                try {
                    record = createRecord();
                } catch (RuntimeException e) {
                    micFailed = true;
                    Log.w(TAG, "microphone unavailable; keeping playback");
                }
            }
            final AudioRecord mic = record;
            Thread recorder = null;
            AudioTrack track = null;
            try {
                OutputStream out = s.getOutputStream();
                DataInputStream in = new DataInputStream(s.getInputStream());
                out.write(MAGIC);
                out.write(token);
                out.write(mic == null ? 0 : 1);
                out.flush();
                if (in.readUnsignedByte() != 6)
                    throw new IOException("audio handshake rejected");
                int acceptedMic = in.readUnsignedByte();
                if (acceptedMic > 1 || (acceptedMic == 1 && mic == null))
                    throw new IOException("invalid microphone capability");
                s.setSoTimeout(0);
                if (stopped) return;
                Log.i(TAG, (pairing == null ? "USB" : "Wi-Fi") + " audio connected; microphone=" + (acceptedMic == 1));
                if (acceptedMic == 1) {
                    recorder = new Thread(() -> {
                        Process.setThreadPriority(Process.THREAD_PRIORITY_AUDIO);
                        try {
                            mic.startRecording();
                            if (mic.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING)
                                throw new IllegalStateException("microphone not recording");
                            byte[] frame = new byte[MIC_BYTES];
                            while (!stopped && !s.isClosed()) {
                                int pos = 0;
                                while (pos < frame.length) {
                                    int n = mic.read(frame, pos, frame.length - pos,
                                        AudioRecord.READ_BLOCKING);
                                    if (n <= 0) throw new IllegalStateException("microphone read failed");
                                    pos += n;
                                }
                                if (stopped || s.isClosed()) return;
                                out.write(frame);
                            }
                        } catch (IOException e) {
                            // Transport failure is not a failed microphone.
                        } catch (RuntimeException e) {
                            if (!stopped && !s.isClosed()) {
                                micFailed = true;
                                Log.w(TAG, "microphone stopped; falling back to playback");
                            }
                        } finally {
                            close(s);
                        }
                    }, "kuest-audio-mic");
                    recorder.start();
                }
                track = createTrack();
                byte[] data = new byte[SPEAKER_BYTES];
                boolean playing = false;
                while (!stopped && !s.isClosed()) {
                    in.readFully(data);
                    if (!playing) {
                        track.play();
                        playing = true;
                        Log.i(TAG, "first PC audio PCM frame; playback active");
                    }
                    // PCM frames have no dependencies. Bound queued latency:
                    // drop the rest if playback cannot accept data promptly.
                    int pos = 0;
                    long until = System.nanoTime() + 80000000L;
                    while (pos < data.length && !stopped && System.nanoTime() < until) {
                        int n = track.write(data, pos, data.length - pos, AudioTrack.WRITE_NON_BLOCKING);
                        if (n < 0) throw new IOException("audio playback failed");
                        pos += n;
                        if (n == 0) {
                            try { Thread.sleep(2); }
                            catch (InterruptedException e) { return; }
                        }
                    }
                }
            } finally {
                close(s);
                if (mic != null) {
                    try { mic.stop(); } catch (RuntimeException ignored) {}
                    if (recorder != null) {
                        try { recorder.join(1500); }
                        catch (InterruptedException ignored) {}
                    }
                    mic.release();
                }
                if (track != null) {
                    try { track.stop(); } catch (RuntimeException ignored) {}
                    track.release();
                }
            }
        }

        private static AudioRecord createRecord() {
            int min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT);
            if (min <= 0) throw new IllegalStateException("unsupported microphone format");
            AudioRecord record = new AudioRecord.Builder()
                .setAudioSource(MediaRecorder.AudioSource.MIC)
                .setAudioFormat(new AudioFormat.Builder().setSampleRate(RATE)
                    .setChannelMask(AudioFormat.CHANNEL_IN_MONO)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                .setBufferSizeInBytes(Math.max(min, MIC_BYTES * 4)).build();
            if (record.getState() != AudioRecord.STATE_INITIALIZED) {
                record.release();
                throw new IllegalStateException("microphone not initialized");
            }
            return record;
        }

        private static AudioTrack createTrack() {
            int min = AudioTrack.getMinBufferSize(RATE, AudioFormat.CHANNEL_OUT_STEREO,
                AudioFormat.ENCODING_PCM_16BIT);
            if (min <= 0) throw new IllegalStateException("unsupported playback format");
            AudioTrack track = new AudioTrack.Builder()
                .setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                .setAudioFormat(new AudioFormat.Builder().setSampleRate(RATE)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                .setTransferMode(AudioTrack.MODE_STREAM)
                .setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY)
                .setBufferSizeInBytes(Math.max(min, SPEAKER_BYTES * 4)).build();
            if (track.getState() != AudioTrack.STATE_INITIALIZED) {
                track.release();
                throw new IllegalStateException("playback not initialized");
            }
            return track;
        }
    }
}
