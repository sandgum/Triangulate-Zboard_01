# Isolated decoding for the Internet Archive collector

The trusted Python worker checks the SHA-1 and size of the downloaded MP3 and passes its bytes, without a path, to a fresh local Node process. It sends the checked WebAssembly binary in the same pipe. Only WebAssembly parses compressed audio. The binary has no imports, no WASI host bindings and a fixed 32 MiB memory. The Node wrapper invokes the exported decoder, checks its return value and copies out exactly 60 seconds of interleaved PCM16. Python validates the size, sample rate and channel count again before resampling and GPU separation.

The wrapper uses Node's permission model with no file, network, child, worker, native add-on, FFI or WASI grants. The child receives only SystemRoot in its environment. Node permissions provide a second check. The primary isolation boundary is the import-free WebAssembly instance. No host function is available to the codec. The parent kills the process after 25 seconds. Malformed data is skipped. A missing runtime, unexpected module hash, host error or isolation failure stops the worker instead of falling back to a native codec.

The downloader retains network access. The Python worker needs ordinary access to the local music folder and model weights. This change does not sandbox Windows, the GPU driver, other software, or unrelated offline benchmark tools. Opening an original MP3 manually in a player uses that player's decoder. Only the generated NPZ pairs are needed for training.

## Reproducible inputs

* [minimp3.h](https://github.com/lieff/minimp3/blob/a86cb039a949337a271c7a342a73b3392628a882/minimp3.h) from lieff/minimp3, CC0. Header SHA-256 `4cad6217a2aacbe0a0b3daef92832dc8b3c9157fead653b22d8e725708fb49a1`.
* [Zig 0.14.1](https://pypi.org/project/ziglang/0.14.1/) x64 Windows. Build beside the verified header in a clean directory. Zig supplies the memory routines at link time. No WASI implementation is instantiated.
* Tested with Node.js 26.14.0 on Windows. See [WebAssembly security](https://webassembly.org/docs/security/) and [Node permission model](https://nodejs.org/api/permissions.html).

```powershell
zig cc -target wasm32-wasi -O3 -mexec-model=reactor -mbulk-memory '-Wl,--no-entry' '-Wl,--export-memory' '-Wl,--initial-memory=33554432' '-Wl,--max-memory=33554432' '-Wl,-z,stack-size=262144' '-Wl,--strip-all' decode.c -o decode.wasm
Get-FileHash decode.wasm
```

The pinned digest is in `../isolated_audio.py`. Keep Node and the OS patched and retest after changes. Compared with the old native decoder, MP3 encoder padding and rounding may shift the middle excerpt slightly. The voice and backing are derived from the same decoded buffer and stay aligned.
