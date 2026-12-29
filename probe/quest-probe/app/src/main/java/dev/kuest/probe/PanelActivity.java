package dev.kuest.probe;
import android.os.*;import android.content.*;import android.content.res.Configuration;import android.graphics.Color;import android.view.*;import android.widget.*;import java.util.*;
public class PanelActivity extends InputLogger {
 private int number; private TextView title; private DecoderRunner decoder;
 @Override protected void onCreate(Bundle b){super.onCreate(b);number=getIntent().getIntExtra("number",0); boolean decode=getIntent().getBooleanExtra("decode",false); String codec=getIntent().getStringExtra("codec"); LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(24,24,24,24); title=new TextView(this);title.setTextSize(40);title.setTextColor(Color.WHITE);title.setText("Panel "+number);root.addView(title,new LinearLayout.LayoutParams(-1,0,1)); if(decode){ if(getIntent().getBooleanExtra("grid",false)){ int n=getIntent().getIntExtra("gridN",1); GridLayout grid=new GridLayout(this); grid.setColumnCount((int)Math.ceil(Math.sqrt(n))); for(int i=0;i<n;i++){SurfaceView sv=new SurfaceView(this); grid.addView(sv,new ViewGroup.LayoutParams(320,200)); new DecoderRunner(sv,codec==null?"h264":codec,i);} root.addView(grid,new LinearLayout.LayoutParams(-1,0,5)); } else {SurfaceView sv=new SurfaceView(this);root.addView(sv,new LinearLayout.LayoutParams(-1,0,5));decoder=new DecoderRunner(sv,codec==null?"h264":codec,number);} } TextView ev=new TextView(this);ev.setTextSize(10);root.addView(ev,new LinearLayout.LayoutParams(-1,0,2));setContentView(root);initInputView(ev); ToggleButton cap=new ToggleButton(this);cap.setTextOn("Pointer capture ON");cap.setTextOff("Pointer capture OFF");ToggleButton ic=new ToggleButton(this);ic.setTextOn("Pointer icon cycle ON");ic.setTextOff("Pointer icon cycle OFF");root.addView(cap);root.addView(ic);wireToggles(cap,ic);addBitmapTest(root);addDragTest(root); ProbeLog.event("panel_onCreate","panel",number,"decode",decode,"codec",codec==null?"":codec); ControlActivity.panels.add(this); ControlActivity.panelCreated(number); }
 private void addDragTest(LinearLayout root){
  TextView source=new TextView(this);
  source.setText("DRAG ME to another probe panel");
  source.setTextSize(22); source.setPadding(20,20,20,20);
  source.setBackgroundColor(Color.MAGENTA);
  root.addView(source);
  TextView target=new TextView(this);
  target.setText("DROP HERE (panel "+number+")");
  target.setTextSize(22); target.setPadding(20,20,20,20);
  target.setBackgroundColor(Color.DKGRAY); root.addView(target);
  final float[] start=new float[2];
  final boolean[] started={false};
  source.setOnTouchListener((v,e)->{
   int action=e.getActionMasked();
   if(action==MotionEvent.ACTION_DOWN){start[0]=e.getX();start[1]=e.getY();started[0]=false;return true;}
   if(action==MotionEvent.ACTION_MOVE && !started[0] && Math.hypot(e.getX()-start[0],e.getY()-start[1])>ViewConfiguration.get(this).getScaledTouchSlop()){
    started[0]=true;
    boolean ok=v.startDragAndDrop(ClipData.newPlainText("kuest-probe","probe panel "+number),new View.DragShadowBuilder(v),null,View.DRAG_FLAG_GLOBAL);
    ProbeLog.event("native_drag_start","panel",number,"success",ok);
   }
   return true;
  });
  root.setOnDragListener((v,e)->{
   int action=e.getAction();
   if(action!=DragEvent.ACTION_DRAG_LOCATION)ProbeLog.event("native_drag_event","panel",number,"action",action,"result",e.getResult());
   if(action==DragEvent.ACTION_DRAG_STARTED)return true;
   if(action==DragEvent.ACTION_DRAG_ENTERED){target.setBackgroundColor(Color.GREEN);target.setText("DRAG ENTERED panel "+number);}
   if(action==DragEvent.ACTION_DRAG_EXITED){target.setBackgroundColor(Color.DKGRAY);target.setText("DRAG EXITED panel "+number);}
   if(action==DragEvent.ACTION_DROP){
    CharSequence payload=e.getClipData()!=null?e.getClipData().getItemAt(0).getText():"no data";
    target.setText("DROP RECEIVED: "+payload);
    target.setBackgroundColor(Color.GREEN);return true;
   }
   return true;
  });
 }
 @Override protected void onResume(){super.onResume();ProbeLog.event("panel_onResume","panel",number);} @Override protected void onPause(){ProbeLog.event("panel_onPause","panel",number);super.onPause();} @Override protected void onStop(){ProbeLog.event("panel_onStop","panel",number);super.onStop();} @Override protected void onDestroy(){if(decoder!=null)decoder.stop();ProbeLog.event("panel_onDestroy","panel",number);ControlActivity.panels.remove(this); ControlActivity.panelDestroyed(number);super.onDestroy();} @Override public void onWindowFocusChanged(boolean h){super.onWindowFocusChanged(h);ProbeLog.event("panel_windowFocus","panel",number,"hasFocus",h);} @Override public void onConfigurationChanged(Configuration c){super.onConfigurationChanged(c);ProbeLog.event("panel_configurationChanged","panel",number,"widthDp",c.screenWidthDp,"heightDp",c.screenHeightDp,"density",getResources().getDisplayMetrics().density);}
}
