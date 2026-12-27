package dev.kuest;

import java.util.ArrayDeque;

/** Small, ordered queue of complete Annex-B access units for one decoder. */
final class AvcQueue {
    static final int MAX_FRAMES = 8;
    static final int MAX_BYTES = 4 * 1024 * 1024;
    static final long MAX_AGE_MS = 120;

    enum Offer { ACCEPTED, WAIT_FOR_IDR, RESYNC }

    static final class Frame {
        final long ptsUs, queuedAt;
        final byte[] data;
        final float[] regions;
        Frame(long ptsUs, byte[] data, float[] regions, long queuedAt) {
            this.ptsUs = ptsUs;
            this.data = data;
            this.regions = regions;
            this.queuedAt = queuedAt;
        }
    }

    private final ArrayDeque<Frame> frames = new ArrayDeque<>();
    private int bytes;
    private boolean needsIdr = true;

    Offer offer(Frame frame, long now) {
        if (needsIdr && !containsIdr(frame.data))
            return Offer.WAIT_FOR_IDR;
        if (frames.size() >= MAX_FRAMES || frame.data.length > MAX_BYTES - bytes
                || expired(now))
            return Offer.RESYNC;
        needsIdr = false;
        frames.addLast(frame);
        bytes += frame.data.length;
        return Offer.ACCEPTED;
    }

    Frame peek() { return frames.peekFirst(); }
    void remove() { bytes -= frames.removeFirst().data.length; }
    boolean expired(long now) {
        Frame head = peek();
        return head != null && now - head.queuedAt >= MAX_AGE_MS;
    }

    void reset() {
        frames.clear();
        bytes = 0;
        needsIdr = true;
    }

    // Only inspect NAL types, never interpret picture data. h264parse emits
    // Annex B AUs and SPS/PPS on every IDR in the host pipeline.
    static boolean containsIdr(byte[] data) {
        for (int i = 0; i + 3 < data.length; i++) {
            if (data[i] == 0 && data[i+1] == 0 && data[i+2] == 1
                    && (data[i+3] & 31) == 5)
                return true;
        }
        return false;
    }
}
