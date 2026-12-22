package dev.kuest.popup;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.PopupWindow;
import android.widget.TextView;

/** Standalone geometry probe. No Kuest connection, overlay permission or second Activity. */
public final class PopupActivity extends Activity {
    private static final String TAG = "KuestPopup";
    private static final String[] BACKGROUNDS = {"Şeffaf", "Yarı", "Opak"};
    private static final int[] COLORS = {Color.TRANSPARENT, 0x804678aa, 0xff4678aa};
    private FrameLayout root;
    private LinearLayout dock;
    private TextView background;
    private View edge;
    private int level, blankTaps;
    private PopupWindow popup;
    private TextView selected;
    private int taps;

    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    private TextView label(String text, int color) {
        TextView v = new TextView(this);
        v.setText(text);
        v.setTextColor(color);
        v.setTextSize(16);
        v.setGravity(Gravity.CENTER);
        return v;
    }

    private void style(TextView button, boolean on) {
        GradientDrawable bg = new GradientDrawable();
        bg.setCornerRadius(dp(10));
        bg.setColor(on ? 0xff81e4cf : 0xff2c3746);
        button.setTextColor(on ? 0xff10212c : 0xfff1f5f9);
        button.setBackground(bg);
        button.setSelected(on);
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setFormat(PixelFormat.TRANSLUCENT);
        getWindow().setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL);
        root = new FrameLayout(this);
        // Mark the actual task boundary independently of the popup.
        edge = new View(this);
        edge.setBackgroundColor(0xff81e4cf);
        root.addView(edge, new FrameLayout.LayoutParams(-1, dp(3), Gravity.TOP));
        dock = new LinearLayout(this);
        dock.setGravity(Gravity.CENTER);
        dock.setBackgroundColor(0xff1b2431);
        root.addView(dock, new FrameLayout.LayoutParams(-1, dp(60), Gravity.BOTTOM));
        String[] modes = {"İçeride", "Kısmen", "Dışarıda"};
        for (int i = 0; i < modes.length; i++) {
            int mode = i;
            TextView button = label(modes[i], 0xffffffff);
            style(button, false);
            button.setOnClickListener(v -> toggle(button, mode));
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, dp(44), 1);
            p.setMargins(dp(4), 0, dp(4), 0);
            dock.addView(button, p);
        }
        background = label("", 0xffffffff);
        background.setTextSize(14);
        background.setOnClickListener(v -> {
            level = (level + 1) % COLORS.length;
            blankTaps = 0;
            updateBackground();
        });
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, dp(44), 1);
        p.setMargins(dp(4), 0, dp(4), 0);
        dock.addView(background, p);
        updateBackground();
        root.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
            if (r - l != or - ol || b - t != ob - ot) dismiss();
        });
        setContentView(root);
    }

    private void updateBackground() {
        root.setBackgroundColor(COLORS[level]);
        edge.setVisibility(level == 0 ? View.INVISIBLE : View.VISIBLE);
        style(background, false);
        background.setText(BACKGROUNDS[level] + " · " + blankTaps);
        Log.i(TAG, "task=" + getTaskId() + " background=" + BACKGROUNDS[level]
                + " blankTaps=" + blankTaps);
    }

    @Override public boolean dispatchTouchEvent(MotionEvent event) {
        // Observe delivery without adding a clickable view over the transparent area.
        if (event.getActionMasked() == MotionEvent.ACTION_DOWN) {
            int[] at = new int[2];
            root.getLocationOnScreen(at);
            float x = event.getRawX() - at[0], y = event.getRawY() - at[1];
            if (x >= 0 && x < root.getWidth() && y >= 0 && y < dock.getTop()) {
                blankTaps++;
                updateBackground();
                dismiss();
            }
        }
        return super.dispatchTouchEvent(event);
    }

    private void toggle(TextView button, int mode) {
        boolean close = selected == button;
        dismiss();
        if (close) return;
        selected = button;
        style(button, true);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        int row = Math.min(dp(48), (dock.getTop() - dp(10)) / 3);
        int width = Math.min(dp(300), root.getWidth() - dp(16));
        if (row <= 0 || width <= 0) {
            style(button, false);
            selected = null;
            return;
        }
        String[] names = {"1  ·  Üst", "2  ·  Orta", "3  ·  Alt"};
        int[] colors = {0xffffb679, 0xffc2b0ff, 0xff81e4cf};
        for (int i = 0; i < names.length; i++) {
            TextView band = label(names[i], 0xff101722);
            band.setBackgroundColor(colors[i]);
            int index = i;
            band.setOnClickListener(v -> {
                band.setText(names[index] + "  ✓");
                button.setText("Tık " + (++taps) + "  ·  " + (index + 1));
                Log.i(TAG, "tap task=" + getTaskId() + " mode=" + mode + " row=" + (index + 1));
            });
            content.addView(band, -1, row);
        }
        CharSequence title = button.getText();
        taps = 0;
        popup = new PopupWindow(content, width, 3 * row, false);
        popup.setBackgroundDrawable(new ColorDrawable(0x00000000));
        popup.setTouchModal(false);
        popup.setAnimationStyle(0);
        popup.setClippingEnabled(mode == 0);
        popup.setIsClippedToScreen(false);
        popup.setIsLaidOutInScreen(true);
        popup.setOnDismissListener(() -> {
            button.setText(title);
            style(button, false);
            selected = null;
            popup = null;
        });

        int[] origin = new int[2];
        root.getLocationOnScreen(origin);
        int x = origin[0] + (root.getWidth() - width) / 2;
        // Control, two rows above the edge, then all three above the edge.
        int dy = mode == 0 ? dock.getTop() - dp(5) - 3 * row
                           : mode == 1 ? -2 * row : -3 * row - dp(6);
        popup.showAtLocation(root, Gravity.TOP | Gravity.START, x, origin[1] + dy);
        content.post(() -> {
            if (!content.isAttachedToWindow()) return;
            int[] at = new int[2];
            content.getLocationOnScreen(at);
            Log.i(TAG, "task=" + getTaskId() + " mode=" + mode + " root=" + root.getWidth()
                    + "x" + root.getHeight() + " requestedY=" + dy + " actualY="
                    + (at[1] - origin[1]) + " height=" + content.getHeight());
        });
    }

    private void dismiss() {
        if (popup != null) popup.dismiss();
    }

    @Override protected void onStop() {
        dismiss();
        super.onStop();
    }
}
