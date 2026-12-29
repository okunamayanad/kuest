package dev.kuest;

import java.util.*;
public class CursorUpdatesTest {
    static class Clock implements CursorUpdates.Scheduler {
        long now;
        Map<Runnable, Long> tasks = new LinkedHashMap<>();
        public void post(Runnable task, long delayMs) { tasks.put(task, now + delayMs); }
        public void cancel(Runnable task) { tasks.remove(task); }
        void advance(long ms) {
            now += ms;
            for (Runnable task : List.copyOf(tasks.keySet()))
                if (tasks.get(task) <= now) { tasks.remove(task); task.run(); }
        }
    }
    static void equal(Object a, Object b) {
        if (!Objects.equals(a,b)) throw new AssertionError(a+" != "+b);
    }
    public static void main(String[] args) {
        Clock time=new Clock();
        List<String> applied=new ArrayList<>();
        CursorUpdates<String> c=new CursorUpdates<>(time,applied::add,"default");
        c.update("arrow",true,false);
        c.update("text",true,true);
        time.advance(10);
        c.update("resize",true,true);
        c.update("resize-hotspot2",true,false);
        equal(applied,List.of("arrow","default"));
        time.advance(29);
        equal(applied,List.of("arrow","default"));
        time.advance(1);
        equal(applied,List.of("arrow","default","resize-hotspot2"));
        c.update("text",true,true);
        c.update("default",false,true);
        time.advance(100);
        equal(applied.get(applied.size()-1),"default");
        c.update("hand",true,true);
        c.update("text",true,true);
        c.clear();
        time.advance(100);
        equal(applied.get(applied.size()-1),"default");
        c.update("arrow",true,false);
        equal(applied.get(applied.size()-1),"arrow");
        // Sustain a burst of cursor shape updates, including duplicates.
        int before=applied.size();
        for(int i=0;i<10000;i++) {
            c.update("shape"+i,true,true);
            time.advance(1);
        }
        time.advance(40);
        equal(applied.get(applied.size()-1),"shape9999");
        if(applied.size()-before < 400) throw new AssertionError("burst starved cursor");
        equal(time.tasks.size(),0);
        System.out.println("Cursor timing emulation passed; 10000 shape changes");
    }
}
