#include "separator.h"
#include <stdlib.h>
#ifdef _WIN32
__declspec(dllexport)
#endif
int run(const int16_t *in, float *out, int frames, int rate, int mode)
{
    // Each invocation owns its state, including concurrent benchmark tracks.
    separator_t *s=malloc(sizeof *s);
    if (!s) return -1;
    separator_init(s,rate); s->strong=1;
    for (int i=0; i<frames+MUSIC_DELAY; i++) {
        float l=i<frames ? in[2*i] : 0, r=i<frames ? in[2*i+1] : 0;
        separator_sample(s,(stem_t)mode,&l,&r);
        if (i>=MUSIC_DELAY) {
            out[2*(i-MUSIC_DELAY)]=l;
            out[2*(i-MUSIC_DELAY)+1]=r;
        }
    }
    free(s);
    return sizeof *s;
}

