static void qconv(separator_t *s,const float *a,const float *b,const float *c,
                 int n,int ci,int co,int kernel,int stride,
                 unsigned weight,unsigned bias,float *dst,int relu)
{
    const float *inputs[3]={a,b,c};
    int nt=b?3:1;
    const int8_t *weights=(const int8_t *)(packed_model+weight);
    const float *offset=(const float *)(packed_model+bias);
    const float *scale=offset-co;
    float sx[3];
    int pad=(kernel-stride)/2*ci;
    // Exact zero padding, including both boundaries. Max pad is 64 (decoder).
    // Each step is a multiple of 16 bytes even for 8 and 24 channel layers.
    
    for (int t=0;t<nt;t++) {
        memset(s->qi[t],0,pad);
        memset(s->qi[t]+pad+n*ci,0,pad);
        float peak=1e-8f;
        for(int k=0;k<n*ci;k++) {
            float q=fabsf(inputs[t][k]);
            if (q>peak) peak=q;
        }
        sx[t]=peak/127.f;
        float inv=1.f/sx[t];
        for(int k=0;k<n*ci;k++){
            float v=inputs[t][k]*inv;
            s->qi[t][k+pad]=(int8_t)(v+(v<0?-.5f:.5f));
        }
    }
    for(int f=0;f<n/stride;f++){
        float *restrict y=dst+f*co;
        memcpy(y,offset,co*sizeof(float));
        for(int t=0;t<nt;t++){
            const int8_t *x=s->qi[t]+f*stride*ci;
            const int8_t *w=weights+t*kernel*ci*co;
            int32_t *restrict acc=s->acc;
            rows8(x,w,acc,co,kernel*ci);
            for(int j=0;j<co;j++)y[j]+=(float)acc[j]*sx[t]*scale[j];
        }
        if(relu)for(int j=0;j<co;j++)y[j]=y[j]>0?y[j]:0;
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
