// Stereo U-Net. Uses the shared window, FFT and sample interface in separator.c.
#include "karaoke_weights.h"

// Every layer consumes the newest row and emits its centre timestamp. Zero
// histories implement left padding. Frequency-major storage makes subpixel
// upsampling a reshape and keeps the output-channel vector contiguous.
static void conv(const float *a,const float *b,const float *c,
                 int n,int ci,int co,int kernel,int stride,
                 const float *weights,const float *bias,float *dst,int relu)
{
    const float *rows[3]={a,b,c};
    for(int f=0;f<n/stride;f++){
        float *restrict y=dst+f*co;
        memcpy(y,bias,co*sizeof(float));
        int start=f*stride-(kernel-stride)/2;
        int lo=start<0?-start:0, hi=start+kernel>n?n-start:kernel;
        for(int t=0;t<(b?3:1);t++){
            const float *x=rows[t]+(start+lo)*ci;
            const float *w=weights+(t*kernel+lo)*ci*co;
            for(int i=0;i<(hi-lo)*ci;i++,w+=co){
                float q=x[i];
                for(int j=0;j<co;j++) y[j]+=q*w[j];
            }
        }
        if(relu) for(int j=0;j<co;j++) y[j]=y[j]>0?y[j]:0;
    }
}
#define AT(buf,i) ((buf)[(i)%(sizeof(buf)/sizeof((buf)[0]))])
#define TAP(buf,d) AT(buf,t+sizeof(buf)/sizeof((buf)[0])-2*(d)),AT(buf,t+sizeof(buf)/sizeof((buf)[0])-(d)),AT(buf,t)
#define BLOCK(i,d,src,dst,lag) do { \
    if(t>=lag){ \
        conv(TAP(s->src,d),16,48,48,3,1,kw_blocks_##i,kb_blocks_##i,AT(s->dst,t),1); \
        for(int j=0;j<768;j++)AT(s->dst,t)[j]+=AT(s->src,t-d)[j]; \
    } \
} while(0)
static void join_skip(float *data,int n,int k,const float *skip)
{
    for(int i=n-1;i>=0;i--){
        memmove(data+2*i*k,data+i*k,k*sizeof(float));
        memcpy(data+(2*i+1)*k,skip+i*k,k*sizeof(float));
    }
}
static void model_step(separator_t *s,unsigned t)
{
    conv(s->features,NULL,NULL,512,8,24,8,4,kw_enc1,kb_enc1,AT(s->a,t),1);
    if(t>=1)conv(TAP(s->a,1),128,24,32,8,4,kw_enc2,kb_enc2,AT(s->b,t),1);
    if(t>=2)conv(TAP(s->b,1),32,32,48,4,2,kw_enc3,kb_enc3,AT(s->r0,t),1);
    BLOCK(0,1,r0,r1,3);
    BLOCK(1,2,r1,r2,5);
    if(t>=5){
        float *row=AT(s->r2,t);
        conv(row,NULL,NULL,1,768,64,1,1,kw_down,kb_down,s->bridge,1);
        conv(s->bridge,NULL,NULL,1,64,768,1,1,kw_expand,kb_expand,s->expand,1);
        for(int i=0;i<768;i++)row[i]+=s->expand[i];
    }
    BLOCK(2,4,r2,r3,9);
    BLOCK(3,8,r3,r4,17);
    BLOCK(4,1,r4,decoder,18);
    if(t>=19){
        float *d=AT(s->d1,t);
        conv(TAP(s->decoder,1),16,48,64,3,1,kw_dec1,kb_dec1,d,1);
        join_skip(d,32,32,AT(s->b,t-18));
    }
    if(t>=20){
        conv(TAP(s->d1,1),32,64,96,3,1,kw_dec2,kb_dec2,s->d2,1);
        join_skip(s->d2,128,24,AT(s->a,t-20));
        conv(s->d2,NULL,NULL,128,48,8,3,1,kw_out,kb_out,s->mask,0);
        for(int i=0;i<1024;i++) s->mask[i]=1.f/(1.f+expf(-s->mask[i]));
    }
}
static int boundary(int i){return i<256?i:i<384?256+2*(i-256):512+4*(i-384);}
#ifdef STEM_STEADY
#include "restore.inc"
#endif
static void frame(separator_t *s)
{
    unsigned t=(unsigned)s->frame;
    complex_pair_t *x=s->fft;
    for(int i=0;i<FFT_N;i++){
        const int16_t *lr=s->ring[(s->pos+i)&(FFT_N-1)];
        float w=s->window[i]*(.5f/32768.f);
        x[i]=(complex_pair_t){(lr[0]+lr[1])*w,(lr[0]-lr[1])*w};
    }
    fft(s,0);
    float avg=0;
    for(int i=0;i<512;i++){
        float m=0,d=0;
        for(int k=boundary(i);k<boundary(i+1);k++){
            complex_pair_t a=x[k],b=x[(FFT_N-k)&(FFT_N-1)];
            float mr=(a.re+b.re)*.5f,mi=(a.im-b.im)*.5f;
            float sr=(a.im+b.im)*.5f,si=(b.re-a.re)*.5f;
            m+=mr*mr+mi*mi; d+=sr*sr+si*si;
        }
        float *f=s->features+8*i;
        float w=1.f/(boundary(i+1)-boundary(i));
        f[0]=m*w;f[1]=d*w;avg+=f[0]+f[1];
    }
    avg=avg/512+1e-7f;
    for(int i=0;i<512;i++){
        float *f=s->features+8*i,m=f[0],d=f[1];
        f[0]=log2f(m/avg+1e-7f)*.125f;f[1]=log2f(d/avg+1e-7f)*.125f;
        f[2]=log2f((m+d)/avg+1e-7f)*.125f;f[3]=f[0]-f[1];
        f[4]=m/(m+d+1e-7f);f[5]=fminf(.6f,fmaxf(-.4f,f[2]));
        f[6]=i*(2.f/511.f)-1;f[7]=log2f(avg)*.125f;
    }
    estimate(s);
    s->write=(s->write+1)%17;
#ifdef STEM_REFINED
    s->post=(s->post+1)%MASK_FRAMES;
#endif
    model_step(s,t);
    complex_pair_t *old=s->spectra[t%STEREO_AHEAD];
    for(int i=0;i<FFT_N;i++){complex_pair_t temp=old[i];old[i]=x[i];x[i]=temp;}
#ifdef STEM_STEADY
    restore_music(s,x,t);
#endif
    for(int i=0;i<512;i++){
        float side=s->strong?powf(s->mask[2*i+1],1.7f):s->mask[2*i+1];
        for(int k=boundary(i);k<boundary(i+1);k++){
            // The legacy centre estimate arrives earlier. Read the row for
            // the very same spectrum as the stereo estimate, then mix masks.
            float prior=s->anchor[(t+1)%ALIGN_ROWS][k];
            float mid=powf(.65f*prior+.35f*s->mask[2*i],s->strong?2.3f:1.45f);
#ifdef STEM_STEADY
            if(s->stable){mid=s->restore_mid[k];side=s->restore_side[k];}
#endif
            float p=.5f*(mid+side),q=.5f*(mid-side);
            int j=(FFT_N-k)&(FFT_N-1);
            complex_pair_t a=x[k],b=x[j];
            x[k]=(complex_pair_t){p*a.re+q*b.re,p*a.im-q*b.im};
            x[j]=(complex_pair_t){p*b.re+q*a.re,p*b.im-q*a.im};
        }
    }
    fft(s,1);
    for(int i=0;i<HOP;i++){
        float u=s->window[i]*(32768.f/FFT_N),v=s->window[i+HOP]*(32768.f/FFT_N);
        for(int j=0;j<2;j++){
            float sign=j?-1.f:1.f;
            s->backing[i][j]=s->overlap[i][j]+u*(x[i].re+sign*x[i].im);
            s->overlap[i][j]=v*(x[i+HOP].re+sign*x[i+HOP].im);
        }
    }
    s->frame++;
}
void separator_sample(separator_t *s,stem_t mode,float *l,float *r)
{
    int pos=s->pos,k=pos&(HOP-1);
    int16_t *slot=s->dry[pos];
    float dl=slot[0],dr=slot[1];
    int16_t *in=s->ring[pos&(FFT_N-1)];
    slot[0]=in[0]=(int16_t)*l;slot[1]=in[1]=(int16_t)*r;
    *l=mode==VOCALS?dl-s->backing[k][0]:s->backing[k][0];
    *r=mode==VOCALS?dr-s->backing[k][1]:s->backing[k][1];
    s->pos=(pos+1)%MUSIC_DELAY;
    if((s->pos&(HOP-1))==0)frame(s);
}

