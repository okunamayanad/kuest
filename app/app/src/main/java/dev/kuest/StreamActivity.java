package dev.kuest;

import android.app.Activity;
import android.app.ActivityManager;
import android.graphics.Color;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Point;
import android.content.ClipData;
import android.view.DragEvent;
import android.view.PointerIcon;
import android.graphics.PixelFormat;
import android.graphics.drawable.ColorDrawable;
import android.media.MediaCodec;
import android.media.MediaFormat;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.util.LongSparseArray;
import android.view.Gravity;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.View;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.graphics.drawable.GradientDrawable;
import java.nio.ByteBuffer;

/** A native Quest window that renders one host slot. MainActivity uses the same view for slot 0. */
public class StreamActivity
    extends Activity implements SurfaceHolder.Callback, HostConnection.Listener {
    public static final String EXTRA_STREAM_ID = "stream_id";
    public static final String EXTRA_GENERATION = "generation";
    public static final String EXTRA_TITLE = "stream_title";
    private static final String TAG = "KUEST";
    protected int streamId;
    private int generation;
    private boolean dock, active, hostClosed, sentReady, firstFrame;
    private int pressedButton;
    private int fingerCount;
    private static NativeDrag nativeDrag;
    private long acceptedDrag;
    private CursorUpdates<PointerIcon> cursorUpdates;
    private Bitmap lastCursorBitmap;
    private static final class NativeDrag {
        final long id;
        final StreamActivity source;
        boolean dropped;
        NativeDrag(long id, StreamActivity source) { this.id=id; this.source=source; }
    }
    private long pendingFocusSequence, pendingFocusUntil;
    private AspectSurfaceView surfaceView;
    private View video;
    private DockView dockView;
    private final LongSparseArray<float[]> pendingMasks = new LongSparseArray<>();
    private FrameLayout root;
    private TextView transportBadge;
    private MediaCodec decoder;
    private Surface surface;
    private int decoderWidth, decoderHeight;
    private final AvcQueue avc = new AvcQueue();
    private long decoderStartedAt;
    private long statsStart, statsMaxProcess;
    private int statsInput, statsOutput, statsResets, statsRetries;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable drain = new Runnable() {
        @Override
        public void run() {
            if (decoder != null) {
                pumpDecoder();
                if (decoder != null)
                    main.postDelayed(this, 8);
            }
        }
    };
    private final Runnable sendResize = () -> {
        if (!dock && active && generation != 0 && root != null)
            HostConnection.get().resize(streamId, generation, root.getWidth(), root.getHeight());
    };

    protected int requestedSlot() {
        return getIntent().getIntExtra(EXTRA_STREAM_ID, 1);
    }
    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        streamId = requestedSlot();
        generation = getIntent().getIntExtra(EXTRA_GENERATION, 0);
        dock = streamId == HostProtocol.DOCK_STREAM_ID;
        if (streamId < 0 || streamId > HostProtocol.MAX_STREAM_ID) {
            finish();
            return;
        }
        root = new FrameLayout(this);
        if (dock) {
            getWindow().setFormat(PixelFormat.TRANSLUCENT);
            getWindow().setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL);
            dockView = new DockView(this, next -> {
                surface = next;
                if (next == null) {
                    sentReady = false;
                    releaseDecoder();
                } else {
                    maybeReady();
                }
            });
            video = dockView;
        } else {
            root.setBackgroundColor(Color.BLACK);
            surfaceView = new AspectSurfaceView(this);
            surfaceView.getHolder().addCallback(this);
            video = surfaceView;
            root.setOnGenericMotionListener((v, e) -> handleGenericMotion(e));
        }
        int gravity = dock ? Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL : Gravity.CENTER;
        root.addView(video, new FrameLayout.LayoutParams(-1, -1, gravity));
        if (dock) {
            // Connection badge stays at the upper-right of the dock canvas.
            transportBadge = new TextView(this);
            transportBadge.setTextSize(12);
            transportBadge.setTextColor(Color.WHITE);
            transportBadge.setPadding(dp(8), dp(4), dp(8), dp(4));
            GradientDrawable bg = new GradientDrawable();
            bg.setColor(0xcc202020);
            bg.setCornerRadius(dp(6));
            transportBadge.setBackground(bg);
            transportBadge.setText("...");
            transportBadge.setContentDescription("Kuest reconnecting");
            transportBadge.setClickable(false);
            transportBadge.setFocusable(false);
            FrameLayout.LayoutParams badge = new FrameLayout.LayoutParams(-2, -2,
                Gravity.TOP | Gravity.RIGHT);
            badge.rightMargin = dp(10);
            badge.topMargin = dp(10);
            root.addView(transportBadge, badge);
        }
        video.setOnTouchListener((v, e) -> handleTouch(e));
        root.setOnDragListener((v,e)->handleNativeDrag(e));
        video.setOnGenericMotionListener((v, e) -> handleGenericMotion(e));
        root.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
            if (!dock) {
                main.removeCallbacks(sendResize);
                main.postDelayed(sendResize, 150);
            }
        });
        setContentView(root);
        cursorUpdates = new CursorUpdates<>(new CursorUpdates.Scheduler() {
            public void post(Runnable task, long delayMs) { main.postDelayed(task, delayMs); }
            public void cancel(Runnable task) { main.removeCallbacks(task); }
        }, icon -> {
            try { setNativePointer(icon); }
            catch (RuntimeException ex) { Log.w(TAG, "native cursor rejected", ex); }
        }, PointerIcon.getSystemIcon(this, PointerIcon.TYPE_DEFAULT));
    }
    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
    @Override
    protected void onStart() {
        super.onStart();
        active = true;
        HostConnection.get().register(streamId, generation, this);
        maybeReady();
    }
    @Override
    protected void onResume() {
        super.onResume();
        active = true;
        maybeReady();
    }
    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        int action = event.getAction();
        // Only physical keyboard events delivered by Horizon. Never intercept
        // system Back, volume or power keys, nor controller/gamepad buttons.
        InputDevice device = event.getDevice();
        int code = event.getScanCode();
        int key = event.getKeyCode();
        if (active && !hostClosed && generation != 0 && device != null && !device.isVirtual()
                && event.isFromSource(InputDevice.SOURCE_MOUSE)
                && (key == KeyEvent.KEYCODE_BACK || key == KeyEvent.KEYCODE_FORWARD)
                && (action == KeyEvent.ACTION_DOWN || action == KeyEvent.ACTION_UP)) {
            if (event.getRepeatCount() == 0 || action == KeyEvent.ACTION_UP)
                HostConnection.get().mouseSide(streamId, generation,
                    key == KeyEvent.KEYCODE_BACK ? 275 : 276, action == KeyEvent.ACTION_DOWN);
            return true;
        }
        if (active && !hostClosed && generation != 0 && device != null && !device.isVirtual()
                && (event.getSource() & InputDevice.SOURCE_KEYBOARD) == InputDevice.SOURCE_KEYBOARD
                && key != KeyEvent.KEYCODE_BACK && key != KeyEvent.KEYCODE_HOME
                && (action == KeyEvent.ACTION_DOWN || action == KeyEvent.ACTION_UP)
                && ((code >= 1 && code <= 83) || (code >= 86 && code <= 88)
                    || (code >= 96 && code <= 111) || code == 119 || code == 125
                    || code == 126 || code == 127)) {
            if (event.getRepeatCount() == 0 || action == KeyEvent.ACTION_UP)
                HostConnection.get().key(streamId, generation, code,
                    action == KeyEvent.ACTION_DOWN);
            return true;
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    protected void onStop() {
        if (nativeDrag != null && nativeDrag.source == this) finishDragLocally(true);
        HostConnection.get().releaseKeys(streamId, generation);
        HostConnection.get().releaseSideButtons(streamId, generation);
        HostConnection.get().touch(streamId, generation, "cancel", 0, 0, 0);
        active = false;
        sentReady = false;
        releaseDecoder();
        super.onStop();
    }
    @Override
    protected void onDestroy() {
        if (cursorUpdates != null) cursorUpdates.clear();
        main.removeCallbacksAndMessages(null);
        releaseDecoder();
        HostConnection.get().unregister(streamId, this);
        if (!hostClosed && !dock && isFinishing() && generation != 0)
            HostConnection.get().minimize(streamId, generation);
        if (dock && !hostClosed && isFinishing())
            HostConnection.get().dockClosed(generation);
        super.onDestroy();
    }
    private void maybeReady() {
        if (active && !hostClosed && surface != null && generation != 0 && !sentReady) {
            sentReady = true;
            Log.i(TAG,
                "ready slot=" + streamId + " dimensions=" + root.getWidth() + "x"
                    + root.getHeight());
            HostConnection.get().ready(streamId, generation);
            if (!dock)
                HostConnection.get().resize(
                    streamId, generation, root.getWidth(), root.getHeight());
        }
    }

    @Override
    public void surfaceCreated(SurfaceHolder holder) {
        surface = holder.getSurface();
        maybeReady();
    }
    @Override
    public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
        if (!dock && generation != 0) {
            main.removeCallbacks(sendResize);
            main.postDelayed(sendResize, 150);
        }
    }
    @Override
    public void surfaceDestroyed(SurfaceHolder holder) {
        surface = null;
        sentReady = false;
        releaseDecoder();
    }

    @Override
    public void onFrame(int slot, int frameGeneration, int width, int height, long ptsUs,
        byte[] data, float[] regions) {
        if (slot != streamId || frameGeneration != generation || surface == null || !active
            || hostClosed)
            return;
        if (width <= 0 || height <= 0 || width > 4096 || height > 4096)
            return;
        if (width != decoderWidth || height != decoderHeight) {
            decoderWidth = width;
            decoderHeight = height;
            if (dock)
                dockView.setVideoSize(width, height);
            else
                surfaceView.setVideoSize(width, height);
            releaseDecoder();
        }
        long nowMs = android.os.SystemClock.elapsedRealtime();
        AvcQueue.Offer offer = avc.offer(new AvcQueue.Frame(ptsUs, data, regions, nowMs));
        if (offer == AvcQueue.Offer.WAIT_FOR_IDR)
            return;
        if (offer == AvcQueue.Offer.RESYNC) {
            Log.w(TAG, "AVC backlog exceeded slot=" + streamId + "; requesting fresh IDR");
            resetStream();
            return;
        }
        if (decoder == null)
            configureDecoderIfPossible();
        if (decoder != null)
            pumpDecoder();
    }

    private void pumpDecoder() {
        boolean stats = Log.isLoggable(TAG, Log.DEBUG);
        long started = stats ? android.os.SystemClock.elapsedRealtimeNanos() : 0;
        try {
            // Releasing queued outputs first can immediately make a decoder
            // input buffer available. Do not block the shared UI thread or
            // throw away the reference chain just because one poll is busy.
            drainDecoder();
            for (int n = 0; n < 4 && decoder != null && avc.peek() != null; n++) {
                AvcQueue.Frame frame = avc.peek();
                int input = decoder.dequeueInputBuffer(0);
                if (input < 0) {
                    if (stats)
                        statsRetries++;
                    break;
                }
                ByteBuffer b = decoder.getInputBuffer(input);
                if (b == null || frame.data.length > b.capacity())
                    throw new IllegalStateException("AVC access unit too large");
                b.clear();
                b.put(frame.data);
                decoder.queueInputBuffer(input, 0, frame.data.length, frame.ptsUs, 0);
                avc.remove();
                if (stats)
                    statsInput++;
                if (dock) {
                    if (pendingMasks.size() >= 64)
                        pendingMasks.removeAt(0);
                    pendingMasks.put(frame.ptsUs, frame.regions);
                }
            }
            drainDecoder();
            long nowMs = android.os.SystemClock.elapsedRealtime();
            // Codec creation may block the Activity thread for longer than
            // the steady-state frame budget. Never discard the first IDR
            // merely because configuration was slow; submit when possible.
            if (decoder != null && avc.expired(nowMs)
                    && (firstFrame || nowMs - decoderStartedAt >= 500)) {
                Log.w(TAG, "AVC backlog expired slot=" + streamId + "; requesting fresh IDR");
                resetStream();
            }
        } catch (IllegalStateException e) {
            Log.w(TAG, "decoder slot=" + streamId, e);
            resetStream();
        } finally {
            if (stats) {
                long now = android.os.SystemClock.elapsedRealtimeNanos();
                if (statsStart == 0)
                    statsStart = started;
                statsMaxProcess = Math.max(statsMaxProcess, now - started);
                long elapsed = now - statsStart;
                if (elapsed >= 5_000_000_000L) {
                    double seconds = elapsed / 1_000_000_000.0;
                    Log.d(TAG, "video stats slot=" + streamId + " gen=" + generation
                        + " input_fps=" + (statsInput / seconds) + " output_fps="
                        + (statsOutput / seconds) + " max_process_ms=" + statsMaxProcess/1_000_000.0
                        + " retries=" + statsRetries + " resets=" + statsResets);
                    statsStart = now;
                    statsInput = statsOutput = statsResets = statsRetries = 0;
                    statsMaxProcess = 0;
                }
            }
        }
    }
    private void configureDecoderIfPossible() {
        if (surface == null || decoder != null)
            return;
        try {
            decoder = MediaCodec.createDecoderByType("video/avc");
            MediaFormat f = MediaFormat.createVideoFormat("video/avc", decoderWidth, decoderHeight);
            f.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 2 * 1024 * 1024);
            decoder.configure(f, surface, null, 0);
            decoder.start();
            decoderStartedAt = android.os.SystemClock.elapsedRealtime();
            main.removeCallbacks(drain);
            main.post(drain);
        } catch (Exception e) {
            Log.e(TAG, "decoder configure slot=" + streamId, e);
            resetStream();
        }
    }
    private void drainDecoder() {
        if (decoder == null)
            return;
        try {
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            while (true) {
                int out = decoder.dequeueOutputBuffer(info, 0);
                if (out < 0)
                    break;
                if (dock) {
                    dockView.setRegions(pendingMasks.get(info.presentationTimeUs));
                    pendingMasks.remove(info.presentationTimeUs);
                }
                decoder.releaseOutputBuffer(out, true);
                if (Log.isLoggable(TAG, Log.DEBUG))
                    statsOutput++;
                if (!firstFrame) {
                    firstFrame = true;
                    Log.i(TAG,
                        "first decoded frame slot=" + streamId + " dimensions=" + decoderWidth + "x"
                            + decoderHeight);
                }
            }
        } catch (IllegalStateException e) {
            resetStream();
        }
    }
    private void resetStream() {
        if (Log.isLoggable(TAG, Log.DEBUG))
            statsResets++;
        releaseDecoder();
        sentReady = false;
        main.postDelayed(this::maybeReady, 250);
    }
    private void releaseDecoder() {
        avc.reset();
        pendingMasks.clear();
        if (dockView != null)
            dockView.setRegions(null);
        main.removeCallbacks(drain);
        if (decoder != null) {
            try {
                decoder.stop();
            } catch (Exception ignored) {
            }
            try {
                decoder.release();
            } catch (Exception ignored) {
            }
            decoder = null;
        }
        firstFrame = false;
    }

    private boolean handleTouch(MotionEvent e) {
        // Android cancels its implicit pointer grab when starting a native
        // drag; KWin's original contact remains down until the actual drop.
        if (nativeDrag != null && nativeDrag.source == this) return true;
        if (e.isFromSource(InputDevice.SOURCE_TOUCHSCREEN)
                && e.getToolType(0) == MotionEvent.TOOL_TYPE_FINGER)
            return handleFinger(e);
        String kind;
        int action = e.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN)
            kind = "down";
        else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL)
            kind = "up";
        else if (action == MotionEvent.ACTION_MOVE)
            kind = "move";
        else
            return true;
        float[] p = normalized(e.getX(), e.getY());
        int button = 0;
        if (action == MotionEvent.ACTION_DOWN) {
            pressedButton = linuxButton(e.getButtonState(), e.getActionButton());
            button = pressedButton;
        } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
            button = pressedButton;
            pressedButton = 0;
        }
        HostConnection.get().input(streamId, generation, kind, p[0], p[1], button, 0, 0);
        return true;
    }
    private boolean handleFinger(MotionEvent e) {
        int action = e.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN)
            fingerCount=e.getPointerCount();
        else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_POINTER_UP)
            fingerCount=Math.max(0,e.getPointerCount()-1);
        else if (action == MotionEvent.ACTION_CANCEL) fingerCount=0;
        if (action == MotionEvent.ACTION_CANCEL) {
            HostConnection.get().touch(streamId, generation, "cancel", 0, 0, 0);
            return true;
        }
        if (action == MotionEvent.ACTION_MOVE) {
            for (int i = 0; i < e.getPointerCount(); ++i)
                sendFinger(e, i, "move");
        } else if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
            sendFinger(e, e.getActionIndex(), "down");
        } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_POINTER_UP) {
            sendFinger(e, e.getActionIndex(), "up");
        }
        return true;
    }
    private void sendFinger(MotionEvent e, int index, String kind) {
        if (e.getToolType(index) != MotionEvent.TOOL_TYPE_FINGER) return;
        float[] p = normalized(e.getX(index), e.getY(index));
        HostConnection.get().touch(streamId, generation, kind, e.getPointerId(index),p[0],p[1]);
    }
    private boolean handleGenericMotion(MotionEvent e) {
        if (nativeDrag != null) return true;
        if (e.isFromSource(InputDevice.SOURCE_TOUCHSCREEN)
                && e.getToolType(0) == MotionEvent.TOOL_TYPE_FINGER)
            return true;
        if ((e.getSource() & InputDevice.SOURCE_CLASS_POINTER) == 0)
            return false;
        float[] p = normalized(e.getX(), e.getY());
        if (dock && e.getActionMasked() == MotionEvent.ACTION_HOVER_EXIT) {
            HostConnection.get().input(streamId, generation, "move", 0.5f, 0, 0, 0, 0);
            return true;
        }
        if (e.getActionMasked() == MotionEvent.ACTION_HOVER_MOVE
            || (dock && e.getActionMasked() == MotionEvent.ACTION_HOVER_ENTER)) {
            HostConnection.get().input(streamId, generation, "move", p[0], p[1], 0, 0, 0);
            return true;
        }
        float dx = e.getAxisValue(MotionEvent.AXIS_HSCROLL),
              dy = e.getAxisValue(MotionEvent.AXIS_VSCROLL);
        if (dx != 0 || dy != 0) {
            HostConnection.get().input(streamId, generation, "scroll", p[0], p[1], 0, dx, dy);
            return true;
        }
        return false;
    }
    @Override public void onHostCursor(int slot,int gen,byte[] png,float hx,float hy) {
        if (slot!=streamId || gen!=generation || video==null) return;
        try {
            Bitmap image=png.length==0?null:BitmapFactory.decodeByteArray(png,0,png.length);
            PointerIcon icon;
            if(image==null) icon=PointerIcon.getSystemIcon(this,PointerIcon.TYPE_DEFAULT);
            else icon=PointerIcon.create(image,
                Math.max(0,Math.min(image.getWidth()-1,hx)),Math.max(0,Math.min(image.getHeight()-1,hy)));
            if (cursorUpdates != null) cursorUpdates.update(icon, image != null,
                image != null && lastCursorBitmap != null && !image.sameAs(lastCursorBitmap));
            lastCursorBitmap=image;
        } catch (RuntimeException ex) { Log.w(TAG,"native cursor rejected",ex); }
    }

    private void setNativePointer(PointerIcon icon) {
        if(video==null)return;
        video.setPointerIcon(icon); root.setPointerIcon(icon);
        getWindow().getDecorView().setPointerIcon(icon);
    }

    @Override public void onHostDragStart(int slot,int gen,long drag,byte[] png,float ox,float oy) {
        if(slot!=streamId || gen!=generation || drag<=0 || video==null || nativeDrag!=null
                || (pressedButton==0 && fingerCount==0)) {
            HostConnection.get().dragEvent(streamId,generation,drag,"start_failed",0,0);
            return;
        }
        NativeDrag token=new NativeDrag(drag,this);
        nativeDrag=token;
        boolean ok=false;
        try {
            Bitmap image=png.length==0?null:BitmapFactory.decodeByteArray(png,0,png.length);
            View.DragShadowBuilder shadow=new NativeShadow(video,image,ox,oy);
            // Dummy local payload is only for Horizon hit testing. The
            // actual application data never leaves the PC's KWin drag.
            ok=video.startDragAndDrop(ClipData.newPlainText("kuest-native-drag",Long.toString(drag)),
                shadow,token,View.DRAG_FLAG_GLOBAL);
        } catch (RuntimeException ex) { Log.w(TAG,"native drag unavailable",ex); }
        Log.i(TAG,"native drag start id="+drag+" result="+ok);
        if(!ok) finishDragLocally(true);
    }

    private static final class NativeShadow extends View.DragShadowBuilder {
        final Bitmap image;
        final int x,y,w,h,hx,hy;
        final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG|Paint.FILTER_BITMAP_FLAG);
        NativeShadow(View v,Bitmap image,float ox,float oy) {
            super(v);
            this.image=image;
            int iw=image==null?36:image.getWidth(), ih=image==null?36:image.getHeight();
            int dx=Math.max(-1024,Math.min(1024,Math.round(ox)));
            int dy=Math.max(-1024,Math.min(1024,Math.round(oy)));
            hx=Math.max(0,-dx);hy=Math.max(0,-dy);
            x=hx+dx;y=hy+dy;w=Math.max(hx+1,x+iw);h=Math.max(hy+1,y+ih);
        }
        @Override public void onProvideShadowMetrics(Point size,Point touch) {
            size.set(w,h);touch.set(hx,hy);
        }
        @Override public void onDrawShadow(Canvas canvas) {
            if(image!=null)canvas.drawBitmap(image,x,y,paint);
            else {paint.setColor(0xdddddddd); canvas.drawRoundRect(x,y,x+36,y+36,6,6,paint);}
        }
    }
    private boolean handleNativeDrag(DragEvent event) {
        NativeDrag token=nativeDrag;
        if(token==null) return false;
        int action=event.getAction();
        if(action==DragEvent.ACTION_DRAG_STARTED) {
            if(event.getLocalState()!=token && (event.getClipDescription()==null ||
                    !"kuest-native-drag".contentEquals(event.getClipDescription().getLabel())))return false;
            acceptedDrag=token.id;return true;
        }
        if(acceptedDrag!=token.id) return false;
        if(action==DragEvent.ACTION_DRAG_LOCATION
                || action==DragEvent.ACTION_DROP) {
            float[] p=normalized(event.getX()-video.getLeft(),event.getY()-video.getTop());
            boolean drop=action==DragEvent.ACTION_DROP;
            if(drop)token.dropped=true;
            HostConnection.get().dragEvent(streamId,generation,token.id,drop?"drop":"move",p[0],p[1]);
            return true;
        }
        if(action==DragEvent.ACTION_DRAG_ENDED) {
            acceptedDrag=0;
            if(token.source==this)finishDragLocally(!token.dropped);
        }
        return true;
    }
    private void finishDragLocally(boolean cancelHost) {
        NativeDrag token=nativeDrag;
        if(token==null || token.source!=this) return;
        nativeDrag=null;
        pressedButton=0;fingerCount=0;
        if(cancelHost)HostConnection.get().dragEvent(streamId,generation,token.id,"cancel",0,0);
    }
    @Override public void onHostDragIcon(int slot,int gen,long drag,byte[] png,float ox,float oy) {
        if(slot!=streamId || gen!=generation || nativeDrag==null || nativeDrag.source!=this
                || nativeDrag.id!=drag || png.length==0)return;
        try {
            Bitmap image=BitmapFactory.decodeByteArray(png,0,png.length);
            if(image!=null)video.updateDragShadow(new NativeShadow(video,image,ox,oy));
        } catch(RuntimeException ex){Log.w(TAG,"drag icon update rejected",ex);}
    }
    @Override public void onHostDragEnd(int slot,int gen,long drag) {
        if(slot==streamId && gen==generation && nativeDrag!=null && nativeDrag.source==this
                && nativeDrag.id==drag){
            finishDragLocally(false);
            try { video.cancelDragAndDrop(); } catch(RuntimeException ignored){}
        }
    }
    private int linuxButton(int state, int action) {
        if ((state & MotionEvent.BUTTON_PRIMARY) != 0 || action == MotionEvent.BUTTON_PRIMARY)
            return 272;
        if ((state & MotionEvent.BUTTON_SECONDARY) != 0 || action == MotionEvent.BUTTON_SECONDARY)
            return 273;
        if ((state & MotionEvent.BUTTON_TERTIARY) != 0 || action == MotionEvent.BUTTON_TERTIARY)
            return 274;
        return 272;
    }
    private float[] normalized(float x, float y) {
        return new float[] {Math.max(0, Math.min(1, x / Math.max(1, video.getWidth()))),
            Math.max(0, Math.min(1, y / Math.max(1, video.getHeight())))};
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus && generation != 0) {
            HostConnection.get().releaseKeys(streamId, generation);
            HostConnection.get().releaseSideButtons(streamId, generation);
        }
        if (!hasFocus || dock || generation == 0 || !active || hostClosed)
            return;
        long ack = android.os.SystemClock.uptimeMillis() <= pendingFocusUntil
            ? pendingFocusSequence : 0;
        pendingFocusSequence = 0;
        HostConnection.get().focus(streamId, generation, ack);
        Log.i(TAG, "window focus slot=" + streamId + " generation=" + generation + " ack=" + ack);
    }

    @Override
    public void onHostFocus(int slot, int gen, long sequence) {
        if (dock || slot != streamId || gen != generation || hostClosed)
            return;
        if (hasWindowFocus()) {
            HostConnection.get().focus(streamId, generation, sequence);
            return;
        }
        // The window manager owns spatial focus and stacking; this is a
        // public request to foreground our existing task, not launch another.
        pendingFocusSequence = sequence;
        pendingFocusUntil = android.os.SystemClock.uptimeMillis() + 700;
        try {
            ActivityManager manager = getSystemService(ActivityManager.class);
            for (ActivityManager.AppTask task : manager.getAppTasks()) {
                if (task.getTaskInfo().taskId == getTaskId()) {
                    task.moveToFront();
                    Log.i(TAG, "foreground requested slot=" + streamId + " seq=" + sequence);
                    return;
                }
            }
        } catch (RuntimeException e) {
            Log.w(TAG, "foreground unavailable slot=" + streamId, e);
        }
        pendingFocusSequence = 0;
    }

    @Override
    public void onSlotOpen(int slot, int gen, String title) {
        if (slot == streamId && gen != 0) {
            if (generation != gen) {
                if (cursorUpdates != null) cursorUpdates.clear();
                lastCursorBitmap = null;
            }
            generation = gen;
            pendingFocusSequence = 0;
            sentReady = false;
            releaseDecoder();
            maybeReady();
        }
    }
    @Override
    public void onSlotClose(int slot, int gen) {
        if (slot == streamId && (gen == 0 || gen == generation)) {
            if (dock)
                HostConnection.get().dockClosed(generation);
            hostClosed = true;
            HostConnection.get().unregister(streamId, this);
            Log.i(TAG, "host released slot=" + slot);
            finishAndRemoveTask();
        }
    }
    @Override
    public void onHostOff() {
        hostClosed = true;
        finishAndRemoveTask();
    }
    @Override
    public void onConnectionState(boolean connected, String message) {
        Log.i(TAG, message + " slot=" + streamId);
        // Keep native activities (and their Horizon positions) through brief
        // USB/Wi-Fi interruptions. The host's manifest reconciles stale slots.
        sentReady = false;
        if (!connected && cursorUpdates != null) {
            cursorUpdates.clear();
            lastCursorBitmap = null;
        }
        releaseDecoder();
        pressedButton = 0;
        fingerCount = 0;
        if(nativeDrag!=null && nativeDrag.source==this) {
            finishDragLocally(false);
            try { video.cancelDragAndDrop(); } catch(RuntimeException ignored){}
        }
        if (dock && transportBadge != null) {
            transportBadge.setText(connected ? message : "...");
            transportBadge.setContentDescription(connected ? "Kuest " + message : "Kuest reconnecting");
        }
    }
}
