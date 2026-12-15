# Wide 2 INT8 for Zboard 01

## Listening

Start with **Remix.html** to compare the sound against a known instrumental. **Teacher.html** compares the desktop models on a training excerpt where they disagree. Both pages are local, preserve the playhead and use a common gain across versions. The difference tracks subtract the reference at unity gain. Missing music and remaining vocals both contribute.

**ZboardCompare.exe** is a separate 64-bit Windows build of Zboard Live for comparing Original, Wide INT8 and Wide 2 INT8. Stop and close the existing player first. Select the speakers and click **Start listening**. Both models process the same input continuously. Switching crossfades over 25 ms, including when returning to Original. Use **Stop and restore** before quitting. This build uses the existing VB-CABLE setup and the same single-instance lock as the other player. The previous player and its settings remain separate. No live audio route was changed during verification.

## Measured on the Windows C kernels

| Material | Model | Vocal attenuation | Treble dip | Sudden dip | Over 3 dB | Residual | Treble vocal attenuation |
|---|---|---:|---:|---:|---:|---:|---:|
| 100 teacher estimates | Wide | 13.00 | 9.71 | 3.28 | 66.6% | -7.70 | 11.42 |
| 100 teacher estimates | Wide 2 | 13.45 | 3.88 | 1.30 | 21.4% | -7.43 | 6.80 |
| 46 genre remixes | Wide | 1.92 | 2.94 | 1.13 | 9.0% | -6.24 | 1.98 |
| 46 genre remixes | Wide 2 | 3.07 | 1.65 | 0.59 | 0.3% | -7.21 | 1.63 |
| 12 electronic remixes | Wide | 1.99 | 3.88 | 1.48 | 21.6% | -6.24 | 2.05 |
| 12 electronic remixes | Wide 2 | 3.40 | 2.06 | 0.72 | 1.9% | -7.14 | 1.74 |
| Studio 44.1 kHz | Wide | 3.52 | 5.01 | 1.47 | 24.2% | -8.12 | 4.33 |
| Studio 44.1 kHz | Wide 2 | 5.66 | 2.97 | 0.94 | 9.8% | -9.39 | 3.59 |
| Studio 48 kHz | Wide | 3.14 | 4.90 | 1.09 | 24.6% | -7.86 | 2.90 |
| Studio 48 kHz | Wide 2 | 5.45 | 2.41 | 0.65 | 4.8% | -9.36 | 3.43 |

All figures except percentages are dB. Vocal attenuation is positive here, so higher is better. Dips are losses of backing energy, so smaller is better. More negative residual means a closer waveform match. The detailed CSVs use signed surviving vocal energy in the voice and voice_high columns.

For each mixture, instrumented C records both retention masks from the actual compiled signal path. Apply those same masks to the backing and vocal references independently and reconstruct the stereo output. Check that their sum matches the C output within two PCM16 counts RMS. This isolates lost music even while the singer is louder than the backing. The residual is the total karaoke output minus the unscaled reference backing, divided by backing energy in the power ratio.

Treble means 4–15 kHz. Measure backing loss in 8-hop windows every 2 hops while both sources are present. A dip is the 90th percentile of those losses within a track. A sudden dip is the 90th percentile of positive increases in loss relative to 8 hops earlier, about 186 ms at 44.1 kHz. Over 3 dB is the share of eligible windows with losses over 3 dB. Report medians across tracks. Suppression is a whole-track energy measure. These measures do not establish intelligibility or preference.

The first 100 mixtures use fresh estimates from the large teacher. The 46 genre remixes use known accompaniment and a shared held-out singer, including the 12 electronic remixes. The final two rows use a single held-out studio song at two rates with the same singer. These are development data. They were excluded from gradient updates, but multiple configurations were compared. The tests provide limited evidence about unfamiliar singers. No automatic metric can reliably identify which processed samples the producer intended to keep.

## Training and trade-offs

All 1,443 stored training excerpts were relabelled, 1,394 accepted tracks including 504 electronic, 38 pilot tracks and 11 earlier tracks. The total was 86,910 seconds. Reconstruct stereo PCM by adding the previous float16 stems, then subtract the new vocal estimate for the backing. No further songs were downloaded. Here Lies and Under My Skin were excluded from training. Supplemental studio remixes use Action, Ronin and Set Me Free from [OnAir Music v4](https://github.com/sevagh/OnAir-Music-Dataset).

The new teacher is [pcunwa Mel-Band RoFormer Big beta 6x](https://huggingface.co/pcunwa/Mel-Band-Roformer-big/tree/1508d1ed7c54cb0017b2cbfaabdaf3ca87d2cf74), with 427,044,996 checkpoint values versus 41,984,456 for HTDemucs. The local implementation in teacher.py uses 12-second windows with 50% overlap. Compare the [architecture reference](https://github.com/ZFTurbo/Music-Source-Separation-Training/blob/main/models/bs_roformer/mel_band_roformer.py). The checkpoint SHA-256 is e16d702f4e20f13d60b293541c1dea75cb4414a5846b36780e28ef70352a4e5c. The teacher weights and training library remain outside the release. Review the underlying dataset and checkpoint terms before redistribution or commercial use.

The previous Wide checkpoint provided the starting weights. The legacy centre path is still present. The new training loss compares output waveforms, penalises surviving vocals and backing damage, and measures loss and changes in backing gain separately in 4–8 and 8–15 kHz bands. The two extra loss weights for vocals and treble are 0.20 and 0.165. Each pass tiles every stored recording with overlapping context and appends extra augmented examples. Sample rates alternate between 44.1 and 48 kHz. All four checkpoints were quantized, after 17,710 total scheduled updates plus the initial warm-up.

The release uses pass 3 with profile **shape34**. The highest composite score favoured shape01. I selected shape34 to retain more suppression of high-frequency vocals and limit broadband backing dips on the desktop comparisons. This gives up some extra treble preservation. The student fraction moves from 53% to 86% across 3–5 kHz. A curved mask reduces the contribution of bins the networks strongly classify as vocals. Both the retraining and the new mask blend affect the result. The previous Wide weights used the original blend for all baseline comparisons.

In audit.csv an active second has estimated vocal power over 7.5% of mix power and a quiet second has under 0.25%. Both require mix power above 2% of that track's mean. Of the electronic excerpts, 879 seconds were active under HTDemucs and quiet under Big 6x. The opposite happened for 89 seconds. This measures differing labels and does not assign correctness.

## Deployment

The firmware image **zboard_01-wide2.bin** was linked for ESP32-S31 in the isolated trial tree. It is 6,196,800 bytes in an 8,323,072-byte app partition, including one copy of the 4,385,152-byte INT8 payload. Its checksum and validation hash passed. **w8.bin is a weights file only. Never flash it as an app.** The firmware remains experimental. No board was flashed or timed. The combined neural work is about 710 million MAC/s at 48 kHz before FFTs, nonlinearities and memory traffic. Confirm the 21.33 ms hop deadline and PSRAM use on hardware with Bluetooth active before deployment.

Rebuild the standalone player from the player folder with `build.cmd ZboardCompare` in an x64 Visual Studio 2022 toolchain. The runtime folder holds the selected C source and wide holds the previous model. Windows switching was checked against independent renders at 44.1 and 48 kHz, including fades. The live device route was left alone.

## Local experiment

The research scripts use the existing local work directory and the zb01-stems cache. They depend on the frozen library, original Wide and legacy centre files, cached reference masks, trusted studio stems, and a GPU-enabled PyTorch installation. The scripts and provenance tables are included for inspection. The raw training inputs, the teacher, and the separately installed toolchains are required to reproduce training. Use a fresh experiment directory to start another run. relabel.py checks stored label hashes and refit.py resumes from resume.pt when present.

1. Run prepare_real.py with the stems cache path and relabel.py with the work and stems paths. Keep the verified checkpoint beside the scripts.
2. Run refit.py with both paths. Run recheck.py with the stems path, then benchmark.py with both paths, first normally and then with --fine.
3. Run stage.py with the work path, refit3-shape34 and the destination. Build the comparison player. Run verify.py and listen.py with work, stems and destination paths. Use report.py to summarise the compiled results.
4. For an existing isolated ESP-IDF trial, use stage_int8.py with the player directory and trial main directory. Build under the same IDF settings as the earlier Wide trial. Confirm the payload hash and OTA partition size before device trials.
