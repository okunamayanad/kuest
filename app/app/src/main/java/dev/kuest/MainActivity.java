package dev.kuest;

import android.Manifest;
import android.content.pm.PackageManager;
import android.os.Bundle;

/** The permanent dock window, always slot 0. */
public final class MainActivity extends StreamActivity {
    private static final int MIC_PERMISSION = 73;
    @Override
    protected int requestedSlot() {
        return HostProtocol.DOCK_STREAM_ID;
    }
    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        String host = getIntent().getStringExtra("host");
        int port = getIntent().getIntExtra("port", HostProtocol.DEFAULT_PORT);
        boolean skipMic = getIntent().getBooleanExtra("kuest_skip_mic_permission", false);
        HostConnection.get().setMicrophoneAllowed(!skipMic);
        HostConnection.get().configure(this, host, port,
            getIntent().getBooleanExtra("test_launch_bounds", false));
        if (!skipMic
                && checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                    != PackageManager.PERMISSION_GRANTED
                && (state == null))
            requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, MIC_PERMISSION);
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions,
        int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == MIC_PERMISSION)
            HostConnection.get().microphonePermissionChanged();
    }
}
