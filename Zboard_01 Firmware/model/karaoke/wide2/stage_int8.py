"""Stage the quantized model in an isolated ESP-IDF trial tree (not the normal release).
Usage: python stage_int8.py QUANT_DIRECTORY TRIAL_MAIN. Run after stage.py.
"""
from pathlib import Path
import sys, shutil
q,trial=map(Path,sys.argv[1:3])
runtime=q/'runtime'
assert (trial/'idf_component.yml').exists()
for name in ('separator.c','separator.h','stereo.inc','offsets.h'):
    shutil.copyfile(runtime/name,trial/name)
blob=(q/'w8.bin').resolve()
assert blob.stat().st_size==4385152
assert 'QUANTIZED_SIZE 4385152' in (runtime/'offsets.h').read_text()
s=(runtime/'quant.inc').read_text()
pos=s.index('static const uint8_t *packed_model;')
end=s.index('static void qconv')
s=s[:pos]+'''// Compiled directly into memory-mapped flash, without a copy into RAM.
extern const uint8_t packed_model[QUANTIZED_SIZE];
__asm__(".pushsection .rodata.karaoke_int8, \\"a\\", @progbits\\n"
        ".balign 16\\n"
        ".global packed_model\\n"
        "packed_model:\\n"
        ".incbin \\"'''+blob.as_posix()+'''\\"\\n"
        ".size packed_model, .-packed_model\\n"
        ".popsection\\n");
'''+s[end:]
(trial/'quant.inc').write_text(s)
