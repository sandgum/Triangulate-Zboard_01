import sys
base=sys.argv[1]
def patch(f,subs):
    p=base+f; t=open(p).read()
    for a,b,*n in subs:
        n=n[0] if n else 1
        assert t.count(a)==n,(f,t.count(a),a[:90]); t=t.replace(a,b)
    open(p,'w').write(t)
patch('/main/dsp.h',[
("""    float bass; // dB added to the deepest bass, less and less up to about 500 Hz
""","""    float bass; // dB added to the deepest bass, less and less up to about 500 Hz
    int low_cut; // Hz. What is under it doesn't reach the speakers. 0 is off
"""),
("""    float open[2]; // each speaker's gain""","""    svf_t cut[2][2]; // the low-cut: two filters in a row for each side
    float cut_g; // where it is now, on its way to where the mix wants it. 0 is off
    float open[2]; // each speaker's gain"""),
])
patch('/main/dsp.c',[
("""static float share(const mix_t *mix, int side)
""","""static float tune(float hz, int rate) { return tanf(.5f*TAU*hz/rate); }

static float share(const mix_t *mix, int side)
"""),
("""        for (int b = 0; b < mix->correction.n; b++) power *= peak_power(mix->correction.peak[b],x,mix->rate);
""","""        for (int b = 0; b < mix->correction.n; b++) power *= peak_power(mix->correction.peak[b],x,mix->rate);
        if (mix->low_cut) {
            float r = x/tune(mix->low_cut,mix->rate);
            r *= r; r *= r; r *= r;
            power *= r/(1+r);
        }
"""),
("""// Bass on top of the music: y = x""","""// A fourth-order Butterworth high-pass, 24 dB an octave: two state-variable filters, as in the crossover. It glides to
// where it should be, up from 5 Hz when it comes on and back down before it goes, so it can move while music plays.
static void cut(dsp_t *d, float *data, int frames)
{
    const int hz = d->mix.low_cut, rate = d->mix.rate;
    const float want = tune(hz ? hz : 5,rate);
    if (!d->cut_g) {
        if (!hz) return;
        d->cut_g = tune(5,rate);
    }
    bool last = !hz && d->cut_g < 1.01f*want;
    d->cut_g += .1f*(want-d->cut_g);
    const float g = d->cut_g, k[2] = {1.84775907f,.76536686f}; // 1/Q of each
    for (int side = 0; side < 2; side++) for (int i = 0; i < frames; i++) {
        float in = data[2*i+side], x = in;
        for (int pass = 0; pass < 2; pass++) {
            svf_t *s = &d->cut[side][pass];
            float high = (x - (g+k[pass])*s->band - s->low) / (1 + g*(g+k[pass]));
            float band = g*high + s->band, low = g*band + s->low;
            s->band = g*high + band;
            s->low = g*band + low;
            x = high;
        }
        data[2*i+side] = last ? x + (in-x)*(i+1)/frames : x; // the last block fades over to the music itself
    }
    if (last) {
        d->cut_g = 0;
        memset(d->cut,0,sizeof d->cut);
    }
}

// Bass on top of the music: y = x"""),
("""    for (int i = 0; i < 2*frames; i++) data[i] *= d->gain;
""","""    cut(d,data,frames);
    for (int i = 0; i < 2*frames; i++) data[i] *= d->gain;
"""),
])
patch('/main/main.c',[
("""#include "nvs_flash.h"
""","""#include "nvs_flash.h"
#include "speaker.h"
"""),
("""static uint8_t bass = 50;   // how much the bass comes up as the volume goes down
""","""static uint8_t bass = 50;   // how much the bass comes up as the volume goes down
static uint8_t guard = 1;   // whether the bass protection is on
static const uint8_t guard_table[] = BASS_GUARD; // its low-cut in Hz, at full output and every 3 dB under it
"""),
("""static void apply(void)
{
""","""// The bass protection: the louder it plays, the higher the low-cut, so that the cones never have to go further than they
// can. A boost in the EQ or the bass counts as well.
static int guard_hz(const mix_t *mix)
{
    int top = mix->output == TWO_WAY ? mix->driver[0] : driver_top(mix->driver,mix->output,mix->speaker);
    int level = driver_level(volume_level(volume),top);
    level += mix->measure ? -24 : (int)ceilf(2*dsp_boost(mix)); // the sweep is 12 dB under full scale
    int step = level >= TOP ? 0 : (TOP-level)/6;
    return guard && step < (int)sizeof guard_table ? guard_table[step] : 0;
}

static void apply(void)
{
"""),
("""    else if (!measuring && settings.enabled) mix.correction = settings.room;
""","""    else if (!measuring && settings.enabled) mix.correction = settings.room;
    mix.low_cut = guard_hz(&mix);
"""),
("""    if (input != LINE && audio_line_present() && on) {
        cJSON *level""","""    if (guard_table[0]) {
        cJSON *protect=cJSON_CreateObject();
        cJSON_AddItemToArray(controls,protect);
        cJSON_AddStringToObject(protect,"id","guard");
        cJSON_AddStringToObject(protect,"type","toggle");
        cJSON_AddStringToObject(protect,"name","Bass protection");
        cJSON_AddBoolToObject(protect,"value",guard);
    }
    if (input != LINE && audio_line_present() && on) {
        cJSON *level"""),
("""    keep("tone1",tone,sizeof tone);
""","""    keep("tone1",tone,sizeof tone);
    keep("guard1",&guard,sizeof guard);
"""),
("""    bool stereo = gpio_get_level(STEREO_SEL);
    size = sizeof layout;
""","""    if (nvs_get_blob(nvs,"guard1",&guard,&(size_t){sizeof guard}) != ESP_OK || guard > 1) guard = 1;
    bool stereo = gpio_get_level(STEREO_SEL);
    size = sizeof layout;
"""),
("""        drivers.set[i].db[side] = driver_db(drivers.set[i].db[side]);
}
""","""        drivers.set[i].db[side] = driver_db(drivers.set[i].db[side]);
}

// The first time that this firmware runs, it brings the settings that were worked out for the speaker. After that they
// are the user's. Another SPEAKER_ID, for another speaker or for better values, brings them once more.
static void tune_speaker(void)
{
    if (!SPEAKER_ID[0]) return; // no speaker in mind: the settings stay as they are
    char last[24] = "";
    size_t size = sizeof last;
    if (nvs_get_str(nvs,"tuned1",last,&size) == ESP_OK && !strcmp(last,SPEAKER_ID)) return;
    const int tone[5] = SPEAKER_EQ, levels[2] = SPEAKER_LEVELS;
    memcpy(eq,tone,sizeof eq);
    for (int i=0; i<DRIVER_SETS; i++)
        drivers.set[i] = (drivers_t){.db={driver_db(levels[0]),driver_db(levels[1])},.used=1};
    output = SPEAKER_OUTPUT;
    speaker = 0;
    guard = 1;
    wiring.two_way = output == TWO_WAY;
    wiring.crossover = SPEAKER_CROSSOVER;
    save_wiring();
    save_sound();
    save_drivers();
    if (nvs_set_u8(nvs,"speaker1",speaker) != ESP_OK || nvs_set_str(nvs,"tuned1",SPEAKER_ID) != ESP_OK || nvs_commit(nvs) != ESP_OK)
        ESP_LOGE("settings","NVS write failed");
}
"""),
("""        } else if (!strcmp(id,"vocals") && cJSON_IsBool(v)) {
""","""        } else if (!strcmp(id,"guard") && cJSON_IsBool(v)) {
            guard=cJSON_IsTrue(v);
            change_sound();
        } else if (!strcmp(id,"vocals") && cJSON_IsBool(v)) {
"""),
("""    remember_drivers();
    audio_init();
""","""    remember_drivers();
    tune_speaker();
    audio_init();
"""),
])
patch('/tests/core.c',[
("""static void deep_bass(void)
{""","""static void low_cut(void)
{
    // 24 dB an octave under it, 3 dB at it, and nothing well above it, at either rate.
    mix_t mix = {.rate=48000,.active=true,.low_cut=45};
    for (int k=0; k<2; k++, mix.rate=44100) {
        assert(fabsf(lift(&mix,22.5f,6,1,NULL)+24.1f) < .3f && fabsf(lift(&mix,45,12,1,NULL)+3) < .1f);
        assert(fabsf(lift(&mix,90,12,1,NULL)) < .05f && fabsf(lift(&mix,1000,12,1,NULL)) < .02f);
    }
    // A boost under it needs no room.
    mix = (mix_t){.rate=48000,.active=true,.eq={12},.low_cut=120};
    mix_t open = mix;
    open.low_cut = 0;
    assert(dsp_boost(&mix) < dsp_boost(&open)-3 && fabsf(lift(&mix,120,20,1,NULL)-lift(&open,120,20,1,NULL)+3) < .1f);

    // It comes, moves and goes at a bass tone's peaks without a click, and off is the music itself.
    static dsp_t d;
    mix = (mix_t){.rate=48000,.active=true};
    dsp_setup(&d,&mix);
    int before = 0, worst = 0;
    for (int i=0; i<96000; i+=100) {
        int16_t x[200], in[200];
        int hz = i < 24300 || i >= 72300 ? 0 : i < 48300 ? 60 : 30;
        if (hz != mix.low_cut) {
            mix.low_cut = hz;
            dsp_update(&d,&mix);
        }
        for (int j=0; j<100; j++) x[2*j] = x[2*j+1] = (int16_t)lroundf(12000*sinf(6.2831853f*fmodf(40.f*(i+j)/48000,1)));
        memcpy(in,x,sizeof x);
        dsp_process(&d,x,NULL,100);
        for (int j=0; j<100; j++) {
            if ((i || j) && abs(x[2*j]-before) > worst) worst = abs(x[2*j]-before);
            before = x[2*j];
        }
        if (i < 24300 || i > 90000) assert(!memcmp(in,x,sizeof x));
    }
    assert(worst < 100); // the tone alone moves by 63
}

static void deep_bass(void)
{"""),
("""    deep_bass();
    crossover();""","""    deep_bass();
    low_cut();
    crossover();"""),
])
# Room for custom controls: the official 1024 bytes are nearly full. The app takes lines of up to 4096.
patch('/main/main.c',[('char json[1024], patch[128], full[1024];','char json[2048], patch[128], full[2048];')])
patch('/main/ble.c',[('static char latest[1024] = "{}\\n", snapshot[1024];','static char latest[2048] = "{}\\n", snapshot[2048];')])
