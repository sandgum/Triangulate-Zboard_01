# Zboard_01 music separation

The [stereo karaoke experiment](karaoke/README.md) optimises the instrumental waveform and measures remaining vocals. Zboard Live now uses this model with two levels of suppression.

The [frozen 1,394-song run](final-1394/README.md) includes the latest models, measurements and reproduction instructions. [Archive collection](archive.md) is stopped. The default release remains unchanged.

See the [expanded training and lookahead experiments](experiments.md) and the [13-genre test](genre-report.md). The default build remains 0.2.0.

Firmware 0.2.0 uses the `drums` model in `main/stem_weights.h`. The network estimates how much of each frequency band in the stereo centre belongs to the voice. Karaoke subtracts that estimate from the delayed stereo mix. Centred drums can still sound like vocals to the model. The microphone enters the signal path after separation.

The 1,105 parameters occupy 4,420 bytes and the separator state uses 29,192 bytes. The 1,024-sample music delay is 21.3 ms at 48 kHz. Real-time performance still needs testing on the board.

## Automated evaluation

Each training run with `--extra` compiles the candidate with the firmware C implementation and compares it to cached HTDemucs estimates for 100 held-out [MVSEP Synth Vocals 2026 mixtures](https://mvsep.com/storage/public/synth_dataset_2026.zip), using seconds 22–38. These are local agreement scores, independent of the official leaderboard. The desktop estimates can also contain errors.

| Median dB across tracks | Voice SNR ↑ | Backing SNR ↑ | Drum leakage ↓ | Voice gain near 0 |
| --- | ---: | ---: | ---: | ---: |
| infer | 4.67 | 4.29 | −11.32 | −1.08 |
| extended | 4.76 | 5.03 | −13.51 | −1.95 |
| drums | 5.03 | 4.90 | −14.58 | −1.77 |

Drum leakage measures the drum coefficient in a least-squares fit of the student vocal output to the teacher voice, drums, bass and remaining signal. See [track scores](results.csv) and [isolated drum checks](drums.csv). The selected model reduced drum leakage on 97 of 100 tracks compared with the first model. It gives up a little backing SNR relative to the extended model.

## Reproduce a run

Run from the firmware directory with Python 3.12, PyTorch and torchaudio 2.11, NumPy, SciPy, SoundFile, safetensors and Demucs 4.0.1. Use a Visual Studio developer shell with MSVC or a system with a C compiler. The desktop model runs only during data preparation.

Replace `DATA` below with a local working directory. Copy both CSV manifests there and stage these inputs.

* `onair.zip` is the [OnAir v4 misc archive](https://github.com/sevagh/OnAir-Music-Dataset) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Training remixes stems from Action, Ronin, Set Me Free, Aurora Borealis and Reflections. Under My Skin is reserved for testing.
* `cc0/` contains the 27 [Clipwright v2](https://github.com/OlegTestov/clipwright-music/releases/tag/v2) files listed in [cc0.csv](cc0.csv), with credits and checksums.
* `finished/<sha1>.mp3` contains tracks from Josh Woodward’s [The Shade From Our Trees](https://archive.org/details/JoshWoodward-TheShadeFromOurTrees) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Use [finished.csv](finished.csv) to map source filenames to hashes. Eleven songs supply estimated training stems. The demo uses a 16-second excerpt of “Here Lies” by [Josh Woodward](https://www.joshwoodward.com/) and its separated versions, excluded from training.
* `teacher.json` and `teacher.safetensors` are the [HTDemucs 955717e8 configuration and weights](https://huggingface.co/adefossez/HTDemucs/tree/main). The script checks their hashes.
* `mvsep.zip` is the evaluation archive linked above. Keep these clips out of the training pairs.

```sh
python model/teacher.py DATA
python model/teacher.py DATA --benchmark
python model/train.py DATA/onair.zip --extra DATA --test-dir DATA/heldout --out DATA/candidate.h
```

Reuse the cached pairs and references for later runs. Review `candidate.scores.csv` and `candidate.scores.drums.csv` before replacing `main/stem_weights.h` and rebuilding. Training leaves the shipping firmware unchanged.
