package dev.kuest;

import android.content.Context;
import android.view.SurfaceView;

/** Keeps the decoder surface at the stream aspect ratio and letterboxes in its parent. */
public final class AspectSurfaceView extends SurfaceView {
    private int videoWidth = 16;
    private int videoHeight = 10;

    public AspectSurfaceView(Context context) {
        super(context);
        setZOrderOnTop(false);
    }

    public void setVideoSize(int width, int height) {
        if (width > 0 && height > 0 && (width != videoWidth || height != videoHeight)) {
            videoWidth = width;
            videoHeight = height;
            requestLayout();
        }
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        int width = MeasureSpec.getSize(widthSpec), height = MeasureSpec.getSize(heightSpec);
        if (width == 0 || height == 0) {
            super.onMeasure(widthSpec, heightSpec);
            return;
        }
        long byWidth = (long) width * videoHeight / videoWidth;
        long byHeight = (long) height * videoWidth / videoHeight;
        if (byWidth <= height)
            setMeasuredDimension(width, (int) byWidth);
        else
            setMeasuredDimension((int) byHeight, height);
    }
}
