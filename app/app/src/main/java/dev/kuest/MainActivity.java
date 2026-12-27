package dev.kuest;

import android.os.Bundle;

/** The permanent dock window, always slot 0. */
public final class MainActivity extends StreamActivity {
    @Override
    protected int requestedSlot() {
        return HostProtocol.DOCK_STREAM_ID;
    }
    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        String host = getIntent().getStringExtra("host");
        int port = getIntent().getIntExtra("port", HostProtocol.DEFAULT_PORT);
        HostConnection.get().configure(this, host, port,
            getIntent().getBooleanExtra("test_launch_bounds", false));
    }
}
