package dev.kuest;

public final class AvcQueueTest {
    private static final byte[] IDR = {0, 0, 0, 1, 0x67, 0, 0, 1, 0x65, 4};
    private static final byte[] DELTA = {0, 0, 1, 0x41, 3};
    private static void check(boolean b) {
        if (!b) throw new AssertionError("AVC queue contract");
    }
    private static AvcQueue.Frame frame(long stamp, byte[] data, long now) {
        return new AvcQueue.Frame(stamp, data, null, now);
    }
    public static void main(String[] args) {
        AvcQueue q = new AvcQueue();
        check(q.offer(frame(1, DELTA, 0)) == AvcQueue.Offer.WAIT_FOR_IDR);
        check(q.offer(frame(2, IDR, 1)) == AvcQueue.Offer.ACCEPTED);
        check(q.offer(frame(3, DELTA, 2)) == AvcQueue.Offer.ACCEPTED);
        check(q.peek().ptsUs == 2);
        q.remove();
        check(q.peek().ptsUs == 3);
        check(!q.expired(121) && q.expired(122));
        // The pump evaluates age after a nonblocking drain/submit attempt:
        // initial codec configuration can itself take >120ms.
        check(q.offer(frame(4, DELTA, 123)) == AvcQueue.Offer.ACCEPTED);
        check(q.expired(123));
        q.reset();
        check(q.peek() == null);
        check(q.offer(frame(5, DELTA, 123)) == AvcQueue.Offer.WAIT_FOR_IDR);
        check(q.offer(frame(6, IDR, 125)) == AvcQueue.Offer.ACCEPTED);
        for (int i = 1; i < AvcQueue.MAX_FRAMES; i++)
            check(q.offer(frame(6+i, DELTA, 125)) == AvcQueue.Offer.ACCEPTED);
        check(q.offer(frame(100, DELTA, 125)) == AvcQueue.Offer.RESYNC);
        q.reset();
        byte[] large = new byte[AvcQueue.MAX_BYTES];
        System.arraycopy(IDR, 0, large, 0, IDR.length);
        check(q.offer(frame(101, large, 126)) == AvcQueue.Offer.ACCEPTED);
        check(q.offer(frame(102, DELTA, 126)) == AvcQueue.Offer.RESYNC);
        System.out.println("AVC ordered queue, sync and bounds passed");
    }
}
