// Causal stereo transfer, sinusoidal continuation and stochastic texture.
// History contains only the output of Zieve_02 Full. No recursive feedback.
typedef complex_pair_t zz_t;
static inline zz_t zmul(zz_t a,zz_t b){
    return (zz_t){a.re*b.re-a.im*b.im,a.im*b.re+a.re*b.im};
}
static inline zz_t zcross(zz_t a,zz_t b){
    return (zz_t){a.re*b.re+a.im*b.im,a.im*b.re-a.re*b.im};
}
static inline zz_t ztimes(zz_t a,float g){return (zz_t){a.re*g,a.im*g};}
static inline float zpow(zz_t a){return a.re*a.re+a.im*a.im;}
static inline float unit(float a){return fminf(1.f,fmaxf(0.f,a));}
static void fill_step(separator_t *s,unsigned t,zz_t *x){
    float (*f)[20]=s->gen_input;
    memset(f,0,sizeof(s->gen_input));
    float mean=0,original=0,lo=0,hi=0,wide=0;
    for(int k=0;k<1024;k++){
        int j=(2048-k)&2047;
        zz_t a=x[k],b=x[j];
        zz_t im={.5f*(a.re+b.re),.5f*(a.im-b.im)};
        zz_t is={.5f*(a.im+b.im),.5f*(b.re-a.re)};
        float m=s->hf_mid[k],d=s->hf_side[k];
        zz_t y=ztimes(im,m),w=ztimes(is,d),c=zcross(y,w);
        zz_t y1=s->prev_y[(t+3)%4][k],y2=s->prev_y[(t+2)%4][k];
        zz_t u={0,0};
        float den=1.e-8f;
        for(int h=1;h<=4;h++){
            int idx=(t+4-h)%4;
            zz_t past=s->prev_w[idx][k],cross=zcross(s->prev_y[idx][k],past);
            float g=1.25f-.25f*h;
            u.re+=g*cross.re;u.im+=g*cross.im;den+=g*zpow(past);
        }
        u=ztimes(u,1.f/fmaxf(den,sqrtf(zpow(u))/1.6f));
        zz_t osc=ztimes(zcross(y1,y2),1.f/fmaxf(1.e-8f,fmaxf(zpow(y1),zpow(y2))));
        float hz=k*s->rate*(1.f/2048.f);
        float hole=(1-m)*unit(hz/400.f);
        float cap=sqrtf(unit((zpow(im)+zpow(w))/(zpow(y1)+1.e-8f)));
        zz_t stereo=ztimes(zmul(u,w),hole),tone=ztimes(zmul(osc,y1),hole*cap);
        float qd=d*d,mp=s->gen_prev_mask[k],qp=mp*mp;
        s->gen_prev_mask[k]=m;
        float edge=hole*(.5f+.5f*d),noise=hole*unit((hz-2500.f)/1800.f);
        s->prev_y[t%4][k]=y;s->prev_w[t%4][k]=w;
        s->gen_c[k]=ztimes(stereo,qd*qd);s->gen_t[k]=ztimes(tone,qp*qp);
        s->gen_e[k]=edge*qd*qd;s->gen_r[k]=noise*qd*qd;
        float *q=f[k/16],after=zpow(y)+zpow(w),before=zpow(im)+zpow(is);
        mean+=after;original+=before;wide+=zpow(w);
        if(k<192)lo+=after;else hi+=after;
        q[0]+=hz/12000.f;q[1]+=after;q[2]+=before;q[4]+=m;q[5]+=d;
        q[6]+=zpow(y);q[7]+=zpow(im);q[8]+=c.re;q[9]+=c.im;
        q[10]+=sqrtf(after);q[11]+=zpow(stereo);q[12]+=zpow(tone);
        q[13]+=sqrtf(zpow(osc));q[14]+=sqrtf(zpow(u));
        q[15]+=zpow(y1)+zpow(s->prev_w[(t+3)%4][k]);
    }
    mean/=1024.f;original/=1024.f;wide/=1024.f;lo/=192.f;hi/=832.f;
    for(int j=0;j<64;j++){
        float *q=f[j];
        for(int i=0;i<16;i++)q[i]*=.0625f;
        float a=q[1],b=q[2];
        q[1]=hf_rel(a,mean);q[2]=hf_rel(b,original);q[3]=hf_div(a,b);
        q[6]=hf_div(q[6],a);q[7]=hf_div(q[7],b);
        q[10]*=q[10];
        for(int i=8;i<=12;i++)q[i]=hf_div(q[i],a);
        q[15]=hf_rel(a,q[15]);q[16]=hf_div(mean,original);
        q[17]=hf_rel(hi,mean);q[18]=hf_rel(lo,mean);q[19]=hf_div(wide,mean);
        float *out=s->gen_hist[t%2][j];
        memcpy(out,gen_b0,16*sizeof(float));hf_add(out,q,gen_w0,20);
        for(int i=0;i<16;i++)out[i]=fmaxf(out[i],0.f);
    }
    // TEMPORAL_LAYERS
    for(int j=0;j<64;j++)for(int c=0;c<4;c++){
        float v=gen_b5[c];
        for(int i=0;i<16;i++)v+=s->gen_last[j][i]*gen_w5[16*c+i];
        s->gen_gain[j][c]=gen_limit[c]/(1.f+expf(-v));
    }
    const zz_t phases[4]={{1,0},{-1,0},{0,1},{0,-1}};
    for(int k=0;k<1024;k++){
        unsigned index=(t-STEREO_AHEAD)*1024u+k+1;
        unsigned h=index*2654435761u;h=(h^(h>>16))*2246822519u;
        zz_t ph=phases[(h^(h>>13))&3];
        zz_t y=s->prev_y[t%4][k],w=s->prev_w[t%4][k];
        float *g=s->gen_gain[k/16];
        zz_t c=s->gen_c[k],p=s->gen_t[k],r=ztimes(zmul(w,ph),s->gen_r[k]);
        y.re+=g[0]*c.re+g[1]*p.re+g[3]*r.re;
        y.im+=g[0]*c.im+g[1]*p.im+g[3]*r.im;
        // The diffuse energy head controls width as well as excitation.
        w=ztimes(w,1+1.25f*g[3]*s->gen_e[k]);
        x[k]=(zz_t){y.re-w.im,y.im+w.re};
        x[(2048-k)&2047]=(zz_t){y.re+w.im,w.re-y.im};
    }
}
