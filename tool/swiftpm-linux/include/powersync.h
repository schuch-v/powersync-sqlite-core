#ifndef POWERSYNC_LINUX_CORE_POWERSYNC_H
#define POWERSYNC_LINUX_CORE_POWERSYNC_H

#include <sqlite3.h>

#ifdef __cplusplus
extern "C" {
#endif

int sqlite3_powersync_init(sqlite3 *db, char **error, const sqlite3_api_routines *api);

static inline int powersync_register_extension(void) {
    // SQLite calls the entry point with its API table when opening each connection.
    return sqlite3_auto_extension((void (*)(void))sqlite3_powersync_init);
}

#ifdef __cplusplus
}
#endif

#endif /* POWERSYNC_LINUX_CORE_POWERSYNC_H */
