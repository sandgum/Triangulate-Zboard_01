# ESP32-S31 simulation · Zieve_02 Full

**Verdict** — The current scalar implementation misses real-time deadlines by a large margin. It fits the configured memory and produces audio close to the Windows reference. A device measurement is still needed to establish actual silicon latency. No hardware was flashed and the original firmware was left unchanged.

## Results

| Stereo sample rate | Budget per 1,024 frames | Mean simulated time | Worst measured block | Budget used | Original audio control |
|---|---:|---:|---:|---:|---:|
| 44.1 kHz | 23.22 ms | 297.38 ms | 300.11 ms | 12.81× | 0.420 ms |
| 48 kHz | 21.33 ms | 298.92 ms | 303.22 ms | 14.01× | 0.421 ms |

The bench runs 56 consecutive hops per rate from the existing electronic test remix. The table uses hops 44–55 after the model pipeline has filled. All 24 of these measured hops exceeded their deadlines. Original is one unfiltered control hop per rate. The reference comparison uses all 34 aligned output hops after 22 hops of algorithmic delay. Signal-to-error ratio against the Windows Full render was 53.77 dB at 44.1 kHz and 50.60 dB at 48 kHz. The first overlapping analysis window produces a small signal at hop 21 (33–35 PCM16 counts RMS) before the stored desktop reference begins. There is no test of network jitter or live listening here.

The DSP was pinned to core 1 as in audio.c, with a task stack of 8,192 bytes, processing eight 128-frame chunks per hop. The DSP state used 2,029,968 bytes in PSRAM. Minimum reported free task stack was 5,708 bytes. The final chunk incurred about 99.8% of each hop's compute. Even after making the average faster, that burst matters. Four 128-frame output DMA buffers represent only 10.67 ms at 48 kHz. Decouple the model worker from the output task with a prefilled queue or spread computation across chunks. Extra buffering alone cannot fix a sustained throughput deficit.

## Boot and timing scope

* The unmodified Zieve_02 Full application used the existing trial bootloader, partition table and OTA data. [Espressif ESP-EMU v1.5.0](https://github.com/espressif/esp-emulator/releases/tag/v1.5.0) booted the S31 ROM with 16 MiB flash and 16 MiB PSRAM. The 200 MHz PSRAM test passed and both cores started. The app entered Bluetooth initialisation. At about 5.8 seconds of guest uptime the task watchdog reported IDLE0 starvation with btdm active. [Espressif's support matrix](https://github.com/espressif/esp-emulator) lists Bluetooth LE for this chip. Classic A2DP streaming, the codec, OTA and the physical audio path remain unverified. The watchdog in this environment does not establish a board fault.
* The second image uses the same C separator, frozen weights and dsp_process code, ESP-IDF target, 320 MHz configuration, PSRAM placement and -O3 optimisation. It supplies known stereo PCM directly, with wireless, I²S, microphone, EQ and other application tasks omitted. The results describe the DSP alone. Both images ran locally, without a network relay or attached device.
* Cycle counts are **emulator estimates**. The 4,096-NOP check returned 4,099 cycles and 4,097 instructions including reads. The two counters stayed nearly identical in the running benchmark. This does not reproduce true pipeline stalls, flash/cache contention, PSRAM arbitration or accelerator timings. The emulator's host execution time was excluded. At 48 kHz one core has 6.83 million cycles per hop. The emulated code consumed 95.65 million instruction counts. More lookahead cannot change this sustained shortfall.

## 48 kHz bottlenecks

| Stage | Mean emulated cycles per hop | Share |
|---|---:|---:|
| Wide 2 INT8 | 50.94 million | 53.1% |
| Earlier centre model | 42.23 million | 44.0% |
| Treble stage | 0.99 million | 1.0% |
| FFT, mixing and remaining work | 1.78 million | 1.9% |

A separate instrumented run produced matching RMS output and 0.30% extra mean simulated time. Its counters recorded 5.88 million nonzero INT8 multiply-accumulates per hop. The emitted inner loop uses scalar lb, lw, mul, add, sw, two pointer increments and a branch. The [S31 CPU](https://documentation.espressif.com/esp32-s31_datasheet_en.pdf#page=41) also supports XespV instructions. An accelerated kernel would require separate measurement.

The INT8 weights are mapped from flash. The instrumented code counted 2,268,816 distinct weight bytes on average per hop just for the single-position global layers. Each such layer visits its own disjoint rows once per hop. Allowing an entire 64 KiB data cache to persist leaves about 103.3 MB/s of reads at 48 kHz. The [80 MHz DIO configuration](https://docs.espressif.com/projects/esptool/en/latest/esp32s31/esptool/flash-modes.html) has an ideal raw data rate of 20 MB/s at two bits per clock. This is a bandwidth estimate, not a hardware bus trace. It excludes the other layers and flash protocol overhead. It is independent evidence that the current build is too slow.

## Recommendation

Keep Zieve_02 Full as the listening reference. First measure tiled, vectorised INT8 kernels with weights resident in PSRAM and working tiles in internal RAM. Optimise or distil the centre model too, since it exceeds the entire time budget by itself. The small treble model is inexpensive by comparison. Confirm that sustained throughput and the worst output-buffer interval both pass on a physical board with Bluetooth playing. Model compression or a smaller jointly trained network may still be necessary.

## Reproduce

On the original PC, repeat.ps1 in the local s31-sim directory runs the boot, DSP and profiling images headlessly, then writes fresh logs into a timestamped directory. The local test binaries are only intended for the emulator. The project copy contains scripts and measurements without recordings or test binaries.

To rebuild elsewhere, restore the existing Zieve_02 source and model directory and original alignment fixtures. Stage the runtime with stage_int8.py, copy delayed_weights.h, DSP files, partitions.csv and the trial configuration. Generate music.bin with fixtures.py pointing at the release containing pair44100.pcm and pair48000.pcm. Build the standalone ESP-IDF project in this folder. instrument.py on and off apply and revert the diagnostic counters in that standalone tree. The two probe binaries are separate from the app. The local runner uses the official release archive esp-emu-1.5.0-wasm.tar.gz (SHA-256 d7605172e846f932c46b78438ad28cff0af6dc89cf2d8ab7f0dfd56bc891140e), Node 26 and the bundled ESP32-S31 ROM.

summary.csv contains the rate-level measurements, hops.csv has every hop, profile.csv has stage counts, and components.json summarises the warm 48 kHz profile. boot.log, bench.log and profile.log are the original emulator captures.
