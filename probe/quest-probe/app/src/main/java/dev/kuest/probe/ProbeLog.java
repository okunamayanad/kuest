package dev.kuest.probe;
import android.util.Log;
import org.json.JSONObject;
import java.util.*;
public final class ProbeLog {
 public static final String TAG="KUESTPROBE";
 public static void event(String type, Object... kv){ try { JSONObject o=new JSONObject(); o.put("ts",System.currentTimeMillis()); o.put("event",type); for(int i=0;i+1<kv.length;i+=2) o.put(String.valueOf(kv[i]),kv[i+1]); Log.i(TAG,o.toString()); } catch(Exception e){ Log.i(TAG,"{\"event\":\"log_error\"}"); } }
 public static String s(Object v){return v==null?"null":String.valueOf(v);}
}
