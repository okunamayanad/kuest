package dev.kuest;

/** Wire constants for the line-oriented control and KST1 video protocol. */
public final class HostProtocol {
    private HostProtocol() {}
    public static final int MAX_STREAM_ID = 11;
    public static final int MAX_PAYLOAD = 16 * 1024 * 1024;
    public static final int DOCK_STREAM_ID = 0;
    public static final int DEFAULT_PORT = 19001;
}
