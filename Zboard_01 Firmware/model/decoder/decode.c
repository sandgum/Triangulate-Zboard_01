// Freestanding MP3 -> centred, interleaved PCM16. No host calls or filenames.
#include <stdint.h>
#include <string.h>
#define MINIMP3_NO_SIMD
#define MINIMP3_ONLY_MP3
#define MINIMP3_IMPLEMENTATION
#include "minimp3.h"

static unsigned char input[16*1024*1024];
static int16_t output[48000*60*2];
static int16_t frame[MINIMP3_MAX_SAMPLES_PER_FRAME];
static mp3dec_t decoder;
#define EXPORT(name) __attribute__((export_name(#name)))
EXPORT(input_ptr) uint32_t input_ptr(void) { return (uint32_t)(uintptr_t)input; }
EXPORT(output_ptr) uint32_t output_ptr(void) { return (uint32_t)(uintptr_t)output; }

EXPORT(decode) int decode(int bytes) {
    if (bytes<=0 || bytes>(int)sizeof(input)) return 0;
    int rate=0, channels=0, start=0, count=0;
    // Count actual decoded samples, then decode again to extract only the middle.
    for (int pass=0; pass<2; pass++) {
        memset(&decoder,0,sizeof(decoder));
        mp3dec_init(&decoder);
        int total=0, copied=0;
        for (int offset=0;offset<bytes;) {
            mp3dec_frame_info_t info={0};
            int n=mp3dec_decode_frame(&decoder,input+offset,bytes-offset,frame,&info);
            if (info.frame_bytes<=0 || info.frame_bytes>bytes-offset) break;
            offset+=info.frame_bytes;
            if (!n) continue;
            if (n<0 || n>1152 || info.layer!=3 || info.channels<1 || info.channels>2) return 0;
            if (!rate) {
                rate=info.hz;
                channels=info.channels;
                if (rate!=22050 && rate!=32000 && rate!=44100 && rate!=48000) return 0;
            }
            if (rate!=info.hz || channels!=info.channels || total+n>rate*600) return 0;
            if (pass && total+n>start) {
                int skip=total<start ? start-total : 0;
                int take=n-skip;
                if (take>count-copied) take=count-copied;
                memcpy(output+copied*channels,frame+skip*channels,take*channels*sizeof(int16_t));
                copied+=take;
                if (copied==count) return rate*2+(channels-1);
            }
            total+=n;
        }
        if (!rate || total<rate*60) return 0;
        count=rate*60;
        start=(total-count)/2;
    }
    return 0;
}
