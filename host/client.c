#define _POSIX_C_SOURCE 200809L
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <wayland-client.h>

#include "cast.h"

static struct wl_display* display;
static struct zkde_screencast_unstable_v1* capture;
static struct zkde_screencast_stream_unstable_v1* stream;
static void closed(void* data, struct zkde_screencast_stream_unstable_v1* s) {
    (void)data;
    (void)s;
    puts("closed");
    fflush(stdout);
    exit(0);
}
static void created(void* data, struct zkde_screencast_stream_unstable_v1* s, uint32_t node) {
    (void)data;
    (void)s;
    printf("created %u\n", node);
    fflush(stdout);
}
static void failed(void* data, struct zkde_screencast_stream_unstable_v1* s, const char* reason) {
    (void)data;
    (void)s;
    printf("failed %s\n", reason);
    fflush(stdout);
    exit(5);
}
static void serial(void* data, struct zkde_screencast_stream_unstable_v1* s, uint32_t hi, uint32_t lo) {
    (void)data;
    (void)s;
    (void)hi;
    (void)lo;
}
static const struct zkde_screencast_stream_unstable_v1_listener stream_listener = {closed, created,
                                                                                   failed, serial};
static void global(void* data, struct wl_registry* registry, uint32_t name, const char* interface,
                   uint32_t version) {
    (void)data;
    if (!strcmp(interface, "zkde_screencast_unstable_v1")) {
        capture = wl_registry_bind(registry, name, &zkde_screencast_unstable_v1_interface,
                                   version < 5 ? version : 5);
    }
}
static void global_remove(void* data, struct wl_registry* registry, uint32_t name) {
    (void)data;
    (void)registry;
    (void)name;
}
int main(int argc, char** argv) {
    pid_t parent = getppid();
    if (prctl(PR_SET_PDEATHSIG, SIGTERM) < 0 || getppid() != parent) return 1;
    if (argc != 2 && (argc != 5 || strcmp(argv[1], "--virtual"))) {
        fprintf(stderr,
                "usage: kuest-capture WINDOW_UUID | kuest-capture --virtual NAME WIDTH HEIGHT\n");
        return 2;
    }
    display = wl_display_connect(NULL);
    if (!display) {
        perror("wl_display_connect");
        return 3;
    }
    struct wl_registry* registry = wl_display_get_registry(display);
    static const struct wl_registry_listener listener = {global, global_remove};
    wl_registry_add_listener(registry, &listener, NULL);
    wl_display_roundtrip(display);
    if (!capture) {
        fputs("KWin screencast protocol unavailable\n", stderr);
        return 4;
    }
    if (argc == 2) {
        stream = zkde_screencast_unstable_v1_stream_window(capture, argv[1], 1);
    } else {
        int width = atoi(argv[3]), height = atoi(argv[4]);
        if (zkde_screencast_unstable_v1_get_version(capture) < 4 || width < 200 || height < 200 ||
            width > 10000 || height > 10000) {
            fputs("invalid virtual output size\n", stderr);
            return 2;
        }
        stream = zkde_screencast_unstable_v1_stream_virtual_output_with_description(
            capture, argv[2], "kuest managed output", width, height, wl_fixed_from_int(1), 1);
    }
    zkde_screencast_stream_unstable_v1_add_listener(stream, &stream_listener, NULL);
    wl_display_roundtrip(display);
    while (wl_display_dispatch(display) >= 0) {
    }
    wl_display_disconnect(display);
    return 1;
}
