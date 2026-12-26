#pragma once
#include <stdbool.h>

// Reads x.y.z. Returns what follows it, or NULL if the text is anything else.
static inline const char *version_read(const char *s, int v[3])
{
    for (int i=0; i<3; i++) {
        int digits = 0;
        for (v[i]=0; *s >= '0' && *s <= '9' && digits < 6; s++, digits++) v[i] = v[i]*10 + *s-'0';
        if (!digits || (i < 2 && *s++ != '.')) return 0;
    }
    return s;
}

// A release may only replace something older, so that an old one cannot be sent again. A test
// build like 0.6.0-t1 counts as 0.6.0 when it is the one running, and never as a release.
static inline bool version_newer(const char *next, const char *running)
{
    int a[3], b[3];
    const char *rest = version_read(next,a);
    if (!rest || *rest || !version_read(running,b)) return false;
    for (int i=0; i<3; i++) if (a[i] != b[i]) return a[i] > b[i];
    return false;
}
