package dev.kuest.probe;
import android.graphics.*; import android.app.*; import android.os.*; import android.view.*; import android.widget.*; import java.util.*;
public abstract class InputLogger extends Activity {
 protected TextView eventView; private final ArrayDeque<String> recent=new ArrayDeque<>(); protected boolean pointerCapture, pointerIcon; private boolean bitmapIcon; private PointerIcon customIcon;
 protected void initInputView(TextView v){eventView=v;}
 private String sources(int s){StringBuilder b=new StringBuilder(); int[] a={InputDevice.SOURCE_MOUSE,InputDevice.SOURCE_TOUCHSCREEN,InputDevice.SOURCE_KEYBOARD,InputDevice.SOURCE_GAMEPAD,InputDevice.SOURCE_JOYSTICK,InputDevice.SOURCE_TOUCHPAD,InputDevice.SOURCE_TRACKBALL}; String[] n={"SOURCE_MOUSE","SOURCE_TOUCHSCREEN","SOURCE_KEYBOARD","SOURCE_GAMEPAD","SOURCE_JOYSTICK","SOURCE_TOUCHPAD","SOURCE_TRACKBALL"}; for(int i=0;i<a.length;i++) if((s&a[i])==a[i]){if(b.length()>0)b.append('|');b.append(n[i]);} return b.length()==0?String.valueOf(s):b.toString();}
 private void motion(String where,MotionEvent e){String x="motion "+where+" action="+MotionEvent.actionToString(e.getActionMasked())+" source="+sources(e.getSource())+" tool="+e.getToolType(0)+" buttons="+e.getButtonState()+" actionButton="+e.getActionButton()+" x="+e.getX()+" y="+e.getY()+" vscroll="+e.getAxisValue(MotionEvent.AXIS_VSCROLL)+" hscroll="+e.getAxisValue(MotionEvent.AXIS_HSCROLL)+" relx="+e.getAxisValue(MotionEvent.AXIS_RELATIVE_X)+" rely="+e.getAxisValue(MotionEvent.AXIS_RELATIVE_Y)+" scroll="+e.getAxisValue(MotionEvent.AXIS_SCROLL)+" device="+(e.getDevice()==null?"?":e.getDevice().getName())+" id="+e.getDeviceId()+" meta="+e.getMetaState(); addRecent(x); ProbeLog.event("input_motion","where",where,"action",MotionEvent.actionToString(e.getActionMasked()),"source",sources(e.getSource()),"tool",e.getToolType(0),"buttonState",e.getButtonState(),"actionButton",e.getActionButton(),"x",e.getX(),"y",e.getY(),"vscroll",e.getAxisValue(MotionEvent.AXIS_VSCROLL),"hscroll",e.getAxisValue(MotionEvent.AXIS_HSCROLL),"relativeX",e.getAxisValue(MotionEvent.AXIS_RELATIVE_X),"relativeY",e.getAxisValue(MotionEvent.AXIS_RELATIVE_Y),"scroll",e.getAxisValue(MotionEvent.AXIS_SCROLL),"device",e.getDevice()==null?"":e.getDevice().getName(),"deviceId",e.getDeviceId(),"meta",e.getMetaState()); if(bitmapIcon && e.getActionMasked()==MotionEvent.ACTION_HOVER_MOVE){getWindow().getDecorView().setPointerIcon(customIcon);} else if(pointerIcon && e.getActionMasked()==MotionEvent.ACTION_HOVER_MOVE){int[] types={PointerIcon.TYPE_TEXT,PointerIcon.TYPE_HAND,PointerIcon.TYPE_CROSSHAIR,PointerIcon.TYPE_ALL_SCROLL,PointerIcon.TYPE_GRAB}; getWindow().getDecorView().setPointerIcon(PointerIcon.getSystemIcon(this,types[(int)(SystemClock.uptimeMillis()/800)%types.length]));}}
 private void key(String where,KeyEvent e){String x="key "+where+" action="+keyAction(e.getAction())+" code="+e.getKeyCode()+" scan="+e.getScanCode()+" repeat="+e.getRepeatCount()+" source="+sources(e.getSource())+" device="+(e.getDevice()==null?"?":e.getDevice().getName()); addRecent(x); ProbeLog.event("input_key","where",where,"action",keyAction(e.getAction()),"keyCode",e.getKeyCode(),"scanCode",e.getScanCode(),"repeat",e.getRepeatCount(),"source",sources(e.getSource()),"device",e.getDevice()==null?"":e.getDevice().getName(),"deviceId",e.getDeviceId(),"meta",e.getMetaState());}
 private String keyAction(int a){return a==KeyEvent.ACTION_DOWN?"ACTION_DOWN":a==KeyEvent.ACTION_UP?"ACTION_UP":a==KeyEvent.ACTION_MULTIPLE?"ACTION_MULTIPLE":String.valueOf(a);}
 protected void addRecent(String s){recent.addLast(s); while(recent.size()>10)recent.removeFirst(); if(eventView!=null){StringBuilder b=new StringBuilder(); for(String x:recent)b.append(x).append('\n'); eventView.setText(b.toString());}}
 @Override public boolean dispatchTouchEvent(MotionEvent e){motion("dispatchTouchEvent",e); return super.dispatchTouchEvent(e);} @Override public boolean dispatchGenericMotionEvent(MotionEvent e){motion("dispatchGenericMotionEvent",e); return super.dispatchGenericMotionEvent(e);} public boolean onCapturedPointerEvent(MotionEvent e){motion("onCapturedPointerEvent",e); return true;} @Override public boolean dispatchKeyEvent(KeyEvent e){key("dispatchKeyEvent",e); return super.dispatchKeyEvent(e);} 
 protected void addBitmapTest(LinearLayout root){
  ToggleButton toggle=new ToggleButton(this);
  toggle.setTextOn("Custom bitmap cursor ON"); toggle.setTextOff("Custom bitmap cursor OFF");
  toggle.setChecked(false); root.addView(toggle);
  toggle.setOnCheckedChangeListener((b,enabled)->{
   bitmapIcon=enabled;
   if(enabled){
    Bitmap bitmap=Bitmap.createBitmap(48,48,Bitmap.Config.ARGB_8888);
    Canvas canvas=new Canvas(bitmap);
    Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    paint.setColor(Color.MAGENTA); canvas.drawCircle(24,24,19,paint);
    paint.setColor(Color.CYAN); paint.setStrokeWidth(5);
    canvas.drawLine(4,24,44,24,paint); canvas.drawLine(24,4,24,44,paint);
    customIcon=PointerIcon.create(bitmap,24,24);
    getWindow().getDecorView().setPointerIcon(customIcon);
   } else {
    getWindow().getDecorView().setPointerIcon(PointerIcon.getSystemIcon(this,PointerIcon.TYPE_DEFAULT));
   }
   ProbeLog.event("custom_bitmap_cursor","enabled",enabled);
  });
 }
 protected void wireToggles(CompoundButton capture,CompoundButton icon){capture.setOnCheckedChangeListener((b,c)->{pointerCapture=c; if(c)getWindow().getDecorView().requestPointerCapture(); else getWindow().getDecorView().releasePointerCapture(); ProbeLog.event("pointer_capture","enabled",c);}); icon.setOnCheckedChangeListener((b,c)->{pointerIcon=c; ProbeLog.event("pointer_icon_cycle","enabled",c);});}
}
