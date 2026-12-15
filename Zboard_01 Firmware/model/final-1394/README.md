# Zboard_01 · Full-corpus models

The Internet Archive collection stopped after 2,142 verified tracks. Screening accepted 1,394, including 504 tagged electronic, and rejected 748. The original recordings are not distributed. [Credits and source metadata](credits.json) identify each additional accepted recording. Sixty seconds of each song were separated locally with HTDemucs. Each pair supplied up to twelve five-second examples. The training set also replays the OnAir multitracks, CC0 instrumentals, Josh Woodward material and 38-song pilot credited in [data notes](../README.md) and [expanded training notes](../experiments.md).

All 34,258,944 cached rows from the new recordings and all 6,340,608 base rows were available to each first-stage fit. Minibatches sample this combined pool. The remix variants add one cross-artist example per new song. Every fifth remix omits the vocal, which tests whether a backing can be mistaken for singing. The second stage uses separate contiguous excerpts from each accepted pair, with no reference clips in training. A first pass estimates the vocal mask per band. The optional second pass checks neighbours in time and frequency and compares six frequency ranges, vocal-range energy and the whole spectrum.

## Choosing a model

* **Lightweight** (`lean_mix.h`) is the first board candidate. It uses 2,753 parameters, 992,336 bytes of separator state and about 48 million neural multiply-accumulates per second at 48 kHz. Eight future hops plus the FFT buffer give 232 ms music delay at 44.1 kHz or 213 ms at 48 kHz.
* **Quality** (`large_refined.h`) is the vocal-agreement reference. It uses 15,746 parameters, 1,071,068 bytes of state and about 279 million neural multiply-accumulates per second at 48 kHz. Thirteen future hops plus buffering give 348 ms at 44.1 kHz or 320 ms at 48 kHz. It is substantially more demanding than the lightweight network.
* **Remix refinement** (`full_mix_refined.h`) uses the same architecture as Quality with extra remixed training examples. Among the streaming C finalists it gives the lowest drum transfer (−20.86 dB) and the highest treble agreement (4.98 dB). Its vocal agreement is 7.02 dB and it scores 2.77 dB on Under My Skin at 44.1 kHz.

All estimates use the shared 2,048-point transform and 384 frequency bands. Computation estimates exclude the FFT, feature extraction and remaining DSP. The microphone bypasses music separation. None of these builds has been timed on a physical ESP32-S31. Check the log for peak DSP time under 21.33 ms per 1,024 samples at 48 kHz, overruns and Bluetooth stability before adopting a model. The experimental images retain the 0.2.0 version string. They do not update the standard OTA image.

## Evidence

[Comparison across 14 candidates](comparison.csv) separates GPU estimates and compiled streaming C results. Use the C rows for firmware comparisons. Higher vocal, backing and 4–10 kHz SNR indicates closer agreement with the reference. Lower drum transfer and lower instrumental leakage indicate better rejection. A vocal transfer near zero dB preserves level. The 100 reference clips have been used repeatedly for selection. The results measure agreement with HTDemucs, not official leaderboard scores or subjective quality.

Quality increases median vocal agreement from 6.07 dB in the previous lookahead build to 7.11 dB and lowers median drum transfer from −17.54 to −20.39 dB. On isolated snare, leakage falls from −16.35 to −20.25 dB. On the true Under My Skin stem mix, the previous lookahead version scores 3.01 dB at 44.1 kHz, Lightweight scores 2.81 dB and Quality scores 2.43 dB. That regression matters for use with unfamiliar voices. On the 12 electronic backing tests, Lightweight preserved the test voice better and Quality suppressed the backing more. The 46 genre tests reuse one held-out singer and are a stress test rather than a representative sample of commercial mixes.

The two self-contained listening pages compare time-aligned, gain-matched firmware renders. Here Lies uses an HTDemucs vocal reference. The electronic demo combines a true held-out singing stem with Blippy Trance and uses the original singing stem as its reference. Each page contains its own source credits.

## Reproduce

Use the CUDA and compiler environment in [the experiment notes](../experiments.md), the same teacher and genre data and a snapshot of the paired training files. LIB is the frozen archive library, WORK its parent, DATA the teacher data root and OUT a new local directory. Copy the accepted ledger to OUT/accepted.csv. The base 2,048-point cache, earlier pilot cache, isolated genre decoder and per-track feature caches are described in [collection notes](../archive.md). The feature generator creates missing per-song samples. The training scripts do not access the network.

```sh
python model/final_sequences.py LIB OUT
python model/remix.py LIB OUT
python model/final_fit.py LIB OUT
python model/final_eval.py DATA WORK OUT first compact large deep balance distilled
python model/final_eval.py DATA WORK OUT mixes lean_mix mid_mix full_mix
python model/refine.py DATA WORK OUT compact deep large
python model/refine.py DATA WORK OUT lean_mix mid_mix full_mix
python model/final_check.py DATA WORK OUT lean_mix
python model/final_check.py DATA WORK OUT large_refined
python model/final_check.py DATA WORK OUT full_mix_refined
python model/final_demo.py WORK DATA OUT large_refined lean_mix full_mix_refined
python model/final_report.py OUT
```

The MSVC desktop checks use AVX2 and fast floating-point optimisations. Samples and median scores can differ slightly across processors. The demo script also needs the earlier lookahead DLL and reference WAVs in WORK/more/delayed. Build in an independent ESP-IDF directory using the desired weight header.

```sh
idf.py -B build-light -DZBOARD_DELAYED_WEIGHTS=/absolute/path/to/model/final-1394/lean_mix.h build
idf.py -B build-quality -DZBOARD_DELAYED_WEIGHTS=/absolute/path/to/model/final-1394/large_refined.h build
```
