# Internet Archive training library

The [album index](archive-albums.csv) contains 8,134 **candidates** from the [Jamendo album collection](https://archive.org/details/jamendo-albums), with 2,395 distinct creator strings. It includes 4,728 records with electronic tags. An album can have many tags. These tags describe catalogue entries and do not confirm singing. The wider search queue also contains some non-Jamendo records. The downloader only accepts numeric Jamendo identifiers and checks collection membership.

The worker selects one MP3 near 3½ minutes per album and prioritises artists absent from the previous 50-song batch. It checks the licence field again at download, skips restricted items and verifies both length in bytes and SHA-1. All entries in this index have [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) metadata. Keep the creator, title, source and licence fields together. Catalogue metadata is not independent verification of ownership. The source page for each track is `https://archive.org/details/IDENTIFIER`. Each training excerpt is resampled and separated with HTDemucs.

## Running locally

The active collector and the older catalogue importer use the [isolated MP3 decoder](decoder/README.md). Keep the complete decoder directory and `isolated_audio.py` alongside the worker scripts. Use the installed Windows x64 Node.js 26 runtime. Run `python model/test_isolation.py LIBRARY PATH_TO_NAS_PROBE` after any decoder or runtime update, with at least three verified songs in the library. The test checks that opening the supplied path for reading is denied.

Use the teacher environment described in [README](README.md). DATA contains the existing HTDemucs files. LIBRARY is a separate, persistent local directory. To use the exact index from this run, copy `archive-albums.csv` into LIBRARY as `albums.csv`. To refresh the index instead, run the first command with a new directory.

```sh
python model/archive_index.py LIBRARY
python model/archive_worker.py DATA LIBRARY
python model/archive_dataset.py LIBRARY
```

The worker runs once. It downloads up to 2,500 verified recordings in total, with a 20 GiB audio budget and a 12-hour download window per invocation. The audio budget excludes separated arrays. Each accepted minute adds about 20 MiB of arrays. Both jobs check for 45 GiB of remaining free space before starting new work. In-flight requests can finish after a limit is reached. The worker does not wake a sleeping PC or start at login.

Create an empty file named `STOP` inside LIBRARY to pause after current work. Remove it and rerun the worker to resume. Do not move the directory while the processes are running. Previously verified entries and screened results are reused.

## Files in LIBRARY

* `worker.json` reports job state. `progress.json` reports screened and accepted counts. `fetch.log` and `label.log` show progress and failures.
* `verified.csv` records verified MP3s. `screening.csv` records all decisions. `training.csv` contains accepted pairs only, with artist credits and source identifiers.
* Each accepted SHA-1 identifies a local MP3 and an NPZ with aligned `voice` and `backing` arrays. They cover the middle minute, stereo at 44.1 kHz, stored as float16. The backing is the mixture minus the estimated vocal before rounding.
* HTDemucs must detect at least 10 seconds of simultaneous voice and backing above the relative energy thresholds. Exact decoded excerpt duplicates are excluded. Vocal-like synths may still pass. Use the genre and isolated-instrument checks independently.
* `archive_dataset.excerpts(Path(LIBRARY))` returns the metadata row, offset in seconds, vocal and backing arrays for each five-second example. It snapshots the ledger per epoch and reads one pair at a time. Instrumental sections within eligible tracks remain useful negative examples.

The new library is training-only. Keep the existing MVSEP clips, Here Lies, Under My Skin and genre recordings separate. No worker step replaces weights, flashes hardware, publishes recordings or uploads audio.

## Timeouts and recovery

Each of the three download slots can proceed independently. Metadata queries have 30 seconds, audio downloads 90 seconds and screening 60 seconds per song, measured against a monotonic clock. The decoder also has its own 25-second timeout. Model initialisation has a separate 120-second limit. A timed-out worker is terminated and replaced for the next job. Screening timeouts and processing errors are recorded separately from rejected audio. A download timeout leaves the album eligible on a later restart.

The collector writes authoritative CSV checkpoints to `LIBRARY/.state/` before updating public copies. If Windows locks a public spreadsheet, close the viewer to let the next update refresh that copy. The collector and retraining watcher can continue using the private checkpoint. Do not edit the private state. To test timeout recovery and simulate a viewer locking a file without touching the collection, run `python model/test_deadlines.py`.

## Automatic retraining on this PC

Run the collector and `milestone_watch.py` as independent processes. The watcher's copy of the project in `LIBRARY/automation` includes model scripts, the decoder, the separator C sources and the desktop inference harness. The watcher uses a Visual Studio developer shell, the same CUDA environment as the teacher, and the existing local experiment caches. In that shell run the following after starting the collector.

```sh
python LIBRARY/automation/model/milestone_watch.py LIBRARY DATA --first 300
```

The watcher checks every 15 seconds. Each crossed multiple of 100 gets an immutable snapshot of the first N distinct accepted songs. It queues missed multiples and runs one training job at a time, below normal CPU priority. Completed snapshots are recognised by `result.json`. After three unsuccessful attempts the watcher records the failure and moves on. It drains its queue on normal collection completion. The separate `LIBRARY/automation/STOP` flag stops new runs after the active one finishes.

Each run retrains the 2,048-point lookahead model from scratch. Input features come from the estimated pairs, without reopening downloaded MP3s. Two thirds of each minibatch come from the cumulative archive snapshot. The remaining third replays the original base and 38-song pilot. Bounded sampling keeps the GPU working set stable. The training environment needs the original `2048/full.f16`, `2048/full.npy`, `more` and `genre` folders alongside LIBRARY, plus the teacher references, isolated drums and true stems in DATA.

The compiled student is checked at 44.1 and 48 kHz, then benchmarked on 100 desktop references, four isolated drums and 46 genre tracks including 12 electronic tracks. Genre recordings are checksum-verified and decoded with the isolated decoder. Minor alignment differences from earlier native MP3 benchmarks are possible. The watcher records per-track results, the model and its header in each batch folder. `automation/status.json` tracks the queue, `latest.json` holds the latest complete summary and `scores.csv` compares runs. Candidates are never deployed automatically.

The watcher removes rejected MP3s and any matching rejected pair only after checking the ledger, local path and SHA-1. It keeps accepted recordings, pending tracks, timeout and error cases, metadata and checksums. A deletion log is stored in `LIBRARY/deleted.csv`. The verified ledger retains deleted entries so restarts do not fetch them again.
