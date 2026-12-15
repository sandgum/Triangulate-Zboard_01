// Per-bin restoration from the two mixture masks. All powers come from
// the aligned spectrum, before either attenuation or inverse transform.
#include "restore_weights.h"
static inline float share(float a,float b){return a/(a+b+1e-7f);}
static inline float limit_gain(float x){return fmaxf(0.f,fminf(1.24f,x));}
static void restore_music(separator_t *s,complex_pair_t *x,unsigned t)
{
    float *mid=s->restore_mid,*side=s->restore_side;
    float pm=0,ps=0,mass=0,kept=0,total=0;
    const float *prior=s->anchor[(t+1)%ALIGN_ROWS];
    for(int i=0;i<512;i++){
        for(int k=boundary(i);k<boundary(i+1);k++){
            complex_pair_t a=x[k],b=x[(FFT_N-k)&(FFT_N-1)];
            float mr=(a.re+b.re)*.5f,mi=(a.im-b.im)*.5f;
            float sr=(a.im+b.im)*.5f,si=(b.re-a.re)*.5f;
            mid[k]=mr*mr+mi*mi;side[k]=sr*sr+si*si;
            pm+=mid[k];ps+=side[k];
            float weight=sqrtf(mid[k]+side[k]+1e-12f);
            float base=.65f*prior[k]+.35f*s->mask[2*i];
            mass+=weight;kept+=base*weight;total+=base;
        }
    }
    const float average=(pm+ps)/HOP,global_keep=kept/(mass+HOP*1e-6f);
    const float global_mid=share(pm,ps);
    for(int i=0;i<512;i++){
        for(int k=boundary(i);k<boundary(i+1);k++){
            float a=prior[k],b=s->mask[2*i],c=s->mask[2*i+1];
            float base=.65f*a+.35f*b,e=mid[k]+side[k];
            const int prev=(t+3)%4,slot=t%4;
            if(s->stable){
                float f[16]={a,b,c,fabsf(a-b),base*base,k/1024.f,fminf(1.f,k/128.f),
                    share(mid[k],side[k]),share(e,average),share(e,s->restore_energy[prev][k]),
                    s->restore_history[prev][k],s->restore_history[slot][k],global_keep,
                    global_mid,total/HOP,share(e,s->restore_energy[slot][k])};
                float gm=1+restore_b1[0],gs=1+restore_b1[1];
                for(int j=0;j<12;j++){
                    float h=restore_b0[j];
                    for(int u=0;u<16;u++)h+=f[u]*restore_w0[j*16+u];
                    h=fmaxf(0,h);
                    gm+=h*restore_w1[j];gs+=h*restore_w1[j+12];
                }
                mid[k]=limit_gain(base*gm);side[k]=limit_gain(c*gs);
            }
            s->restore_history[slot][k]=base;
            s->restore_energy[slot][k]=e;
        }
    }
}
