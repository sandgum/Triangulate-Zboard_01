# Zieve_03 · experimental instrumental reconstruction

The reference throughout is **Zieve_02 Full**. The first two networks and their settings are unchanged. Zieve_03 adds an optional small generative model to estimate detail that went missing with the lead. It cannot recover the exact original instrumental recording.

## Listening

Open **Zieve_03.html** on the local PC. Compare Zieve_02 Full, Half fill and Zieve_03 at the same playhead and level. **Added sound** plays the new output minus Zieve_02 Full. It contains the reconstructed signal, including any vocal fragments the generator recovered. The two high-pass tracks isolate detail above 4 kHz. The demo deliberately uses a synth-heavy example where the earlier screening showed a relatively large change. The “Cloud Dancer” backing by Kevin MacLeod and “Caro vibrato” performance by F9 from [VocalSet](https://zenodo.org/records/1193957) are independent recordings.

To test on Windows system audio, stop and close the previous Zboard player, launch **ZieveCompare.exe**, choose the speakers, then select **Start listening**. This separate Windows x64 AVX2 player uses the existing VB-CABLE setup. It starts in Zieve_02 Full. Half fill adds 50% of the new signal. Zieve_03 adds all of it. All choices, including Original, are delay matched and crossfade over 25 ms. Use **Stop and restore** before closing the app. Windows audio routing was left unchanged during the tests.

## Compiled results

Each cell compares Zieve_02 Full → Zieve_03.

| Set | Full-band dip | Treble dip | Vocal attenuation | Residual |
|---|---:|---:|---:|---:|
| Big 6x estimates (100) | 6.39 → 6.18 | 5.43 → 5.07 | 13.68 → 13.45 | -7.46 → -7.58 |
| Genre remixes (46) | 1.59 → 1.36 | 1.96 → 1.67 | 3.20 → 2.83 | -7.32 → -7.12 |
| Electronic (12) | 2.40 → 1.85 | 2.64 → 2.46 | 3.49 → 3.14 | -7.24 → -7.18 |
| F9 (23) | 3.09 → 2.88 | 2.88 → 2.53 | 16.44 → 16.39 | -10.14 → -10.32 |
| Studio 44.1 kHz | 2.18 → 1.82 | 3.85 → 3.46 | 6.04 → 5.67 | -9.60 → -9.38 |
| Studio 48 kHz | 2.01 → 1.66 | 2.96 → 2.58 | 5.70 → 5.33 | -9.52 → -9.28 |

Values in the table are dB. Dips are the per-track 90th percentile of backing attenuation in 8-hop windows with active vocals and accompaniment, then the median across clips. Smaller is better. Treble is 4–15 kHz. More vocal attenuation is better. The residual is karaoke minus reference backing at the same gain, divided by backing energy in the power ratio. More negative residual is better. The raw CSVs give signed surviving vocal energy. Their sign is reversed in the attenuation column above.

Full fill reduced the measured full-band dip on 171 of 171 cases and the treble dip on 171. Waveform residual improved on 97. The benefit is modest and there is a measurable cost in vocal suppression. Listen to the added signal before deciding whether the trade-off is worthwhile.

The 100 desktop comparisons use the previous Big 6x estimates. The 46 remixes share a held-out singer. The 12 electronic clips are a subset of them. The two studio tests use the same recording at different sample rates. A further 23 test mixes use a single different singer from VocalSet, including sustained vowels and vibrato. All are excluded from gradient updates. Repeated development-set comparisons informed selection, so these results do not establish universal performance.

An additional GPU simulation mixed six F9 performances with synthetic major-third harmonies, centred or widened by delaying one channel. Across the 12 examples, median harmony energy changed by +0.32 dB and lead energy by +0.09 dB relative to Zieve_02 Full. This only checks retention in constructed examples. There is no explicit classification of lead versus backing singers. The behaviour on professionally stacked vocals needs listening tests.

## What the generator does

The neural stage analyses 64 frequency bands and uses past frames to predict how to reconstruct absent energy. It learns how much of a sustained note to continue using its phase progression, how to infer missing centre content from the surviving stereo signal and how much decorrelated texture to synthesise. The texture uses a repeatable pseudo-random phase sequence shaped by the surviving stereo spectrum. All donor audio comes from Zieve_02 Full. Band features and confidence limits also use mixture power and separation masks. No dry vocal waveform is mixed back in. Any singing that survived the first two stages can still become more audible.

The neural network has 6,732 trainable parameters. It uses a 20-channel input projection, four causal temporal and frequency convolutions and four outputs. The deployed calibration drives stereo width from the texture prediction and disables the independent width output. The initial model restored some singing. A second fit increased the cost of adding voice and trained the generated variance against missing energy. The selected configuration uses the ninth checkpoint from that second run and favours reliable stereo detail or previously audible notes. Both training runs used the existing local library of 1,443 labelled excerpts. Each contributes two sampled passages, one biased toward active singing. No new recordings were downloaded.

The benchmark records the actual gains, masks and complex prediction coefficients inside the compiled C kernel. Holding those values and the excitation sequence fixed lets us measure the part attributable to each input stem. The two reconstructed outputs sum to the Windows C output within 0.28 PCM16 counts RMS on every tested clip. This check includes fixed-point input rounding. It does not prove that the inferred content matches the producer’s intent. One earlier verification attempt recomputed phase coefficients from unrounded samples and was discarded.

## Engineering status

The generator uses 26,448 bytes of folded FP32 coefficients. Windows state grew from 2,029,308 to 2,211,580 bytes. There are 417,792 additional nominal neural multiply-accumulates per hop, about 19.6 million per second at 48 kHz before complex arithmetic, normalisation and synthesis. It uses past context and adds no playback latency. Total delay is still 22,528 samples, around 469 ms at 48 kHz.

The separate **zboard_01-Zieve_03.bin** trial for ESP32-S31 is 6,261,584 bytes in an 8,323,072-byte OTA slot. It uses full fill. Chip ID, checksum, validation hash and embedded weights were checked. Nothing was flashed. Sustained real-time performance, the 21.33 ms hop deadline, memory bandwidth, coexistence with Bluetooth and listening on hardware remain unverified. The desktop transition test passed at 44.1 and 48 kHz. The original Windows player, firmware and GitHub releases remain separate.

## Rebuilding

The research ZIP contains the selected checkpoint, exported player source, runtime, calibration tables and local scripts. From the player directory use `build.cmd ZieveCompare` with the Visual Studio 2022 x64 tools. stage_int8.py can stage the player runtime in a copy of the existing ESP-IDF trial tree. **w8.bin is only the Wide 2 parameter payload. Never flash it as firmware.**

For training, the scripts expect the existing local highs, teacher2, library and karaoke directories alongside this experiment, plus the stems cache. The teacher, song library and raw test clips are excluded. Run prepare.py with the stems cache path, then `learn.py restore 2 10`, `learn.py guard 5 9`, calibrate.py with the stems cache and checkpoint names, and tune.py with the stems cache. Export with `stage_fill.py release guard9 1 1 0 0.4`. Run check_fill.py with the stems cache after building the player. Use a fresh build directory after changing the C source so the traced library is rebuilt.
