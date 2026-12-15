# Zieve_02 Full on ESP32-S31

**The vector build fits the 16 MiB flash and PSRAM configuration. It misses every warm audio deadline in ESP-EMU.** This experiment keeps the two-stage Full sound and leaves the default firmware and Zboard Live unchanged. The images are for evaluation only.

## Timing

| Rate | Previous scalar | Vector | Vector under load | Audio deadline | Shared-system allowance |
| --- | ---: | ---: | ---: | ---: | ---: |
| 44.1 kHz | 297.38 ms | 34.61 ms | 36.08 ms | 23.22 ms | 15.25 ms |
| 48 kHz | 298.92 ms | 34.61 ms | 36.09 ms | 21.33 ms | 13.93 ms |

The benchmark uses 56 consecutive 1,024-frame hops at each rate. Timing averages cover hops 44–55. The stereo inputs and aligned references are the same as in the [scalar experiment](../README.md). At 48 kHz the model alone runs 8.64 times faster than before. The unfiltered output agrees with desktop Full at 50.45 dB signal-to-error ratio at 48 kHz and 53.76 dB at 44.1 kHz across hops 22–55. This measures numerical agreement on short fixtures. It cannot establish separation quality across songs.

The new row kernels use 128-bit signed XACC dot products with fused weight loads. The Wide 2 weights are transposed without changing values. The centre and refinement hidden layers use signed 16-bit lanes scaled to ±4095 so all sums fit int32. Their output layers and the treble network remain floating point. The finite-sample path uses RV32F min/max and the compiler emits floating multiply-adds in DSP. All 39 signed row checks across 13 kernels matched scalar calculations. The packed 4,385,152-byte payload occurs exactly once per image. Startup copies and verifies it in PSRAM.

At 48 kHz the loaded breakdown was 16.02 ms for the centre network and features, 10.73 ms for Wide 2, 2.84 ms for the treble stage and 6.49 ms for everything else. The last 128 samples account for 34.22 ms. Four 128-frame TX DMA buffers hold only 10.67 ms. A separate render queue could absorb bursts once throughput improves. Buffering alone cannot resolve the sustained deficit.

## What ran

* ESP-IDF S31 build at 320 MHz with two cores, 200 MHz octal PSRAM and DIO flash at 80 MHz. [ESP-EMU 1.5.0](https://github.com/espressif/esp-emulator/releases/tag/v1.5.0) ran locally with no radio relay. The calibration returned 4,099 cycles for 4,096 NOPs. Treat guest timings as estimates of instruction work. Pipeline, cache, PSRAM stalls and radio contention require board measurements.
* The render task on core 1 ran eight 128-frame blocks per hop. The loaded pass used the real mic mixer with synthetic PCM at control level 65, five EQ filters and eight room biquads. The loaded original-audio control used 1.90 ms. Core 0 ran a synthetic load for 75.03% of the test window with 16 KiB of reads and 16 KiB of writes every 10 ms. There was no A2DP decoding or BLE traffic in the timing pass.
* [Scenarios](scenarios.csv) apply assumed core 1 reserves of 15% for A2DP and BLE, 20% for Wi-Fi and BLE, and 30% for all three. Each includes an additional 1 ms yield. The loaded pass is shared across those calculations. Even giving the render task the entire core misses 12 of 12 warm deadlines at both rates. The combined scenario needs another 2.59× improvement at 48 kHz.
* A separate diagnostic app started a Wi-Fi station without connecting, then initialised the dual-mode Bluetooth controller. With Wi-Fi enabled and disabled, the emulator reported a core 0 watchdog with btdm active during Bluetooth enable. [Espressif lists BLE on S31](https://github.com/espressif/esp-emulator). Full Classic A2DP, BLE coexistence, streaming, OTA and physical I²S remain unverified. The normal trial retains the existing BLE update path. Wi-Fi startup is enabled only in the diagnostic image.

## Memory

| Allocation or observation | Amount |
| --- | ---: |
| Verified packed weights and centre matrices, including allocator overhead | 4,417,064 bytes |
| DSP and separator state | 2,030,256 bytes |
| A2DP PCM queue in PSRAM | 32 KiB usable |
| Extra PSRAM reserved in stress test for audio, network, app and OTA | 3.5 MiB |
| Free PSRAM measured under synthetic load | 6.32 MiB |
| Free internal RAM at station and BT controller initialisation | 167.0 KiB |
| Largest internal allocation at that point | 104 KiB |
| Normal trial image / OTA slot | 5.93 / 7.94 MiB |

[Startup measurements](startup.csv) are from the real application probe. Network and Wi-Fi startup consumed 49,668 bytes of internal RAM and the BT controller consumed a further 61,108. Internal DMA-capable memory overlaps the internal heap. Do not add them together. The smaller standalone timing image has a different static footprint. Its [heap snapshots](memory.csv) include explicit reservations of 96 KiB for BT and BLE, 64 KiB for Wi-Fi, 32 KiB for services and 6 KiB for DMA.

[Traffic sensitivity](radio_budget.csv) starts with the application snapshot after controller initialisation, subtracts only the remaining portion of the assumed 96 KiB Bluetooth envelope, then reserves 32 KiB for services and OTA. It charges 1,600 internal bytes per active RX or TX packet using [Espressif's dynamic buffer formula](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s31/api-guides/wifi-driver/wifi-performance-and-power-save.html). Eight RX plus eight TX buffers leave an estimated 73.7 KiB. Sixteen each leave 48.7 KiB. Fully occupying the configured 32 each would exceed this allowance by 1,325 bytes before any additional overhead. These are planning assumptions. Actual buffer placement, stack usage and allocator fragmentation will change the result. Test 16 each on hardware before reducing the configured limits.

## Reproduce

On the development PC the local s31-vector directory contains both build trees and repeat.ps1. The script uses the neighbouring s31-sim ESP-EMU package, runs three offline images, and saves logs and CSVs in a fresh directory. For an analysis-only replay run `python budget.py` and `python radio_budget.py` against the saved logs.

To rebuild, work in a separate local copy. Use ESP-IDF 6.3 for esp32s31, the saved configurations and Python with NumPy. Run `python pack.py <release-directory>` for the original w8.bin and w8.json, then `python fixtures.py <release-directory>` for the two local pair PCM files. The project copy excludes recordings. Build the timing project with `idf.py -D IDF_TARGET=esp32s31 build`. Run `python stage_app.py <firmware-root>` from the copy to generate the separate full directory. This replaces staged files there. Build from full with `idf.py -D IDF_TARGET=esp32s31 -D ZIEVE_RADIO_PROBE=ON build` for the station test, or OFF for the ordinary trial. The packaged stage script strips the timing counters from the app. No device was flashed.

[Timings](timing.csv) · [All hops](hops.csv) · [Timing log](combined.log) · [Station log](station.log) · [Ordinary app log](app.log)
