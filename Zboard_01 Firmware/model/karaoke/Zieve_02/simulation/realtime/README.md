# Zieve_02 Full · ESP32-S31 real-time trial

**The loaded simulation met the reserved deadline on all 384 blocks.** This is an experimental firmware build for the 16 MiB flash and 16 MiB PSRAM board. Performance on silicon and uninterrupted wireless audio remain unverified. The original firmware and Zboard Live are unchanged.

## Timing results

| Sample rate | Unloaded mean | Loaded mean | Worst loaded | Reserved budget | Physical audio period | Late |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 44.1 kHz | 12.61 ms | 13.38 ms | 13.526 ms | 15.254 ms | 23.220 ms | 0 / 192 |
| 48 kHz | 12.60 ms | 13.37 ms | 13.519 ms | 13.933 ms | 21.333 ms | 0 / 192 |

Each block has 1,024 stereo frames in eight 128-frame calls. The means use blocks 44–191. The deadline and peak tests include startup. At 48 kHz, 36.6% of the period remains after the worst block. Reserving 30% of the period for contention and system work plus another 1 ms for yielding leaves **0.414 ms of extra margin**. The [previous vector implementation](../vector/README.md) took 36.09 ms on average with the same DSP load and a shorter fixture.

The 48 kHz centre estimate fell from 16.02 to 3.39 ms. Wide 2 took 6.22 ms, the treble stage 0.80 ms and the remaining processing 2.96 ms. The final 128-frame call peaked at 12.72 ms. The trial increases both TX and RX DMA descriptor counts to eight. Seven descriptors cover 18.67 ms when one is being serviced at 48 kHz. This gives burst protection and may add mic monitoring latency. The separation delay stays at 22,528 samples. Mic audio bypasses separation.

[Timing summary](timing.csv) · [Deadline assumptions](scenarios.csv) · [All blocks](hops.csv) · [Emulator capture](extended.log)

## Audio trade-offs

The original Full model supplies the weights. The implementation keeps all 384 feature bands, then updates 114 centre predictions per hop using mid-channel energy, adjacent frames and time since last evaluation. It interpolates gaps over up to five earlier frames and decays the last refinement correction in skipped bands. The centre hidden layers use signed INT8. Refinement and treble use signed 16-bit vector dot products. The stereo network caches quantised temporal rows in PSRAM. Other savings come from a radix-4 transform, block EQ and mixing, activation approximations, and unrolled vector kernels.

The smaller trained centre student was rejected. It gave 20.91 dB agreement on the short 48 kHz fixture. A second-core worker waited for the radio workload and also missed the reserved budget. The selected configuration keeps the full network widths and leaves core 0 for system tasks.

The S31 test compared unfiltered output directly against aligned desktop Full PCM. Signal-to-error ratios were 32.48 dB at 48 kHz and 31.80 dB at 44.1 kHz. The earlier, slower vector build was closer to the original. These figures describe numerical differences, not a listening score.

The broader comparison used a Windows build of the candidate C code with equivalent scalar integer products in place of S31 assembly. It compared 171 six-second excerpts with the existing Full desktop runtime. Vocal projection uses the same source vocal reference for both outputs. High-frequency differences use the RMS of the per-frame level difference above 6 kHz on active frames. A value closer to zero means a closer match. The candidate named smooth was chosen for its balance of electronic-music accuracy, treble consistency and timing margin.

| Group | Clips | Median agreement | Median absolute level change | Median change in vocal projection | Median high-band RMS difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 171 | 33.37 dB | 0.010 dB | −0.019 dB | 0.58 dB |
| Electronica | 12 | 32.58 dB | 0.008 dB | −0.002 dB | 0.41 dB |
| High female vocal mixes | 23 | 35.00 dB | 0.011 dB | −0.023 dB | 0.69 dB |

The worst agreement was 20.49 dB. The 95th percentile high-band difference was 1.81 dB, with an individual maximum of 3.92 dB. Some songs may sound different. The 128-band focus trial scored a little better overall, but used nearly all the reserved budget and had poorer worst-case timing. The computer tests indicate similarity to Zieve_02, without proving that every vocal or backing part is separated correctly.

[Comparison statistics](statistics.csv) · [Clip measurements](fine-quality.csv) · [128-band trial](focus-quality.csv)

## Wireless and memory

The timing test ran the actual 13 stereo biquads and mic mixer with synthetic mic input. It ran the DSP on core 1 with an 8 KiB task stack, with 3,340 bytes minimum observed stack margin. The core 0 task consumed 74.98% of its timed window and touched 32 KiB of PSRAM every 10 ms. It is a synthetic contention test. The two counters advanced about one count per guest instruction. ESP-EMU does not establish physical vector latency, memory bandwidth, cache stalls or radio scheduling.

The separate station diagnostic started Wi-Fi with eight dynamic RX and eight dynamic TX buffers and initialised the Bluetooth controller. That cap applies only to the station test. The ordinary application retains its existing BLE OTA path and does not start Wi-Fi. Both app boots hit the emulator watchdog with btdm active at Bluetooth enable. [Espressif's emulator matrix](https://github.com/espressif/esp-emulator) lists Bluetooth LE on this target. No live A2DP, BLE coexistence, OTA, connected Wi-Fi throughput or physical codec test was possible in this run.

* The application is 6,267,952 bytes and fits either 8,323,072-byte OTA slot. Each tested image contains one copy of the same 4,385,152-byte repacked Wide 2 payload.
* The DSP state uses 2,737,824 bytes. The stress image retained 5.65 MiB of PSRAM after reservations, including 3.5 MiB for staging, backlog, OTA and future audio storage.
* The station probe retained 139,123 internal bytes after controller initialisation. Allowing another 36,656 for BT host and BLE, 32 KiB for services and OTA, and 16 dynamic packets at 1,600 bytes each leaves an estimated 44,099 bytes internally. Actual peaks may differ. DMA-capable space overlaps internal RAM. The default 32 + 32 packet scenario exceeds this projection. See [Espressif's buffer budgeting guide](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s31/api-guides/wifi-driver/wifi-performance-and-power-save.html).

[Startup snapshots](startup.csv) · [Traffic sensitivity](radio_budget.csv) · [Stress memory](memory.csv) · [Application boot](app.log) · [Station boot](station.log)

## Reproduction

The local s31-live directory holds the binaries, test fixtures, and repeat.ps1 for offline replay with the neighbouring ESP-EMU 1.5.0 simulator. Run python budget.py and python radio_budget.py to recheck the logs. Run python stats.py fine focus for the tabulated comparison. The workspace copy omits recordings.

For a rebuild, use a local copy of this folder with ESP-IDF 6.3 for esp32s31. Copy sdkconfig.bench to sdkconfig and regenerate main/music.bin using fixtures.py with the original release directory. The included vector assembly requires exactly the provided shapes, aligned input and weight rows and positive output counts divisible by four. All 14 kernel variants passed 60 signed row tests. pack.py can restore main/w8v.bin from the matching release. Build the benchmark with idf.py build.

Run python stage_app.py with the original firmware root as its argument to generate the separate full project. This replaces files under full only. Copy sdkconfig.app to full/sdkconfig and build from full with the ZIEVE_RADIO_PROBE CMake option OFF for the ordinary trial or ON for diagnostics. The script strips timing counters from the application. No board was flashed.

Before deployment, measure the real core 1 render peak, DMA underruns, microphone delay, stack margin, minimum internal heap and PSRAM bandwidth while playing A2DP with BLE controls and the intended Wi-Fi traffic. Use the 13.93 ms target at 48 kHz. Do not infer uninterrupted output from a clean emulator timing run alone.
