// Every temporal tap points into a fixed, non-overlapping row of the history.
// Cache the row at first use and refresh the newest tap on every write.
// A 2x pitch keeps the zero halos in the cleared state between adjacent rows.
static inline __attribute__((always_inline)) void qconv(separator_t *s,const float *a,const float *b,const float *c,
                 int n,int ci,int co,int kernel,int stride,
                 unsigned weight,unsigned bias,float *dst,int relu)
{
    const float *inputs[3]={a,b,c};
    const int nt=b?3:1, width=kernel*ci;
    const int8_t *w=(const int8_t *)(packed_model+weight), *x[3];
    const float *offset=(const float *)(packed_model+bias);
    const float *scale=offset-co;
    float sx[3];
    const int pad=(kernel-stride)/2*ci;
    if(nt==1){
        memset(s->qi,0,pad);memset(s->qi+pad+n*ci,0,pad);
        sx[0]=quant8(a,n*ci,s->qi+pad);x[0]=s->qi;
    }else for(int t=0;t<3;t++){
        unsigned loc=((uintptr_t)inputs[t]-(uintptr_t)&s->z0)/sizeof(float);
        int8_t *q=s->qhistory+2*loc;
        if(t==2||!s->cached[loc/64])s->cached[loc/64]=quant8(inputs[t],n*ci,q+pad);
        sx[t]=s->cached[loc/64];x[t]=q;
    }
    for(int f=0;f<n/stride;f++){
        float *restrict y=dst+f*co;
        for(int t=0;t<nt;t++)rows8(x[t]+f*stride*ci,w+t*width*co,s->acc[t],co,width);
        #pragma GCC unroll 8
        for(int j=0;j<co;j++){
            float sum=(float)s->acc[0][j]*sx[0];
            if(nt==3)sum+=((float)s->acc[1][j]*sx[1]+(float)s->acc[2][j]*sx[2]);
            float z=offset[j]+sum*scale[j];
            y[j]=relu?fmaxf(0,z):z;
        }
    }
}
#define conv(...) qconv(s,__VA_ARGS__)
#define AT(buf,i) ((buf)[(i)%(sizeof(buf)/sizeof((buf)[0]))])
#define TAP(buf,d) AT(buf,t+sizeof(buf)/sizeof((buf)[0])-2*(d)),AT(buf,t+sizeof(buf)/sizeof((buf)[0])-(d)),AT(buf,t)
#define BLOCK(i,d,src,dst,lag) do { \
    if(t>=lag-d){ \
        conv(AT(s->src,t),NULL,NULL,1,768,320,1,1,kw_g##i##_0,kb_g##i##_0,AT(s->z##i,t),1); \
    } \
    if(t>=lag){ \
        conv(TAP(s->src,d),16,48,48,3,1,kw_blocks_##i,kb_blocks_##i,AT(s->dst,t),1); \
        conv(TAP(s->z##i,d),1,320,320,1,1,kw_g##i##_1,kb_g##i##_1,s->temporal,1); \
        conv(s->temporal,NULL,NULL,1,320,768,1,1,kw_g##i##_2,kb_g##i##_2,s->expand,0); \
        for(int j=0;j<768;j++)AT(s->dst,t)[j]+=AT(s->src,t-d)[j]+s->expand[j]; \
    } \
} while(0)
