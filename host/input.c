#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <linux/input-event-codes.h>
#include <stdlib.h>
#include <string.h>
#include <wayland-client.h>

#include "fake.h"

static struct wl_display* display;
static struct org_kde_kwin_fake_input* fake;
static void global(void* data, struct wl_registry* registry, uint32_t name, const char* interface,
                   uint32_t version) {
    (void)data;
    if (!strcmp(interface, "org_kde_kwin_fake_input"))
        fake = wl_registry_bind(registry, name, &org_kde_kwin_fake_input_interface,
                                version < 6 ? version : 6);
}
static void removed(void* data, struct wl_registry* registry, uint32_t name) {
    (void)data;
    (void)registry;
    (void)name;
}
int main(void) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    display = wl_display_connect(NULL);
    if (!display) return 2;
    struct wl_registry* registry = wl_display_get_registry(display);
    static const struct wl_registry_listener listener = {global, removed};
    wl_registry_add_listener(registry, &listener, NULL);
    wl_display_roundtrip(display);
    if (!fake || org_kde_kwin_fake_input_get_version(fake) < 3) {
        fputs("fake input unavailable\n", stderr);
        return 3;
    }
    org_kde_kwin_fake_input_authenticate(fake, "Kuest", "Forward Quest pointer, touch and keyboard input");
    wl_display_roundtrip(display);
    puts("ready");
    char line[512];
    while (fgets(line, sizeof(line), stdin)) {
        double a = 0, b = 0;
        unsigned id = 0, state = 0;
        if (sscanf(line, "absolute %lf %lf", &a, &b) == 2)
            org_kde_kwin_fake_input_pointer_motion_absolute(fake, wl_fixed_from_double(a),
                                                            wl_fixed_from_double(b));
        else if (sscanf(line, "motion %lf %lf", &a, &b) == 2)
            org_kde_kwin_fake_input_pointer_motion(fake, wl_fixed_from_double(a),
                                                   wl_fixed_from_double(b));
        else if (sscanf(line, "button %u %u", &id, &state) == 2)
            org_kde_kwin_fake_input_button(fake, id, state);
        else if (sscanf(line, "key %u %u", &id, &state) == 2 &&
                 org_kde_kwin_fake_input_get_version(fake) >= 4 && id <= KEY_MAX && state <= 1)
            org_kde_kwin_fake_input_keyboard_key(fake, id, state);
        else if (sscanf(line, "touch_down %u %lf %lf", &id, &a, &b) == 3)
            org_kde_kwin_fake_input_touch_down(fake, id, wl_fixed_from_double(a), wl_fixed_from_double(b));
        else if (sscanf(line, "touch_motion %u %lf %lf", &id, &a, &b) == 3)
            org_kde_kwin_fake_input_touch_motion(fake, id, wl_fixed_from_double(a), wl_fixed_from_double(b));
        else if (sscanf(line, "touch_up %u", &id) == 1)
            org_kde_kwin_fake_input_touch_up(fake, id);
        else if (!strcmp(line, "touch_cancel\n"))
            org_kde_kwin_fake_input_touch_cancel(fake);
        else if (!strcmp(line, "touch_frame\n"))
            org_kde_kwin_fake_input_touch_frame(fake);
        else if (sscanf(line, "axis %u %lf", &id, &a) == 2)
            org_kde_kwin_fake_input_axis(fake, id, wl_fixed_from_double(a));
        else
            continue;
        if (wl_display_roundtrip(display) < 0) return 4;
    }
    wl_display_disconnect(display);
    return 0;
}
