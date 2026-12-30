# Custom firmware

Contents: [When](#when) · [The four commands](#the-four-commands) · [What `new` brings](#what-new-brings) · [Add a feature](#add-a-feature) · [Rules](#rules) · [What the check covers](#what-the-check-covers) · [Version numbers](#version-numbers) · [Installing it with Z_UI](#installing-it-with-z_ui) · [The compiler](#the-compiler) · [If it can't be compiled here](#if-it-cant-be-compiled-here) · [Trying it on the board](#trying-it-on-the-board)

A custom firmware is the official one plus changes. It keeps Z_UI, Bluetooth music, USB audio, line-in, karaoke, room correction and wireless updates, because the code for them stays. Read `gpio.md` for the pins and `ble-protocol.md` for what the app expects.

## When

- **Offer it for every ported or passive-radiator box, and for a small driver in a sealed one.** Below its tuning a box no longer holds the cone, and the official firmware has nothing against that. `acoustics.py design` says so in its notes, and its `custom` values say how much louder the speaker may then be set.
- **Make it when the user wants something the official one can't do**: a button or sensor on J5, another light effect, a different equaliser, a sleep timer.
- **Leave it out** if the official firmware does the job. The user then gets new releases by themselves.

## The four commands

```bash
python scripts/firmware.py new PROJECT       # fetch, patch, and tune to the speaker of acoustics.json and project.json
python scripts/firmware.py setup             # the compiler, once per computer. Run it in the background: 2 to 10 minutes
python scripts/firmware.py build PROJECT     # check, compile, look at the image. Run it after every change
python scripts/firmware.py check PROJECT     # only the check. Seconds, and no compiler for the board needed
```

`build` leaves `PROJECT/<name>-<version>.bin` for the phone and `firmware.json` for the guide. **Always finish with a `build` that worked.** A source that was never compiled is not a firmware, and the user can't tell the difference until their board doesn't start.

**No speaker, only the board?** Then `PROJECT` is an empty folder. Without `acoustics.json` there is no bass protection, and the board keeps the EQ, levels and outputs that it has. A `project.json` with a `name` gives the file its name.

`PROJECT/firmware/` is the source and yours to edit. `new` won't overwrite it. The first `build` takes 1 to 8 minutes, depending on the computer, and later ones about 20 seconds. If it prints a `warning` from your files, read it: with `-Wall`, most of them are mistakes.

## What `new` brings

It fetches firmware 0.9.0 from [GitHub](https://github.com/sandgum/Triangulate-Zboard_01) at a fixed commit, checks every file against its checksum and applies `assets/firmware/speaker.patch`. That patch is also a worked example of a new feature: sound processing, a control in the app, a saved setting and a test. It adds two things:

- **Bass protection.** A fourth-order low-cut whose corner rises with the volume. At night all of the bass plays. Turned up, only what the cone can do. It counts EQ boosts and the low-volume bass as well. It has a switch in Z_UI, on the Mode card under *Custom elements*.
- **The speaker's own start values.** The first time it runs, it sets the EQ, both speaker levels, the outputs and the crossover for this speaker. After that they are the user's to change, and it leaves them alone.

Both come from `main/speaker.h`, which every build writes afresh from `acoustics.json` and `project.json`:

```c
#define SPEAKER_ID "kestrel-1f0c9a42"        // another one brings the start values again
#define SPEAKER_OUTPUT STEREO                // STEREO, MONO or TWO_WAY
#define SPEAKER_EQ {2, 0, 0, 0, 0}           // dB at 60, 250, 1000, 4000 and 12000 Hz
#define SPEAKER_LEVELS {-10, -10}            // dB for speakers A and B
#define SPEAKER_CROSSOVER 3000               // Hz, for TWO_WAY
#define BASS_GUARD {60, 60, 60, 56, 46, 28}  // Hz at full output (29.5 V) and for every 3 dB under it
```

To set them by hand, take out the file's first line. Builds then leave it alone.

**A two-way speaker gains the most:** the board starts in Mono 2-way, with the crossover on, so no bass reaches the tweeter. Until it is installed, SW5 on *Mono* keeps the tweeter silent on a board that has never played before.

## Add a feature

**1. A control in the app needs no change to the app.** Four places in `main/main.c`. This is a sleep timer:

```c
// at the top, next to "guard"
static int64_t sleep_at;    // when to switch off, 0 without a timer

// publish(), next to "guard"
cJSON *timer=cJSON_CreateObject();
cJSON_AddItemToArray(controls,timer);
cJSON_AddStringToObject(timer,"id","sleep");
cJSON_AddStringToObject(timer,"type","toggle");       // or "slider", 0 to 100, or "button"
cJSON_AddStringToObject(timer,"name","Off after 1 h"); // 22 letters at most
cJSON_AddBoolToObject(timer,"value",sleep_at != 0);

// dispatch(), under "ctl"
} else if (!strcmp(id,"sleep") && cJSON_IsBool(v)) {
    sleep_at = cJSON_IsTrue(v) ? esp_timer_get_time()+3600000000LL : 0;

// app_main()'s loop
if (sleep_at && esp_timer_get_time() >= sleep_at) { sleep_at = 0; if (on) standby(false); }
```

`dispatch()` ends with `apply()`, which publishes the state, so the app hears back. A slider sends up to 16 values a second while it turns: clamp them, use them at once, and save them only a second after the last one, as `change_sound()` and `save_sound()` do.

Commands other than power, chimes and `sync` are ignored in standby. That is the official behaviour. Don't change it for existing ones.

**2. Room for the text.** The full state goes through buffers of 2048 bytes, twice the official size, and the official part can fill about 850 of them. One control takes 65 to 75 bytes, so there is room for about 15. `check` fills every field and fails when it no longer fits.

**3. Sound goes into `main/dsp.c`, in `block()`.** It gets up to 128 stereo frames of `float`, 2.7 ms of music. Add what it needs to `mix_t` (the setting) and `dsp_t` (the memory), and fill the setting in `apply()` in `main.c`. No `malloc`, logging, NVS or waiting there, or the music has gaps. If it makes anything louder, count it in `dsp_boost()`. If it changes while music plays, glide: `cut()` shows how. Add a check to `tests/core.c`.

**4. A pin of your own** is one on J5: see `gpio.md` for which one suits, 3.3 V only. Read slow things like a button in `app_main()`'s loop, which runs every 5 ms. Anything that waits belongs in a task of its own, on core 0:

```c
xTaskCreatePinnedToCore(sense,"sense",4096,NULL,3,NULL,0);
```

Core 1 has the sound and the current limiter, which protects the board within a millisecond. Keep off it, and don't add GPIO interrupts: they run there. Only the main task may touch NVS, the settings and `apply()`. Let your task leave its result in an `atomic_int` and pick that up in the loop.

**Your own buttons and knobs can do all that Z_UI does.** In the loop, `command("{\"cmd\":\"vol\",\"value\":40}")` takes every command of `ble-protocol.md`. And whoever changes something, `apply()` tells the amplifier, the phone and Z_UI. So the slider in the app moves along when somebody turns a knob on the speaker. This takes changed firmware: the official one reads nothing on J5.

**A volume knob** is ready to use, for a rotary encoder with a push button. Copy `knob.c` and `knob.h` from `assets/firmware/` to `firmware/main/`. The top of `knob.c` says how to wire it. In `main/CMakeLists.txt`, `"knob.c"` goes into `SRCS` and `esp_driver_pcnt` into `PRIV_REQUIRES`. Then in `main/main.c`:

```c
// at the top
#include "knob.h"

// app_main(), right before its loop
knob_init();

// app_main()'s loop, under button(...)
int clicks = knob_turned();
if (clicks && on) {
    volume += 2*clicks;                  // 2% a click, so 50 clicks from silent to full
    volume = volume < 0 ? 0 : volume > 100 ? 100 : volume;
    apply();
}
if (knob_pushed()) button(TOGGLE);       // plays or pauses, as a double press of SW3 does
```

**5. Say what is new.** Put each feature in `project.json`, and the guide shows it:

```json
"firmware": [{"name": "Off after 1 h", "where": "Mode card", "what": "Goes into standby an hour after you switch it on"}]
```

**6. Give it a test.** `check` runs `firmware/tests/custom.c` every time, and counts what is in it as "your own". It has the helpers of `assets/firmware/protocol.h`. For the sleep timer:

```c
#include "protocol.h"
void custom(void)
{
    tell("{\"cmd\":\"ctl\",\"id\":\"sleep\",\"value\":true}");
    run(3601000);                         // the board's clock, not yours
    now_state();
    OK(no("on"),"the sleep timer doesn't switch off");
    OK(cJSON_IsFalse(value_of("sleep")),"the switch in the app stays on");
    tell("{\"cmd\":\"on\",\"value\":true}");
}
```

New files of your own aren't in the check, only `main.c` is. So give their functions stand-ins in `custom.c`, and let the test play the part of the hardware. For the knob:

```c
#include "protocol.h"
static int clicks;
static bool push;
void knob_init(void) {}
int knob_turned(void) { int n = clicks; clicks = 0; return n; }
bool knob_pushed(void) { bool was = push; push = false; return was; }

void custom(void)
{
    tell("{\"cmd\":\"vol\",\"value\":40}");
    clicks = 5;
    heard(20);                            // what the app hears without asking. now_state() asks
    OK(num("vol") == 50,"the slider in the app doesn't follow the knob");
    clicks = -60;
    heard(20);
    OK(num("vol") == 0,"the knob turns it down below 0");
}
```

If `main.c` calls something of ESP-IDF that the check doesn't know, it says which. Put a stand-in for it in `firmware/tests/desktop_extra.h`. **See that your test can fail**: break the feature once, and run `check`.

## Rules

`check` enforces the first six.

1. **`main/ota.c`, `main/version.h` and `partitions.csv` stay as they are.** They are the way back.
2. **SW3 and SW4 held for 3 seconds open the update window.** Nothing else may use that. Both have to be reachable from outside.
3. **The Bluetooth service, its characteristics and their order stay.** Phones remember them.
4. **The project is called `zboard_01`.** The board refuses anything else.
5. **The new firmware confirms itself after 5 seconds, and only if Bluetooth runs.** Otherwise the board returns to the old one after 15.
6. **In two-way, `ch` without `ways` is ignored, and the crossover survives a power cut.** Both keep bass from the tweeter.
7. **No update key.** Never build with `ZBOARD_UPDATE_KEY`. Without it `rel` is false, and Z_UI doesn't replace the firmware by itself.
8. **Don't raise the current limits in `main/power.c`,** and don't add anything to the power I²C bus on GPIO12 and 13.
9. **Names.** The chip's ROM has functions of its own (`usb_read` is one). If yours has the same name, the ROM's is called, without a warning. `build` looks for that.

## What the check covers

`check` compiles the firmware's real `main.c` for this computer, puts stand-ins around it and talks to it as Z_UI does, about 160 checks in three runs: the first start after an update, a start after the power was off, and one where Bluetooth fails. It also runs the official desktop tests of the sound, the buttons and the limiter. `build` then looks at the finished image: chip, size, checksum, name, version, the Bluetooth service, and functions that clash with the ROM.

It can't hear the sound, measure the processor's load, or see what hangs on a pin. Tell the user which of your changes were only tested this way.

## Version numbers

A custom build is called `2026.1229.1-kestrel`: year, month and day, how many that day, name. **This is on purpose. Don't call it 0.9.1.** Z_UI offers every official release with a higher number than the board's, and would keep asking the user to replace their custom firmware. No official release will reach a year. At most 6 digits a part and 31 letters in all.

The other side of it: Z_UI won't tell the user about new official releases. To take one in, change the commit and checksums in `assets/firmware/source.json`, and see whether the patch still fits.

## Installing it with Z_UI

The guide shows this with pictures. In words:

1. Save the `.bin` file on the phone, in Files (iPhone) or Downloads (Android).
2. Open Z_UI and connect to the board. Tap the triangle on the wheel, or *Board* on the Mode card.
3. Hold **SW3 and SW4 together for 3 seconds**, until the LEDs turn amber. That opens the board for 60 seconds.
4. Tap **⋯**, then **Choose a file…** under *Firmware*, and pick the file.
5. Keep Z_UI open for about 1½ minutes. The board restarts by itself, and Z_UI says *Updated*.

This works from any firmware that Z_UI can connect to. If the new one can't start its Bluetooth, the board goes back to the old one by itself.

| Z_UI says | What to do |
|---|---|
| Update stopped, right at the start | The 60 seconds are over, or the board wasn't connected when the buttons were held. Connect first, then hold them |
| That isn't a firmware image. Choose zboard_01.bin. | The wrong file, or a download that broke off. The file may have any name |
| The board hasn't come back yet. Check its power. | Wait a minute, then unplug the board and plug it in again |

**Back to the official firmware:** download `zboard_01.bin` from the [newest release](https://github.com/sandgum/Triangulate-Zboard_01/releases) and install it the same way. The settings stay.

## The compiler

`setup` installs [ESP-IDF](https://github.com/espressif/esp-idf) at the one commit that the firmware is tested with. No release of ESP-IDF has everything it needs for the ESP32-S31, so one that is already installed doesn't help. It needs:

- git, and Python 3.10 or later
- 4 GB of disk while it installs, 2 GB after and 0.4 GB for each speaker, in `~/.cache/zboard`, in a `.zboard` folder in the project or above it, or where `--tools` or `$ZBOARD_TOOLS` says. **The path can't have a space in it.** The project's own can: the build runs in a copy
- these hosts: `github.com`, `codeload.github.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com`, `raw.githubusercontent.com`, `dl.espressif.com`, `pypi.org`, `files.pythonhosted.org`, `components.espressif.com`, `components-file.espressif.com`
- for `check`, a C compiler for this computer: `cc`, `clang` or `gcc`. On Windows without one, `build` still compiles, but says that the logic wasn't run

Ask before you install it: it is a big download on somebody's computer. If a step fails, `setup.log` in that folder has the whole story, and running `setup` again carries on. **Only `new` and `setup` need the internet.** After them, `check` and `build` also work in a sandbox without it: if they can't write to the compiler's folder, they use the one for temporary files.

## If it can't be compiled here

Some places have no way to these hosts, or too little disk. Then:

1. Run `check` all the same. After `new` it only needs a C compiler.
2. Tell the user plainly that the firmware is **not compiled yet**, and give them this one command for their own computer: `python firmware.py build PROJECT --setup`
3. Leave `firmware.json` out, so that the guide is made for the official firmware, with its levels (`settings` in `acoustics.json`). Make the guide again once there is a build.

## Trying it on the board

Ask first, and never play anything loud without a warning. With the board near this computer, [`bleak`](https://pypi.org/project/bleak/) can read the state and send commands with Z_UI closed. `{"cmd":"load"}` answers with the sound's processing time in percent (mean, then the highest), gaps in the sound and free memory in KB. More than 80% at the highest or any gaps while music plays means that something in `block()` is too slow.
