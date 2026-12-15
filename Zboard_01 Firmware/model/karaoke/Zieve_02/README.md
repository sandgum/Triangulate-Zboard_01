# Zieve_02 · high-frequency karaoke experiment

**Zieve_02** pairs the unchanged Wide 2 INT8 model with a small second network for the treble. Zieve_01 remains the name of the earlier GitHub release. No published files or tags were changed.

## Try it

Open **Zieve_02.html** locally to compare the same 16 seconds at matched gain. The mix uses an excerpt from the F9 Caro vibrato recording in [VocalSet](https://zenodo.org/records/1193957) with a separately recorded electronic instrumental. Choose **What changed** to hear everything the new stage removed. Listen for missing cymbals or synth notes as well as vocal sounds. The two high-pass tracks help isolate the effect. The comparison is an artificial remix.

For system audio, stop and close any other Zboard Live instance before opening **ZieveCompare.exe**. Select the playback device and click **Start listening**. The Windows x64 app uses your existing VB-CABLE configuration. Original, Wide 2 INT8 and Zieve_02 share the same delay. Switching crossfades over 25 ms. Use **Stop and restore** to end the test. No live audio settings were touched in the automated tests.

The Windows player starts in **Half**, a delay-matched 50/50 blend of Wide 2 and the full Zieve_02 result. **Full** uses the entire second stage and is the setting compiled into the trial firmware. In a separate GPU simulation, Half removed an extra 1.10 dB of vocal energy at 4–15 kHz on the F9 recordings, while adding 0.35 dB to severe treble dips. These figures are median paired changes. Half and Full use the same trained weights.

## Compiled results at full strength

| Test | Voice attenuation, 4–15 kHz | Voice attenuation, 8–16 kHz | Treble dip | Sudden dip |
|---|---:|---:|---:|---:|
| 100 Big 6x comparisons | 6.80 → 9.22 | 4.78 → 8.24 | 3.88 → 5.43 | 1.30 → 1.77 |
| 46 genre mixes | 1.63 → 1.88 | 1.57 → 2.54 | 1.65 → 1.96 | 0.59 → 0.68 |
| 12 electronic mixes | 1.74 → 2.08 | 1.60 → 2.59 | 2.06 → 2.64 | 0.72 → 0.98 |
| Studio 44.1 kHz | 3.59 → 4.68 | 2.86 → 5.34 | 2.97 → 3.85 | 0.94 → 1.23 |
| Studio 48 kHz | 3.43 → 4.16 | 2.37 → 3.79 | 2.41 → 2.96 | 0.65 → 0.82 |
| 23 F9 performances | 3.49 → 5.92 | 1.43 → 3.48 | 2.05 → 2.88 | 0.80 → 1.05 |

Each entry gives Wide 2 then Zieve_02, in dB. Larger attenuation means less voice. Smaller backing dips and jumps mean steadier music. These are medians across clips. The 12 electronic clips are a subset of the 46 remixes. The shared singer in those 46 clips is different from F9. The studio rows use the same song at two rates.

The C benchmark logs the masks from the mixture, applies those same masks separately to the known or estimated stems and checks that the reconstructed sum matches the compiled output. The voice metrics compare the retained and input vocal energy. Treble means 4–15 kHz. Dips are the 90th percentile of backing attenuation during simultaneous vocals and music. Jumps are the 90th percentile of the positive change since eight hops earlier. The energy windows span eight hops, about 186 ms at 44.1 kHz. We also measure the top octave separately at 8–16 kHz.

For F9, median full-band voice attenuation during detected high notes moved from 18.47 to 18.58 dB. The biggest change is in the treble. Median backing energy in the 8–16 kHz band changed by -0.39 dB relative to the old result.

The 23 clips are from one singer, with natural, vibrato, scale and belt examples. They are mixed with independent instrumental clips. The high-note check uses a normalised autocorrelation pitch estimate with an experimental 330 Hz cutoff and a voicing threshold. That metric measures all frequencies during high notes. Sibilance and high pitch are different problems. The new filter only attenuates upper harmonics and high-frequency noise. It leaves the fundamental and low harmonics in Wide 2’s hands. No inference about all female singers follows from this one voice.

In the 46 instrumental-only simulations the median extra treble loss was 0.06 dB. The largest track-level loss was 0.62 dB.

The 100 reference mixtures use Big 6x estimates, which can misidentify processed sounds. These development sets were used for calibration and are excluded from gradient updates. The pitch examples are part of the calibration set. The instrumental controls and Half results use the GPU simulation. The table uses compiled Windows kernels. The detailed CSVs report surviving vocal energy as signed dB, so a more negative value there means more attenuation.

## Implementation

The second stage reads the Wide 2 mask and remaining energy, plus features from the original mixture and the existing centre estimate. It operates inside the same FFT frame just before inverse transform. It has 6,698 trainable parameters. A 20-channel input projection, four causal two-frame convolutions at dilations 1, 2, 4 and 8, and two outputs predict attenuation in 36 bands for the mid and side signals. The folded coefficients occupy 26,312 bytes as float32. Estimated added neural work is 233,856 MACs per hop or 10.96 million MACs/s at 48 kHz, excluding feature processing. The second network uses existing lookahead and adds no audio buffer. Total music delay remains 22,528 samples.

The filter is inactive at and below 3.65 kHz and reaches full strength at 5.05 kHz. The selected setting raises predicted attenuation probabilities to power 1.5, protects stereo content according to local mid and side power and applies only 30% strength to the side channel. This limits collateral loss on cymbals and synths. Because the gains never exceed one, this stage cannot restore information that Wide 2 has already removed.

Training reused the 1,443 local Big 6x-labelled excerpts. The cache contains 39,868 blocks, including supplementary studio remixes and instrumental negatives. A second run added 6,414 blocks with pitch-raised training vocals. The selected checkpoint is the second pass of the pitch run, initialised from the first run’s second pass. F9 audio was excluded. Only complete entries from the existing partial VocalSet archive with matching ZIP CRCs were used. The local Node helper had no filesystem, network or subprocess permission and accepted bounded integer PCM input. An entry CRC detects accidental corruption and does not authenticate the archive.

## Build and deployment

**zboard_01-Zieve_02.bin** is an experimental ESP32-S31 application image. It is 6,227,808 bytes in an 8,323,072-byte OTA slot. The build verified the chip ID, checksum, validation hash, original Wide 2 payload and a complete layer from the small network. No board has been flashed or timed. The unchanged main model still accounts for most of the load. Check the 21.33 ms deadline at 48 kHz, memory bandwidth and PSRAM use with Bluetooth active before deploying. The Windows comparison passed alignment and fade tests at 44.1 and 48 kHz. A physical system-audio playback test was not performed.

The research archive includes the selected checkpoint, folded C runtime, Windows player source, benchmark tables and experiment scripts. In the player folder run `build.cmd ZieveCompare` with Visual Studio 2022 x64. To stage an existing Wide 2 ESP-IDF trial, use stage_int8.py with the player folder and trial main folder. The raw w8.bin is a model payload and cannot be flashed as firmware.

Reproducing training requires the existing local Wide 2 lab directory, cached teacher outputs, original studio stems and the previous centre model. The scripts derive the sibling teacher2, library and karaoke paths from the experiment directory. Run cache_hf.py and augment.py with the stems root, then `hfnet.py treble 1.2 10` and `hfnet.py pitch 1.55 5`. The export command is `stage_hf.py release pitch2 1 1.5`. The source datasets and desktop teacher remain outside the research archive. No new songs were downloaded.
