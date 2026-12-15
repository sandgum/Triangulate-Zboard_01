#include "separator.h"
#include <stdlib.h>
// Return final Steady stereo masks and one unused zero channel.
__declspec(dllexport) int extract(const int16_t *in,float *out,int n,int rate) {
    separator_t *s=malloc(sizeof *s);
    if(!s)return -1;
    separator_init(s,rate);
    int frames=(n+HOP-1)/HOP+1;
    for(int t=0;t<frames+STEREO_AHEAD;t++){
        for(int k=0;k<HOP;k++){
            int i=t*HOP+k;
            float l=i<n?in[2*i]:0,r=i<n?in[2*i+1]:0;
            separator_sample(s,BACKING,&l,&r);
        }
        if(t<STEREO_AHEAD)continue;
        for(int k=0;k<1024;k++) {
            out[k]=s->restore_mid[k];
            out[k+1024]=s->restore_side[k];
            out[k+2048]=0;
        }
        out+=3072;
    }
    free(s);
    return frames;
}
