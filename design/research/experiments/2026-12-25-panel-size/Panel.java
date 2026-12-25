package dev.kuest.sizetest;

import android.app.*;
import android.content.Intent;
import android.graphics.Rect;
import android.os.Bundle;
import android.util.Log;
import android.view.*;
import android.widget.TextView;

public class Panel extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        boolean b = getIntent().getBooleanExtra("second", false);
        String name = b ? "B" : "A";
        int minW = b ? 1000 : 500, minH = b ? 640 : 320;
        int maxW = b ? 1500 : 900, maxH = b ? 960 : 600;
        TextView label = new TextView(this);
        label.setGravity(Gravity.CENTER);
        label.setTextSize(22);
        label.setBackgroundColor(b ? 0xff174336 : 0xff21315b);
        setContentView(label);
        View decor = getWindow().getDecorView();
        decor.setMinimumWidth(minW);
        decor.setMinimumHeight(minH);
        label.addOnLayoutChangeListener((v,l,t,r,bot,ol,ot,or,ob) -> {
            Rect bounds = getWindowManager().getCurrentWindowMetrics().getBounds();
            String result = name + "    task " + getTaskId() + "\nPanel " + bounds.width() + " × " + bounds.height()
                + "\nView " + v.getWidth() + " × " + v.getHeight() + "\nTarget " + minW + " × " + minH + " – " + maxW + " × " + maxH;
            Log.i("SizeTest", result.replace("\n", "  ") + " density=" + getResources().getDisplayMetrics().density);
            label.setText(result);
        });
        label.postDelayed(() -> {
            Log.i("SizeTest", name + " setLayout " + maxW + "x" + maxH);
            getWindow().setLayout(maxW, maxH);
        }, 1800);
        if (!b && state == null) label.postDelayed(() -> {
            Intent next = new Intent(this, Panel.class).putExtra("second", true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_DOCUMENT | Intent.FLAG_ACTIVITY_MULTIPLE_TASK);
            startActivity(next, ActivityOptions.makeBasic().setLaunchBounds(new Rect(0,0,1100,700)).toBundle());
        }, 2500);
    }
}
