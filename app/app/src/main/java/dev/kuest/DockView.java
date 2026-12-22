package dev.kuest;

import android.annotation.SuppressLint;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Path;
import android.graphics.SurfaceTexture;
import android.view.Surface;
import android.view.TextureView;
import android.widget.FrameLayout;
import java.util.Arrays;
import org.json.JSONArray;
import org.json.JSONException;

/** One texture for the isolated Plasma output. Draw only the panel and its open popups. */
@SuppressLint("ViewConstructor") // Created with the decoder listener, never inflated from XML.
final class DockView extends FrameLayout implements TextureView.SurfaceTextureListener {
    interface Listener {
        void dockSurface(Surface surface);
    }

    private final Listener listener;
    private final Path mask = new Path();
    private final TextureView texture;
    private int videoWidth = 1920, videoHeight = 800;
    private float[] regions = new float[0];
    private Surface surface;

    DockView(Context context, Listener listener) {
        super(context);
        this.listener = listener;
        texture = new TextureView(context);
        texture.setOpaque(false);
        texture.setSurfaceTextureListener(this);
        addView(texture, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
    }

    static float[] parseRegions(JSONArray data) throws JSONException {
        // A legacy host sends a panel-only stream with no region metadata.
        if (data == null)
            return new float[] {0, 0, 1, 1};
        if (data.length() > 64)
            throw new JSONException("Too many dock regions");
        float[] values = new float[data.length() * 4];
        for (int i = 0; i < data.length(); i++) {
            JSONArray rect = data.getJSONArray(i);
            if (rect.length() != 4)
                throw new JSONException("Invalid dock rectangle");
            for (int j = 0; j < 4; j++) {
                double v = rect.getDouble(j);
                if (!(v >= 0 && v <= 1))
                    throw new JSONException("Invalid dock coordinate");
                values[i * 4 + j] = (float) v;
            }
        }
        return values;
    }

    void setVideoSize(int w, int h) {
        videoWidth = w;
        videoHeight = h;
        requestLayout();
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        int w = MeasureSpec.getSize(widthSpec), h = MeasureSpec.getSize(heightSpec);
        float scale = Math.min((float) w / videoWidth, (float) h / videoHeight);
        super.onMeasure(
            MeasureSpec.makeMeasureSpec(Math.round(videoWidth * scale), MeasureSpec.EXACTLY),
            MeasureSpec.makeMeasureSpec(Math.round(videoHeight * scale), MeasureSpec.EXACTLY));
    }

    void setRegions(float[] next) {
        if (Arrays.equals(regions, next))
            return;
        regions = next == null ? new float[0] : next;
        rebuild();
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        super.onSizeChanged(w, h, oldW, oldH);
        rebuild();
    }

    private void rebuild() {
        mask.rewind();
        // Move the texture and its touch target together. A floating panel's
        // bottom inset belongs to the wallpaper, not the visible dock.
        float bottom = regions.length >= 4 ? regions[3] : 1f;
        setTranslationY(bottom > .5f ? Math.round((1f - bottom) * getHeight()) : 0);
        for (int i = 0; i < regions.length; i += 4) {
            mask.addRect(regions[i] * getWidth(), regions[i + 1] * getHeight(),
                regions[i + 2] * getWidth(), regions[i + 3] * getHeight(), Path.Direction.CW);
        }
        invalidate();
    }

    @Override
    protected void dispatchDraw(Canvas canvas) {
        // The first draw creates the TextureView's SurfaceTexture. No decoder exists yet.
        int saved = canvas.save();
        if (texture.isAvailable())
            canvas.clipPath(mask);
        super.dispatchDraw(canvas);
        canvas.restoreToCount(saved);
    }

    @Override
    public void onSurfaceTextureAvailable(SurfaceTexture t, int w, int h) {
        surface = new Surface(t);
        listener.dockSurface(surface);
    }

    @Override
    public boolean onSurfaceTextureDestroyed(SurfaceTexture t) {
        listener.dockSurface(null);
        if (surface != null)
            surface.release();
        surface = null;
        return true;
    }

    @Override
    public void onSurfaceTextureSizeChanged(SurfaceTexture t, int w, int h) {}
    @Override
    public void onSurfaceTextureUpdated(SurfaceTexture t) {}
}
