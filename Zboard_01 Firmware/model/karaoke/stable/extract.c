#include "separator.h"
#include <stdlib.h>
// Return the two networks' raw, time-aligned retention masks prior to blending.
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
            int j=k<256?k:k<512?256+(k-256)/2:384+(k-512)/4;
            out[k]=s->anchor[(t+1)%ALIGN_ROWS][k];
            out[k+1024]=s->mask[j*2];
            out[k+2048]=s->mask[j*2+1];
        }
        out+=3072;
    }
    free(s);
    return frames;
}
