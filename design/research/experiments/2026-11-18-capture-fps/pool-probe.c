// Private benchmark only. Substitute KWin's preferred and maximum pool size
// when it advertises SPA_PARAM_Buffers. Leave negotiation and ownership to PipeWire.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pipewire/pipewire.h>
#include <spa/param/buffers.h>
#include <spa/pod/iter.h>
#include <spa/pod/builder.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int pw_stream_update_params(struct pw_stream *stream, const struct spa_pod **params, uint32_t count)
{
    static int (*update)(struct pw_stream *, const struct spa_pod **, uint32_t);
    if (!update) {
        void *library = dlopen("libpipewire-0.3.so.0", RTLD_LAZY | RTLD_NOLOAD);
        update = dlsym(library, "pw_stream_update_params");
    }
    const char *path = getenv("KUEST_POOL");
    FILE *setting = path ? fopen(path, "r") : NULL;
    int size = 0;
    if (setting) {
        if (fscanf(setting, "%d", &size) != 1)
            size = 0;
        fclose(setting);
    }
    if (size != 16)
        return update(stream, params, count);

    const struct spa_pod *args[count];
    struct spa_pod *owned[count];
    for (uint32_t i = 0; i < count; i++) {
        args[i] = params[i];
        owned[i] = NULL;
        if (!spa_pod_is_object_type(params[i], SPA_TYPE_OBJECT_ParamBuffers))
            continue;
        struct spa_pod *pod = spa_pod_copy(params[i]);
        if (!pod)
            continue;
        args[i] = owned[i] = pod;
        struct spa_pod_prop *prop = (struct spa_pod_prop *)spa_pod_find_prop(pod, NULL, SPA_PARAM_BUFFERS_buffers);
        if (!prop || !spa_pod_is_choice(&prop->value))
            continue;
        struct spa_pod_choice *choice = (struct spa_pod_choice *)&prop->value;
        if (SPA_POD_CHOICE_TYPE(choice) == SPA_CHOICE_Range &&
            SPA_POD_CHOICE_VALUE_TYPE(choice) == SPA_TYPE_Int &&
            SPA_POD_CHOICE_N_VALUES(choice) == 3) {
            int32_t *values = SPA_POD_CHOICE_VALUES(choice);
            values[0] = values[2] = size;
        }
    }
    int result = update(stream, args, count);
    for (uint32_t i = 0; i < count; i++)
        free(owned[i]);
    return result;
}
