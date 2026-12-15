# Stereo karaoke experiment

The newer [Steady player and INT8 trial](stable/README.md) add measurements of instrumental dips during singing. The three-mode player below is the earlier comparison release.

Start ZboardLive.exe, select the physical playback device, then click **Start listening**. Use **Original** to compare. **Balanced** is the default karaoke setting. **Strong** removes more vocals and may cut instruments too. Click **Stop and restore** to return to direct Windows playback. The model delay is 469 ms at 48 kHz or 511 ms at 44.1 kHz plus device and stream buffers. See the [player notes](../../live/README.md) for routing details.

## What the subtraction measures

For each stereo mix x, the desktop HTDemucs vocal estimate v defines the instrumental reference a = x − v. For each student, the program aligns the delayed output y, restores the common PCM scale and computes the stereo remainder r = y − a without a fit to the output gain. The main score is 10 log10(sum(r²) / sum(a²)) in dB. Smaller is better. Listen to the **remainder** buttons at the same gain as the mix. The sound includes missing instruments, residual vocals and artifacts. HTDemucs can also make mistakes.

For a complementary separator, y = x − estimated voice. This means r is exactly the negative of the vocal estimation error. Just changing the subtraction order in the old benchmark would have left the squared error unchanged. The new training loop compares the stereo waveforms after inverse FFT and overlap-add. It minimises squared and absolute residuals normalised by source energy, with extra weight on residuals positively correlated with reference singing over 2,048 samples. No drum-specific term is used.

The local vocal score measures squared projection of r onto v in 8,192-sample blocks relative to vocal energy, accumulating energy across blocks before taking the log. It is a leakage proxy and can include correlated instruments. The long-term voice and backing gains are fitted jointly for diagnostics only. These are different from the actual residual score.

## Compiled results

Medians in dB across 100 HTDemucs development clips are in [summary.csv](summary.csv). The trial CSVs preserve paired scores. More negative residual and local vocal scores are better. Backing gain closer to 0 dB is better.

| Model | Residual vs backing | Local vocal | Backing gain |
| --- | ---: | ---: | ---: |
| Previous Remix refinement | −7.58 | −12.32 | −1.21 |
| Balanced | −8.35 | −16.37 | −1.87 |
| Strong | −7.22 | −18.10 | −2.67 |

Balanced reduced local vocal projection on 97/100 clips, and reduced total error on 56/100. The 0.77 dB change in median residual corresponds to about 16% less normalised error energy. Strong performed better on leakage but worse on the primary score. None of these clips was used for gradient updates. They have been reused for model selection.

A separate test mixes a single held-out singer with 46 instrumental clips, including 12 electronic tracks. Balanced reduced the total error on 42/46, including 9/12 electronic. Strong reduced local vocal projection on 46/46. Even so, the electronic median local vocal score was only −3.21 dB on Strong. The Blippy Trance demo has a larger remainder on both new modes, an example of this limitation. The final two rows in each trial evaluate the true Under My Skin stem mix at both sample rates. All 46 genre examples and the two full remix tests share that vocalist. They do not represent 48 independent singers.

## Model and source material

All 1,394 accepted songs in the frozen ledger supplied three 144-hop excerpts each. Two excerpts per song favour active singing. The existing HTDemucs stereo stems were reused. The new network takes separate mid and side spectra and predicts how much accompaniment to keep across 512 bands. The convolutional encoder and decoder use frequency skips, 5 dilated residual blocks and a global frequency layer. A 20-hop lookahead plus the 2,048-sample FFT gives 22,528 samples of total delay. The 327,160-parameter training model is exported with batch normalisation folded into the weights.

The earlier network and stereo model make complementary errors. The final centre mask is (0.65 × prior retention + 0.35 × stereo retention) raised to 1.45 for Balanced or 2.3 for Strong. The side mask is the stereo prediction raised to 1 or 1.7 respectively. The C version aligns both networks to the same FFT frame. It reuses the existing Remix refinement header and adds karaoke_weights.h. The more demanding combined network has not been timed on the ESP32-S31. Fitting in flash and PSRAM does not establish real-time performance.

See [training credits](../final-1394/credits.json), [earlier sources](../README.md) and [prior model](../final-1394/README.md). No new recordings were downloaded. Listening pages carry their own credits.

## Reproduce

Use the prior CUDA environment and frozen data. Run the scripts in a scratch directory with the same teacher and genre test setup. LIB is the archive library, DATA the teacher directory, CODE the previous automation model directory containing the isolated decoder, and FINAL is LIB/automation/final. The original accepted ledger, teacher pairs, stress inputs and earlier training checkpoints stay on the training machine. prepare.py uses the existing isolated decoder for the 46 genre clips. It never opens the raw Internet Archive downloads.

```sh
python prepare.py LIB DATA CODE .
python karaoke.py
python tune.py base16000.pt 9000 wide 0.40
python remix_tune.py
python score.py DATA base4000 base8000 base12000 base16000
python score.py DATA wide3000 wide6000 wide9000 doubles3000 doubles6000 doubles9000 doubles12000
python sweep.py DATA doubles9000 base16000
python fusion.py DATA CODE FINAL full_mix
python fusion.py DATA CODE FINAL lean_mix
python export.py base16000.pt karaoke_weights.h
```

Build the C benchmark with MSVC x64 from a local staging directory that contains separator.c, separator.h, stereo.inc, tests/infer.c, karaoke_weights.h and the previous full_mix_refined.h renamed delayed_weights.h. The Strong wrapper is a copy of infer.c that sets s->strong immediately after separator_init. The default build remains unchanged.

```sh
cl /O2 /MT /fp:fast /arch:AVX2 /std:c11 /DSTEM_KARAOKE /DSTEM_REFINED /DSTEM_DELAYED /LD separator.c infer.c /Fe:balanced.dll
cl /O2 /MT /fp:fast /arch:AVX2 /std:c11 /DSTEM_KARAOKE /DSTEM_REFINED /DSTEM_DELAYED /LD separator.c strong.c /Fe:strong.dll
python score.py DATA FINAL/full_mix_refined/full_mix_refined.dll balanced.dll strong.dll
python report.py
python listen.py FINAL CODE/listen.html
```

Use live/build.ps1 for the player. To build the optional firmware on an ESP32-S31 toolchain from the firmware directory, set both absolute header paths. The board trial uses Balanced for karaoke. Strong is a PC option. The experimental image retains the 0.2.0 version string. Test DSP timing under load before using it for normal playback.

```sh
idf.py -B build-karaoke -DZBOARD_DELAYED_WEIGHTS=/absolute/path/to/model/final-1394/full_mix_refined.h -DZBOARD_KARAOKE_WEIGHTS=/absolute/path/to/model/karaoke/karaoke_weights.h build
```
