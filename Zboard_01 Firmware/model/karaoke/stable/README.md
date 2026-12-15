# Steady karaoke and the Wide INT8 comparison

Open **ZboardLive.exe**, select the speakers and press **Start listening**. The Windows player uses the existing VB-CABLE route. Choose **Steady** for fewer dips, **Balanced** for the previous sound or **Strong** for heavier vocal suppression. **Original** shares the same delay so you can switch without jumping in the song. **Stop and restore** returns to the previous output. See the [routing guide](../../../live/README.md).

The two HTML listening tests include **Wide INT8**, which is a separate experiment. Each page has the original, the target instrumental, three compiled renders and their respective subtraction remainders. They share a common playback gain and position. A quieter remainder means a closer match to the target. Missing instruments also contribute to the remainder. These short demos are examples, not a selection of wins. Steady has more residual error on both demo passages than Balanced.

## What changed

The stereo separator and the earlier centre estimator are frozen. A small network learns how to adjust their output using both estimates, local mid and side energy, the current mix and recent mask history. The 16 → 12 → 2 network adds 230 parameters. Its per-bin gains are capped at 1.24. It introduces no extra audio delay. The 20 future hops plus the FFT still give 469 ms at 48 kHz, before player buffering.

The calibration pass took one 80-hop passage per song from all 1,394 previously accepted training pairs. The training loss includes the stereo waveform remainder, backing distortion, a one-sided penalty for missing backing, a penalty for sudden gain changes and a per-window penalty for extra vocal leakage relative to Balanced. The selected run was level. See [research notes](../research.md) for the papers that informed the tests, including shadow filtering. The baseline 1,394-track [credits](../../final-1394/credits.json) still apply.

## Measuring dips

The decisions a separator makes on a mixed signal can differ from those it makes on the instrumental alone. The evaluator therefore freezes the masks inferred from each mix. It applies those same masks to the reference backing and vocal stems separately. This exposes the backing that survives during singing without the remaining voice artificially filling a dip. Adding both contributions reconstructs the processed mix before playback clipping.

[comparison.csv](comparison.csv) reports medians across tracks. Each track uses overlapping 8,192-sample windows with 2,048-sample strides, about 186 ms and 46 ms at 44.1 kHz. Include windows where the backing has over 5% of its track mean power, the vocal has over 10% of its own mean and the vocal has over 2% of the backing power.

- **Deep dips** are the percentage of those windows where backing power drops by more than 3 dB relative to the same reference passage. This is a fraction of singing windows, not the number of songs or independent events.
- **Backing loss** is the 90th percentile of backing attenuation in those windows. Smaller is better.
- **Sudden drop** is the 90th percentile of the positive change in attenuation versus 8,192 samples earlier when the earlier backing was also active. This subtracts natural changes in the reference.
- **Surviving vocal** is the full-track power ratio of masked vocals to the input vocal stem. More negative is better.
- **Compiled residual** is the measured stereo karaoke output minus the target backing, normalised by the target backing energy. More negative is better. No output gain fitting is used.

The 100 desktop-reference clips use HTDemucs estimates. They were reused for model selection. The 46 genre mixes all use one held-out singer. The 12 electronic examples are a subset. The last two cases are one true-stem remix at two sample rates. The results are development comparisons. In the genre tests, Steady preserves backing better but lets through more singing. Try Balanced there. No new songs were downloaded.

## Firmware

Both optional images target the ESP32-S31 with 16 MB flash and the existing two 0x7f0000 OTA slots. Both retain version 0.2.0. Neither was flashed or timed on a board. The checksum and image hash verified for each. The standard firmware remains unchanged.

- **zboard_01-steady.bin** is the 3,107,200-byte Steady experiment. This is the first candidate for checking backing retention.
- **zboard_01-int8.bin** is the 6,196,096-byte Wide INT8 experiment. Its 4,334,840-parameter stereo network uses 4,385,152 bytes of packed weights and metadata, verified byte-for-byte in the firmware. The combined separator needs 1,971,868 bytes of state and roughly 710 million neural multiply-accumulates per second at 48 kHz. The older centre path still uses floating point. Measure the maximum time per 1,024-sample hop against 21.33 ms at 48 kHz under Bluetooth load. Do not infer real-time operation from the file size.
- The separate quantization archive contains the full-precision checkpoint, INT8 and INT4 data, runtime and raw scores. Its w8.bin and w4.bin are weights only. Never flash them as firmware. The direct HTDemucs rounding tests on ten development clips found that only binary weights fit the OTA budget, and separation quality collapsed.

## Reproduction notes

The player is built from live/build.ps1. The optional board build adds the following options to an ESP-IDF build in a separate build directory.

```sh
idf.py -B build-steady -DZBOARD_DELAYED_WEIGHTS=/absolute/path/to/model/final-1394/full_mix_refined.h -DZBOARD_KARAOKE_WEIGHTS=/absolute/path/to/model/karaoke/karaoke_weights.h -DZBOARD_STEADY_WEIGHTS=/absolute/path/to/model/karaoke/stable/restore_weights.h build
```

For Wide INT8 use stage_int8.py QUANT_DIRECTORY TRIAL_MAIN in an isolated copy of the prior stereo project. It stages the quantized runtime from the quantization archive in the trial main directory. It embeds w8.bin into flash read-only data. Compile with the prior stereo build options and omit ZBOARD_STEADY_WEIGHTS. Use the selected weights and matching offsets together.

Run Python from the earlier karaoke scratch directory with the scripts in stable/. Use the previous DATA, LIB and QUANT_DIRECTORY locations and the same CUDA environment. The earlier 46 stress pairs and score.py must be available. The feature archives and recordings are excluded from the release. MSVC x64 C builds use /O2 /MT /fp:fast /arch:AVX2 /std:c11 /LD with STEM_DELAYED, STEM_REFINED and STEM_KARAOKE defined. Build the frozen baseline with extract.c to create stable/extract.dll. Build the Steady version with STEM_STEADY and extract_steady.c as stable/testsrc/check.dll. Build the Wide runtime with extract.c as stable/wide_check/check.dll.

```sh
python stable/cache.py DATA
python stable/calibration.py LIB
python stable/steady.py 1394 4500 level even safe
python stable/transfer.py stable/level.pt stable/restore_weights.h
python stable/duck.py DATA guard level even safe
python stable/check_steady.py DATA
python stable/check_transfer.py DATA QUANT_DIRECTORY
python stable/comparison.py QUANT_DIRECTORY
```

The report uses balanced.csv, strong.csv and steady.csv from the independent compiled waveform runs plus QUANT_DIRECTORY/c_scores.csv. Earlier sweep candidates were trained with other penalties. Their logs and development results are provided for comparison.
