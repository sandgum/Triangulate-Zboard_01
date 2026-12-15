# Genre checks

Each cell gives median instrumental leakage / median vocal SNR in dB. Lower leakage and higher SNR are better. All uses per-track medians. One or three tracks give very limited genre coverage.

| Catalogue genre | Tracks | 0.2.0 | Retrained INT8 blend | Lookahead |
|---|---:|---:|---:|---:|
| All | 46 | -13.37 / 1.28 | -15.06 / 2.31 | -15.41 / 1.37 |
| Blues | 3 | -12.47 / 1.57 | -15.36 / 2.57 | -15.41 / 1.38 |
| Classical | 3 | -20.94 / 0.91 | -22.85 / 2.72 | -17.95 / 1.60 |
| Disco | 3 | -16.86 / 2.85 | -17.29 / 3.21 | -16.68 / 2.03 |
| Electronica | 12 | -11.76 / 1.04 | -13.66 / 1.81 | -13.94 / 0.86 |
| Funk | 3 | -7.62 / -0.64 | -9.25 / 1.68 | -11.22 / 0.78 |
| Jazz | 3 | -10.19 / -0.17 | -10.38 / 1.44 | -10.15 / 0.42 |
| Latin | 3 | -9.40 / -0.51 | -10.33 / 1.54 | -11.22 / 0.37 |
| Pop | 3 | -12.56 / 1.97 | -13.08 / 2.33 | -12.97 / 1.68 |
| Reggae | 3 | -22.35 / 2.96 | -21.45 / 3.89 | -21.15 / 2.45 |
| Rock | 3 | -11.34 / 0.75 | -13.33 / 2.28 | -14.02 / 1.19 |
| Soundtrack | 3 | -17.74 / 2.10 | -20.34 / 2.97 | -18.72 / 1.67 |
| Urban | 1 | -16.81 / 3.22 | -23.07 / 4.18 | -21.35 / 2.81 |
| World | 3 | -18.76 / 2.33 | -21.94 / 3.09 | -21.06 / 1.94 |

[All scores and audio hashes](genres.csv) · [Track credits and filenames](selection.csv)

All 46 recordings are by Kevin MacLeod ([Incompetech](https://incompetech.com/agent-section/)), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The local tests excerpted, resampled and mixed these tracks. Each pair uses the middle 16 seconds alone and with the same loudest non-overlapping 16-second vocal passage from Under My Skin, at −5 dB vocal-to-music RMS. This stress test measures leakage and recovery of a known voice. It does not establish performance on complete songs with different singers.
