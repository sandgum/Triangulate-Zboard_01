# Separation experiments

## Expanded training and listening comparison

HTDemucs separated the middle 60 seconds of 50 [full songs](candidates.csv) selected from Internet Archive. Ten failed the stem activity check. Two more were excluded as apparent instrumental or meditation tracks. The [38 retained recordings](training-songs.csv) provided 456 five-second excerpts including remixes. The manifest gives artist, title, filename, archive identifier, hash and licence for each. Sources are recorded as [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Visit each source at `https://archive.org/details/IDENTIFIER`. These are estimated stems, with no guarantee that all contain clean singing.

| Compiled C model, median dB | Voice SNR ↑ | Backing SNR ↑ | Drum transfer ↓ | Voice gain near 0 | 4–10 kHz SNR ↑ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current | 5.03 | 4.90 | −14.58 | −1.77 | 2.11 |
| 25% new examples | 5.05 | 5.11 | −15.68 | −2.53 | 2.97 |
| 50% new examples | 5.41 | 5.41 | −16.79 | −2.61 | 2.92 |
| 50% model + INT8 GRU | 5.27 | 5.39 | −16.75 | −2.25 | 3.35 |
| 2,048-point lookahead | 6.07 | 6.27 | −17.54 | −1.64 | 3.61 |

The lookahead model scores best against HTDemucs on the 100 development clips. The combined model preserves the test voice better in the [genre stress test](genre-report.md), including electronic tracks. Neither improves on the default for every source. On the original Under My Skin remix at 44.1 kHz the default scored 3.30 dB, lookahead 3.01 and combined 2.73. On Here Lies agreement was 2.69, 3.08 and 2.96 respectively. For isolated snare, lookahead reduced leakage from −9.17 to −16.35 dB, but build drums worsened from −8.30 to −7.46 dB.

The listening page in `build/artifacts/recurrent/Lookahead.html` compares time-aligned PC renders. The lookahead network reads 32 current features plus four features at offsets ±1, ±2, ±4 and ±8. It has 1,977 float parameters. Its 992,336-byte separator state goes in PSRAM. Music delay including FFT buffering is 10,240 samples (232 ms at 44.1 kHz, 213 ms at 48 kHz). The microphone bypasses that delay. The experimental image built at 1,735,488 bytes. Real-time feasibility is unverified. At 48 kHz the delayed kernel has 21.33 ms per 1,024 samples including the rest of the audio processing. Test on hardware before any rollout.

[Retrained scores](adapt.csv) · [Combined](combined.csv) · [Lookahead](delayed.csv) · [Isolated drums](delayed.drums.csv) · [Python experiments](expanded.csv)

The normal build still uses the 0.2.0 model. All benchmarks here run locally on the PC. No microphone signal enters the network. The desktop reference can make mistakes, particularly on synthetic voices and pitched instruments. The 100 clips are now a development benchmark because we used their results to select models. Neither the clips nor their estimates enter the training data.

## Recurrent model

The full-spectrum encoder feeds a 128-unit gated recurrent unit (GRU). The GRU supplies four features per frequency band to a small shared mask estimator. The four large matrices use signed INT8 weights with a separate scale per output and dynamic INT8 inputs. Biases, recurrent state, nonlinearities and the final mask estimator use float. The 272,145 parameters use 1,088,580 bytes at FP32 or 284,228 bytes with mixed precision including scales. Separator state takes 39,240 bytes.

The second training run uses pitch-axis warping, stereo and spectral augmentation and extra weight for high-frequency vocal errors. The experimental blend uses 25% recurrent output at DC, rising to 55% at 4 kHz. It shares the FFT with the existing model. At 48 kHz this costs about 47 million neural multiply-accumulates per second before the FFT, feature extraction and other audio processing. The 512-sample deadline is 10.67 ms. Check the actual board's DSP peak time, overruns, Bluetooth stability and microphone monitoring before considering promotion.

| 100-clip medians in dB | Voice SNR ↑ | Backing SNR ↑ | Drum transfer ↓ | Voice gain near 0 | 4–10 kHz SNR ↑ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current | 5.03 | 4.90 | −14.58 | −1.77 | 2.11 |
| First GRU INT8 | 3.92 | 4.87 | −16.45 | −1.58 | 2.17 |
| Augmented GRU FP32 | 4.08 | 4.66 | −15.45 | −1.54 | 2.61 |
| Augmented GRU INT8 | 4.07 | 4.69 | −15.56 | −1.55 | 2.61 |
| Blend | 5.03 | 5.13 | −15.02 | −1.66 | 3.09 |

The treble metric compares the bandpassed mono estimates with the desktop vocal. It penalises added cymbals as well as lost consonants. It does not measure perceived clarity directly. The blend reduced isolated snare transfer from −9.17 to −13.33 dB but increased break-drum transfer from −12.82 to −12.39 dB. On the true-stem Under My Skin remix the vocal SNR fell from 3.30 to 2.99 dB at 44.1 kHz. See [first run](gru.scores.csv), [augmentation](warp.scores.csv), [blend](blend.csv) and [drums](blend.drums.csv).

## Delayed models

The Python development sweep tests three temporal networks with shared context across bands, three models with hand-selected temporal cues, two time-frequency encoder/decoders, and four delayed variants at each of two finer FFT resolutions. Only the C models above and in the genre comparison were compiled for desktop replay. The Python models are research candidates. No delayed mode was added to the default firmware.

Before expanding the data, the best median voice score in this sweep was 5.38 dB for a 4,096-sample FFT with six future hops, about 372 ms total music delay at 44.1 kHz. Drum transfer worsened to −13.84 dB. With the desktop vocal supplied directly to compute a per-band least-squares mask, the same representation reached 15.96 dB. This diagnostic requires the answer in advance. More lookahead alone did not bridge the gap.

[Temporal](temporal.csv) · [Windowed](windowed.csv) · [Pyramids](pyramid.csv) · [2048 windows](windowed-2048.csv) · [4096 windows](windowed-4096.csv) · [2048 learned features](context-2048.csv) · [4096 learned features](context-4096.csv) · [Independent song checks](heldout.csv)

## Reproduction

Use the environment in [the data notes](README.md), CUDA and a development shell with a C compiler. OUT is a separate local experiment directory. The caches require several GB.

```sh
python model/recurrent.py DATA OUT/gru.pt
python model/recurrent.py DATA OUT/warp.pt --steps 4500 --augment --reuse --cache OUT/gru.f16
python model/temporal.py DATA OUT
python model/windowed.py DATA OUT
python model/pyramid.py DATA OUT
python model/resolution.py DATA OUT
python model/context.py DATA OUT
python model/heldout.py DATA OUT
```

For the expanded runs, copy `selection.csv` into `OUT/genre`. Fetch the tracks from the [catalogue](https://incompetech.com/agent-section/) using the listed filenames and save them as `ISRC.mp3`. Checksums are in [genres.csv](genres.csv). The network download step below is separate from all training and evaluation. The lookahead export requires the baseline and combined libraries from the earlier steps for demo generation.

```sh
python model/catalogue.py DATA OUT/more model/candidates.csv --fetch
python model/catalogue.py DATA OUT/more model/candidates.csv
python model/adapt.py DATA OUT model/training-songs.csv
python model/combine.py DATA OUT
python model/expanded.py DATA OUT model/training-songs.csv
python model/delayed.py DATA OUT
idf.py -B build-lookahead -DZBOARD_DELAYED_WEIGHTS=/absolute/path/to/model/attack.h build
```

The recurrent trainer exports both precisions and automatically scores the compiled kernels. To rebuild just the experimental blend, use an absolute path to the augmented INT8 header in a separate ESP-IDF build directory.

```sh
idf.py -B build-blend -DZBOARD_GRU_WEIGHTS=/absolute/path/to/warp_int8/model.h -DZBOARD_BLEND=ON build
```

To reproduce the combined variant use `adapt4096.h` as `main/stem_weights.h` in an isolated build copy together with the augmented INT8 header. The experimental binaries in `build/artifacts/recurrent` have the same version string as 0.2.0. They are for timing tests only. The standard OTA image is unchanged.
