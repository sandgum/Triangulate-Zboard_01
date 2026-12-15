// Causal high-frequency residual model. Operates on the masks before overlap-add.
// Each group covers 24 FFT bins. 19 stored rows cover the four dilations.
static inline float hf_rel(float a,float b){
    return fminf(2.f,fmaxf(-2.f,.125f*log2f((a+1.e-8f)/(b+1.e-8f))));
}
static inline float hf_div(float a,float b){return a/(b+1.e-8f);}
static void hf_add(float *out,const float *input,const float *matrix,int count){
    for(int j=0;j<count;j++){
        float v=input[j];
        for(int i=0;i<16;i++)out[i]+=v*matrix[j*16+i];
    }
}
static void hf_step(separator_t *s,unsigned t,complex_pair_t *x){
    float sum=0.f,hs=0.f,hm=0.f,ha=0.f,lo=0.f,lv=0.f,lf=0.f,lp=0.f;
    complex_pair_t *ahead=s->spectra[(t+4)%STEREO_AHEAD];
    float *p0=s->anchor[(t+1)%ALIGN_ROWS],*p2=s->anchor[(t+3)%ALIGN_ROWS];
    float *p4=s->anchor[(t+5)%ALIGN_ROWS],*p6=s->anchor[(t+7)%ALIGN_ROWS];
    float (*f)[20]=s->hf_input;
    memset(f,0,sizeof(s->hf_input));
    for(int k=0;k<1024;k++){
        complex_pair_t a=x[k],b=x[(FFT_N-k)&(FFT_N-1)];
        float mr=.5f*(a.re+b.re),mi=.5f*(a.im-b.im);
        float sr=.5f*(a.im+b.im),si=.5f*(b.re-a.re);
        float m=mr*mr+mi*mi,d=sr*sr+si*si,z=m+d;
        float mid=s->hf_mid[k],side=s->hf_side[k];
        sum+=z;
        if(k<160){
            if(k>=12){
                lo+=z;lv+=m*(1.f-mid)*(1.f-mid);
                complex_pair_t af=ahead[k],bf=ahead[FFT_N-k];
                float r=.5f*(af.re+bf.re),i=.5f*(af.im-bf.im);
                lf+=(r*r+i*i)*(1.f-p4[k])*(1.f-p4[k]);
                lp+=.5f*(af.re*af.re+af.im*af.im+bf.re*bf.re+bf.im*bf.im);
            }
            continue;
        }
        float after=m*mid*mid+d*side*side;
        hs+=z;hm+=m;ha+=after;
        float *u=f[(k-160)/24];
        u[1]+=z;u[2]+=m;u[3]+=mr*sr+mi*si;u[4]+=sqrtf(z);
        u[5]+=m*mid;u[6]+=d*side;u[7]+=mid;u[8]+=side;
        u[9]+=p0[k];u[10]+=p2[k];u[11]+=p6[k];u[12]+=after;u[13]+=d;
    }
    sum/=1024.f;hs/=864.f;
    float voice=hf_div(lv/148.f,lo/148.f),future=hf_div(lf/148.f,lp/148.f);
    float center=hf_div(hm/864.f,hs),retained=hf_div(ha/864.f,hs),ratio=hf_rel(hs,sum);
    for(int j=0;j<36;j++){
        float *u=f[j];
        for(int i=1;i<=13;i++)u[i]/=24.f;
        float z=u[1],m=u[2],d=u[13],after=u[12];
        u[0]=(171.5f+j*24)*s->rate/(2048.f*12000.f);
        u[1]=hf_rel(z,sum);u[2]=hf_div(m,z);u[3]=hf_div(u[3],z);
        u[4]=hf_div(u[4]*u[4],z);u[5]=hf_div(u[5],m);u[6]=hf_div(u[6],d);
        u[12]=hf_rel(after,sum);u[13]=hf_div(after,z);
        u[14]=voice;u[15]=future;u[16]=center;u[17]=retained;u[18]=ratio;u[19]=hf_rel(z,hs);
        float *out=s->hf_hist[t%2][j];
        memcpy(out,hf_b0,16*sizeof(float));hf_add(out,u,hf_w0,20);
        for(int i=0;i<16;i++)out[i]=fmaxf(out[i],0.f);
    }
    int base=0;
    const float *weights[4]={hf_w1,hf_w2,hf_w3,hf_w4};
    const float *bias[4]={hf_b1,hf_b2,hf_b3,hf_b4};
    for(int l=0;l<4;l++){
        unsigned n=1u+(1u<<l);
        float (*now)[16]=s->hf_hist[base+t%n],(*prev)[16]=s->hf_hist[base+(t+1)%n];
        base+=n;
        float (*next)[16]=(l==3)?s->hf_last:s->hf_hist[base+t%(2*n-1)];
        for(int j=0;j<36;j++){
            float *out=next[j];
            for(int i=0;i<16;i++)out[i]=now[j][i]+bias[l][i];
            for(int df=-1;df<=1;df++)if(j+df>=0&&j+df<36){
                hf_add(out,prev[j+df],weights[l]+(df+1)*256,16);
                hf_add(out,now[j+df],weights[l]+(df+4)*256,16);
            }
            for(int i=0;i<16;i++)out[i]=fmaxf(0.f,out[i]);
        }
    }
    for(int j=0;j<36;j++)for(int c=0;c<2;c++){
        float v=hf_b5[c];
        for(int i=0;i<16;i++)v+=s->hf_last[j][i]*hf_w5[16*c+i];
        float probability=1.f/(1.f+expf(-v));
        s->hf_cut[j][c]=HF_SCALE*powf(probability,HF_POWER);
    }
}
