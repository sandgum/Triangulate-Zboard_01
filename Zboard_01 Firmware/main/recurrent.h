// Included by separator.c only for the experimental full-spectrum model.
// Large matrices use symmetric per-output INT8 weights and per-vector inputs.
// Keep hidden state, nonlinearities and the 145-parameter local head in float.
#ifdef GRU_INT8
typedef int8_t coeff_t;
#else
typedef float coeff_t;
#endif

static inline void dense(separator_t *s, const float *x, int n, float *y,
                         int m, const coeff_t *w, const float *bias, const float *scale)
{
#ifdef GRU_INT8
    float peak = 1e-8f;
    for (int j=0; j<n; ++j) peak = fmaxf(peak,fabsf(x[j]));
    float factor = 127.f / peak;
    for (int j=0; j<n; ++j) s->quantized[j] = (int8_t)lrintf(x[j]*factor);
    float unit = peak / 127.f;
#else
    (void)s;
    (void)scale;
#endif
    for (int i=0; i<m; ++i, w+=n) {
#ifdef GRU_INT8
        // At most 576 products, well within a signed 32-bit accumulator.
        int32_t sum = 0;
        for (int j=0; j<n; ++j) sum += s->quantized[j]*w[j];
        y[i] = bias[i]+(float)sum*unit*scale[i];
#else
        float sum = 0;
        for (int j=0; j<n; ++j) sum += x[j]*w[j];
        y[i] = bias[i]+sum;
#endif
    }
}

static inline float logistic(float x)
{
    return 1.f/(1.f+expf(-fmaxf(-18.f,fminf(18.f,x))));
}

static void recurrent_step(separator_t *s)
{
    float *a = s->gates[0], *b = s->gates[1];
    dense(s,s->spectral,576,s->encoded,128,enc_w,enc_b,enc_scale);
    for (int i=0; i<128; ++i) s->encoded[i] = fmaxf(s->encoded[i],0);
    dense(s,s->encoded,128,a,384,in_w,in_b,in_scale);
    dense(s,s->hidden,128,b,384,rec_w,rec_b,rec_scale);
    // PyTorch GRU order is reset, update, candidate. Reset follows the affine.
    for (int i=0; i<128; ++i) {
        float reset = logistic(a[i]+b[i]);
        float keep = logistic(a[128+i]+b[128+i]);
        float next = tanhf(a[256+i]+reset*b[256+i]);
        s->hidden[i] = next+keep*(s->hidden[i]-next);
    }
    dense(s,s->hidden,128,s->context,768,ctx_w,ctx_b,ctx_scale);
}

static float predict_recurrent(const float *x)
{
    float y = out_b[0];
    for (int i=0; i<8; ++i) {
        float h = head_b[i];
        for (int j=0; j<16; ++j) h += head_w[i*16+j]*x[j];
        y += fmaxf(h,0)*out_w[i];
    }
    return logistic(y);
}
