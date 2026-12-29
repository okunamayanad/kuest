package dev.kuest;

import java.util.function.Consumer;

/** Serialize the known-good 40 ms native reset without stale callbacks.
 *  Runs only on the UI thread; no Android APIs, so timing is testable.
 */
final class CursorUpdates<T> {
    interface Scheduler {
        void post(Runnable task, long delayMs);
        void cancel(Runnable task);
    }

    private final Scheduler scheduler;
    private final Consumer<T> apply;
    private final T fallback;
    private T desired;
    private boolean custom;
    private Runnable pending;

    CursorUpdates(Scheduler scheduler, Consumer<T> apply, T fallback) {
        this.scheduler = scheduler;
        this.apply = apply;
        this.fallback = fallback;
    }

    void update(T next, boolean nextCustom, boolean bitmapChanged) {
        desired = next;
        if (!nextCustom) {
            cancel();
            custom = false;
            apply.accept(fallback);
            return;
        }
        if (pending != null) {
            // Keep the existing reset interval. New packets replace its
            // destination, never restart the timer or apply prematurely.
            custom = true;
            return;
        }
        if (custom && bitmapChanged) {
            apply.accept(fallback);
            Runnable task = new Runnable() {
                @Override public void run() {
                    if (pending != this) return;
                    pending = null;
                    apply.accept(desired);
                }
            };
            pending = task;
            scheduler.post(task, 40);
        } else {
            apply.accept(next);
        }
        custom = true;
    }

    private void cancel() {
        if (pending != null) {
            scheduler.cancel(pending);
            pending = null;
        }
    }

    void clear() {
        cancel();
        custom = false;
        desired = null;
        apply.accept(fallback);
    }
}
