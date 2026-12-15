"""Create an isolated Zboard app build, never edit the source firmware."""
from pathlib import Path
import shutil,sys
src=Path(sys.argv[1])
app=Path('full')
dest=app/'main'
dest.mkdir(parents=True,exist_ok=True)
for f in ['CMakeLists.txt','partitions.csv','sdkconfig.defaults']:
    shutil.copy(src/f,app)
for f in src.joinpath('main').iterdir():
    if f.is_file(): shutil.copy(f,dest)
for f in ['dsp.c','separator.h','separator.c','quant.inc','offsets.h','stereo.inc','zvec.h','zvec.S','vector.inc','w8v.bin','delayed_weights.h']:
    shutil.copy(Path('main')/f,dest)
p=dest/'CMakeLists.txt'
s=p.read_text().split('# Opt in')[0]
assert 'separator.c' in s and 'app_update' in s
s=s.replace('"separator.c"','"separator.c" "zvec.S" EMBED_FILES "w8v.bin"').replace('app_update','esp_wifi app_update')
p.write_text(s+'''target_compile_definitions(${COMPONENT_LIB} PUBLIC STEM_DELAYED STEM_REFINED STEM_KARAOKE)
if(ZIEVE_RADIO_PROBE)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE ZIEVE_RADIO_PROBE)
endif()
''')
# Drop the timing counters used only by the diagnostic image.
p=dest/'stereo.inc'
s=p.read_text()
if 'unsigned zcenter,zwide,zhigh;' in s:
    s=s[:s.index('unsigned zcenter,zwide,zhigh;')]+s[s.index('static void frame(separator_t *s)'):]
    p.write_text(''.join(line for line in s.splitlines(True) if 'ticks()' not in line))
p=dest/'audio.c'
s=p.read_text()
assert 'out.dma_desc_num=4;' in s and 'in.dma_desc_num=3;' in s
s=s.replace('out.dma_desc_num=4;', '''// Buffer one full model hop. Seven descriptors remain during the 128-frame transfer.
    out.dma_desc_num=8;''').replace('in.dma_desc_num=3;', 'in.dma_desc_num=8;')
orig='dsp = heap_caps_calloc(1,sizeof *dsp,MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);'
assert orig in s
assert 'pcm = xStreamBufferCreate(32768,1);' in s
s=s.replace('#include "freertos/stream_buffer.h"', '#include "freertos/stream_buffer.h"\n#include "freertos/idf_additions.h"')
s=s.replace('pcm = xStreamBufferCreate(32768,1);','''// FreeRTOS static stream buffers keep one byte unused.
    pcm = xStreamBufferCreateWithCaps(32768+1,1,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    ESP_ERROR_CHECK(pcm ? ESP_OK : ESP_ERR_NO_MEM);''')
p.write_text(s.replace(orig,'''ESP_ERROR_CHECK(zieve_prepare() ? ESP_OK : ESP_ERR_NO_MEM);
    dsp = heap_caps_aligned_alloc(64,sizeof *dsp,MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (dsp) memset(dsp,0,sizeof *dsp);'''))
p=dest/'main.c'
s=p.read_text()
assert '    classic_init();' in s
s=s.replace('void app_main(void)', '''#include "esp_heap_caps.h"
#ifdef ZIEVE_RADIO_PROBE
#include "esp_wifi.h"
#include "esp_netif.h"
#include "esp_event.h"
#endif
void zieve_snapshot(const char *tag){
    unsigned cap=MALLOC_CAP_8BIT|MALLOC_CAP_INTERNAL;
    printf("ZAPP %s internal=%u dma=%u external=%u largest=%u\\n",tag,
        (unsigned)heap_caps_get_free_size(cap),
        (unsigned)heap_caps_get_free_size(MALLOC_CAP_DMA|MALLOC_CAP_INTERNAL),
        (unsigned)heap_caps_get_free_size(MALLOC_CAP_SPIRAM),
        (unsigned)heap_caps_get_largest_free_block(cap));
}
void app_main(void)''')
s=s.replace('    audio_init();','    snapshot("start");\n    audio_init();\n    snapshot("audio");')
s=s.replace('    classic_init();','''#ifdef ZIEVE_RADIO_PROBE
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    snapshot("network");
    wifi_init_config_t cfg=WIFI_INIT_CONFIG_DEFAULT();
    // Diagnostic coexistence budget. Keep internal heap for BT and audio DMA.
    cfg.dynamic_rx_buf_num=8;
    cfg.dynamic_tx_buf_num=8;
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    snapshot("wifi_init");
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());
    snapshot("wifi_started");
#endif
    classic_init();
    snapshot("classic");''').replace('    ble_init();','    ble_init();\n    snapshot("ble");')
p.write_text(s.replace('    snapshot("','    zieve_snapshot("'))
p=dest/'classic.c'
s=p.read_text()
init='    ESP_ERROR_CHECK(esp_bt_controller_init(&cfg));'
assert s.count(init)==1
s=s.replace('void classic_init(void)', '''extern void zieve_snapshot(const char *);
void classic_init(void)''')
p.write_text(s.replace(init,init+'\n    zieve_snapshot("bt_controller");'))
