# Zboard Live

This standalone Windows x64 player uses the [stereo karaoke models](../model/karaoke/README.md) and the same streaming C code as the experimental firmware. It requires an AVX2 processor and [VB-CABLE](https://vb-audio.com/Cable/). Restart Windows after installing the driver as recommended by VB-Audio.

1. Launch ZboardLive.exe. Choose your real speakers or headphones. Start at a low listening level.
2. Click **Start listening**. Windows console and media playback temporarily move to **CABLE Input**. Leave your music app on the Windows default output. Restart playback in an app that held onto the previous device.
3. Switch between **Original**, **Steady**, **Balanced** and **Strong** during playback. [Steady](../model/karaoke/stable/README.md) is selected initially to reduce dips when singing starts. Balanced or Strong can suppress more of the singing at the cost of more backing loss. The level slider applies to all modes.
4. Click **Stop and restore** or close the window to switch back. If Windows ever stays on the cable, select your speakers in Settings → System → Sound.

## Routing and limitations

All shared playback reaching CABLE Input is mixed together, including alerts. Audio goes directly from WASAPI render loopback through the model to a separate physical output. No recording, networking, microphone access, or Windows “Listen to this device” is needed. Keep that option off to avoid double playback. Leave the stereo cable at 48 or 44.1 kHz. Explicitly assigned outputs, protected audio and exclusive playback may bypass capture. Media keys may adjust the cable instead of the physical output while running.

Each mode has the same 22,528-frame model delay (469 ms at 48 kHz) plus audio buffers and device latency. Switching to or from Original crossfades over 25 ms. Changes in suppression strength take effect at the next processing hop. Video will lead the music. The model is always active while listening.

Automatic routing uses an undocumented Windows policy interface for console and multimedia playback only. A separate copy of the executable waits for abnormal termination and attempts to restore those outputs if they still point at the cable. If routing is unavailable, manually choose CABLE Input before Start and your usual speakers after Stop.

## Build and test

Run **build.ps1** in PowerShell with Visual Studio 2022 Community C++ tools and a Windows SDK installed, or from a VS developer PowerShell session. Build products go under the firmware build directory. The project model notes include training provenance and attribution.

The optional **-TestAudio** switch sends a short tone into the virtual cable while setting the test program’s physical output gain to zero. Close the live player and any other cable monitors first. This test leaves default devices alone. The desktop app requires no Python or CUDA runtime.
