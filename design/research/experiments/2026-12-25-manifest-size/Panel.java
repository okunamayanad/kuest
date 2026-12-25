package dev.kuest.minsizetest;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.widget.TextView;

public class Panel extends Activity {
    public static class Large extends Panel {}

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        boolean large = this instanceof Large;
        TextView label = new TextView(this);
        label.setGravity(Gravity.CENTER);
        label.setTextSize(24);
        label.setBackgroundColor(large ? 0xff174336 : 0xff21315b);
        setContentView(label);
        label.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob) -> {
            float density = getResources().getDisplayMetrics().density;
            String result = (large ? "B    min 1120 × 720" : "A    min 480 × 500")
                + " dp\n" + Math.round(v.getWidth()/density) + " × " + Math.round(v.getHeight()/density) + " dp";
            label.setText(result);
            Log.i("KuestMinTest", result.replace("\n", "    ") + " task=" + getTaskId()
                + " density=" + density + " bounds=" + getWindowManager().getCurrentWindowMetrics().getBounds());
        });
        if (!large && state == null) label.postDelayed(() -> startActivity(new Intent(this, Large.class)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_DOCUMENT | Intent.FLAG_ACTIVITY_MULTIPLE_TASK)), 1200);
    }
}
