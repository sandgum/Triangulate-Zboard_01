# Zboard_01 and Z_UI: the Bluetooth LE protocol

What a board has to speak so that the Z_UI app (iPhone and Android) finds it, shows it, controls it and updates it. Sections 1 to 10 are the project's own contract, `BLE_PROTOCOL.md`, as of firmware 0.9.0. The newest copy is in the repository, at `Z_UI Speaker Interface App/iPhone App/BLE_PROTOCOL.md`. If the two differ, the repository is right.

Contents: [For custom firmware](#for-custom-firmware) · [1 Advertising](#1-advertising) · [2 GATT](#2-gatt) · [3 Framing](#3-framing) · [4 State (board → app)](#4-state-board--app) · [5 Commands (app → board)](#5-commands-app--board) · [6 How the app behaves (so the firmware doesn't fight it)](#6-how-the-app-behaves-so-the-firmware-doesnt-fight-it) · [7 Firmware checklist](#7-firmware-checklist) · [8 Room correction](#8-room-correction) · [9 Custom controls](#9-custom-controls) · [10 Firmware update](#10-firmware-update)

## For custom firmware

**Start from the official source and keep its Bluetooth code.** All of this is already in it, so custom firmware gets it for free as long as these parts stay:

| Keep | In | Because |
|---|---|---|
| The service, its three characteristics and their UUIDs, in this order | `main/ble.c` | The app scans for the service. Phones cache the table, so a changed one looks broken until Bluetooth is reset |
| One JSON object a line, ended by `\n`, both ways | `main/ble.c` | §3 |
| `sync` answered with the full state | `main/main.c`, `publish()` | Every connection starts with it |
| A read of the state in at most 511 bytes | `publish()` | It drops what doesn't fit, in a fixed order, and `sync` brings the rest |
| The update characteristic and SW3 + SW4 held for 3 s | `main/ota.c`, `main/buttons.c` | The only way to install the next firmware without wires |
| The check 5 s after an update, and the return to the old firmware at 15 s | end of `main/main.c` | It saves the user from firmware that can't start |
| The project name `zboard_01` and `partitions.csv` | `CMakeLists.txt` | The board refuses an update with another name |
| `rel` false, so no `ZBOARD_UPDATE_KEY` in the build | `main/ota.c` | Otherwise Z_UI replaces the custom firmware with the next official release by itself (see `firmware.md`) |

**Give a new feature its own control in the app with §9.** A button, a switch or a slider appears on Z_UI's Mode card under CUSTOM ELEMENTS, with no change to the app. Three things to do in `main/main.c`:

1. In `publish()`, add an object with `id`, `type`, `name` and `value` to the `controls` array, next to `vocals`.
2. In `dispatch()`, handle the `id` under `ctl`, clamp the value and set it.
3. Save it in NVS if it should survive a power cut, about a second after the last change.

Mind the sizes. The full state has a buffer of 1024 bytes in `publish()` (`full`) and in `ble.c` (`latest`, `snapshot`), and the official firmware fills about 800 of them when a long song title plays. Each control takes about 65 bytes. **With more than two new controls, raise all of these buffers to 2048.** The app takes lines of up to 4096 bytes. If the full state doesn't fit, `sync` sends the short one, without any controls, and the app then shows none.

Two commands exist in the firmware but not in the tables below. Both are for testing, and the app ignores their answers:

| Command | Answer |
|---|---|
| `{"cmd":"power"}` | `power`: [the supply's mV, its mA, U5's limit in mA, the board's own limit in mA, the highest volume allowed at the moment in %, how often the sound was turned down] |
| `{"cmd":"load"}` | `load`: [mean and peak processing time in %, gaps in the sound, free internal memory in KB] |

**To try it from a Mac**, the repository has `Zboard_01 Firmware/tools/zboard.swift`. `zboard state` prints the state and `zboard tell '{"cmd":"vol","value":20}'` sends a command. Z_UI has to be closed, since the board takes one connection at a time. On other computers, Python's `bleak` reads and writes the same characteristics.

## 1. Advertising

| Item | Value |
|---|---|
| Service UUID in the advertisement | `5A0B0001-7A1D-4C3B-9E21-0B0A2D5E0001` (required: the app scans only for this UUID) |
| Local name | `Zboard_01 App-Control`, so that it can't be mistaken for `Zboard_01`, the classic Bluetooth speaker that the music goes to. The app lists whatever name is advertised, and once connected shows the `name` from the state. |

A 128-bit UUID takes 18 of the 31 advertising bytes, so put the local name in the scan response if both don't fit.

## 2. GATT

Service `5A0B0001-7A1D-4C3B-9E21-0B0A2D5E0001`

| Characteristic | UUID | Properties | Direction |
|---|---|---|---|
| State | `5A0B0002-7A1D-4C3B-9E21-0B0A2D5E0001` | Read, Notify | board → app |
| Command | `5A0B0003-7A1D-4C3B-9E21-0B0A2D5E0001` | Write Without Response (preferred), or Write | app → board |
| Firmware update (§10) | `5A0B0004-7A1D-4C3B-9E21-0B0A2D5E0001` | Write with response | app → board |

**MTU.** iOS asks for a large MTU (185 or more) on connect: accept at least 185 (NimBLE `BLE_ATT_PREFERRED_MTU`, or `esp_ble_gatt_set_local_mtu` on Bluedroid).
Each notification can carry at most MTU − 3 bytes. The app splits its writes to the negotiated size, so the board must not assume one write is one command (see framing).

**Connection sequence (what the app does):**
1. Discovers the service, State, Command and the optional firmware update characteristic.
2. Subscribes to State notifications and reads State once.
3. Sends `{"cmd":"sync"}`.

## 3. Framing

State and Command use UTF-8 JSON, one object per line, each line ending in `\n` (0x0A), in both directions. Firmware update uses binary frames.

- **Board → app:** a line may span several notifications; the app buffers until `\n` (up to 4 KB). A notification holding one complete object with no newline is also accepted.
- **App → board:** a command may arrive split over several writes. Append bytes to a buffer and handle a command each time you see `\n`.
- **State read:** return the full state as one JSON object (no newline needed). iOS uses long reads, so it may be longer than the MTU.

## 4. State (board → app)

Every key is optional: send a **patch** holding only what changed. Unknown keys are ignored.

| Key | Type | Meaning |
|---|---|---|
| `name` | string | Board name shown in the device sheet |
| `fw` | string | Firmware version |
| `on` | bool | Amplifier enabled. In standby the board still accepts `sync`, `chime`, `on`, `phone`, `link` and updates. |
| `sw` | bool | `true` if the `on` command works. The app then shows a power switch while `src` is `"pd"`. On a battery the board's own switch turns it off. |
| `vol` | int 0–100 | Master volume, % of the loudness: at 50 it sounds half as loud as at 100, which is 10 dB less. Before firmware 0.8 each percent was half a decibel. |
| `chime` | int 0–100 | Volume of the board's own sounds, half a decibel for each percent and independent of `vol`. `0` turns them off. Default 50. **Sending it at all tells the app the firmware has it.** |
| `in` | `"bt"` \| `"wifi"` \| `"line"` \| `"usb"` | Active input (Bluetooth, Wi-Fi, PCM1862 line-in, USB-C audio) |
| `avail` | array of the input values above | Inputs usable right now. Missing ones are greyed out as "Not connected" (for example `line` with no jack inserted). |
| `ch` | `"stereo"` \| `"mono"` | Output mode, L / R or L + R. Two-way is `"mono"` with `ways` at 2. |
| `ways` | 1 \| 2 | 2 when mono is split: bass on speaker A, treble on speaker B. 1 otherwise. Send it with `ch`. |
| `spk` | `"a"` \| `"b"` | The one speaker that plays in one-way mono. The other is silent. **Sending it at all tells the app that it can be chosen.** |
| `xo` | int, Hz, 1000–8000 | The two-way crossover. **Sending it at all tells the app the firmware has two-way**; leave it out if it doesn't. |
| `src` | `"pd"` \| `"bat"` | Power source from the Battery/USB switch (read-only in the app) |
| `v` | number, volts | INA226 bus voltage |
| `i` | number, amps | INA226 current, the mean over the last 5 seconds. The app shows `v × i` as watts. Firmware before 0.7 sent single readings. |
| `ipk` | number, amps | The highest current in the last 10 seconds |
| `imax` | number, amps | The most the board lets itself draw: above it, the board turns the sound down. The app's meter ends here. |
| `aud` | `"pair"` \| `"off"` \| `"joining"` \| `"this"` \| `"other"` | Whose music is connected over classic Bluetooth, a second connection beside this one. `this`: the phone this app runs on. `other`: another device. With none connected, `joining` while the board calls this phone, `off` if it could, and `pair` if they have never been connected. **Sending it at all makes the app introduce itself with `phone`.** |
| `who` | string, up to 24 bytes | The other device's name while `aud` is `other`, otherwise empty |
| `play` | bool | Playing or paused |
| `title`, `artist`, `album` | string | Track metadata (from AVRCP or the stream) |
| `pos` | number, seconds | Playback position |
| `dur` | number, seconds | Track length; `0` hides the clock |
| `eq` | array of 5 ints, dB, −`eqmax`…`eqmax` | Gains for 60 Hz, 250 Hz, 1 kHz, 4 kHz, 12 kHz |
| `eqmax` | int, dB, even | The most a band goes up or down: 24 since firmware 0.8. The app draws a tick for every 2 dB. Left out, it's 12. |
| `lbass` | int 0–100 | How much the bass comes up as the volume goes down. 50 gives back what the ear loses (ISO 226), 100 twice that, 0 nothing. Default 50. **Sending it at all gives the app its Low-volume bass row.** |
| `drv` | array of 2 ints, dB, −30…0 | Speaker A's and speaker B's own levels, under full output, whatever `vol` is. They belong to the current limit in use, so they can change with the power supply. **Sending it at all gives the app a level row for each speaker that plays.** Since firmware 0.9. |
| `drvauto` | bool | The board lowered `drv` last, because the music went over `imax`. The app writes "Clamped" beside the levels. |
| `clamps` | int 0–255 | How often the board has lowered them, ever. It wraps around. When it changes, the app says "Driver levels automatically clamped". If that happens again within 10 minutes, one note takes its place: "Further volume increase will continue to clamp the levels". |
| `led` | int 0–100 | WS2812B brightness, % |
| `karaoke` | bool | Karaoke mode is on (see §5). While it's on, the Now Playing card's header reads "KARAOKE MODE". |
| `sweep` | number, seconds | Length of the room-measurement sweep (§8). **Sending it at all tells the app the firmware can do room correction**; leave it out until it can. |
| `fs` | int, Hz | The DSP's sample rate, used for the correction filters' maths. Default 48000. |
| `cal` | bool | A room correction is stored |
| `calon` | bool | The stored room correction is in use (false: bypassed) |
| `meas` | int 0–2 | A measurement sweep is playing (1 bare, 2 through the staged set), 0 when not |
| `ctl` | array of control objects | Custom controls: add one, or change one already shown (§9) |
| `rel` | bool | `true` if this build takes signed releases without its buttons (0x06, §10). `false` or missing: only with the buttons held (0x01). |
| `nonce` | string, 32 hex digits | Only after a `nonce` command: the number to sign for an update (§10) |
| `load` | array of 4 ints | Only after a `load` command: mean and peak audio processing time in percent of the time there is, how often the amplifier ran out of sound, and free internal memory in KB. For testing; the app ignores it. |
| `ctldel` | array of `id` strings | Custom controls to take away (§9). `["*"]` takes them all. |

The app clamps `vol`, `led`, `lbass`, `drv` and `eq` to these ranges, and ignores an `eq` array that is not 5 long.

**When to send:**
- In reply to `sync`: the full state, as one object.
- On any change, whether it came from the app, a hardware button or the Bluetooth source: a patch.
- While playing: `pos` about once a second. The app does not advance the clock on its own.
- `v`, `i` and `ipk`: about twice a second.

Example lines:

```json
{"name":"Zboard_01","fw":"0.1.0","vol":64,"in":"bt","avail":["bt","wifi","usb"],"ch":"stereo","ways":1,"xo":3000,"src":"pd","v":20.01,"i":0.42,"play":true,"title":"Lilac Static","artist":"Demo Signal","album":"Copper Pour","pos":158,"dur":222,"eq":[0,0,0,0,0],"led":40}
{"pos":159}
{"v":19.97,"i":1.33}
```

## 5. Commands (app → board)

One object per line, always with a `cmd` key. Keys are sorted, so `value` comes after `cmd`.

| Command | Line sent | Board should |
|---|---|---|
| Sync | `{"cmd":"sync"}` | Reply with the full state |
| Volume | `{"cmd":"vol","value":66}` | Set volume 0–100, reply `{"vol":66}` |
| Input | `{"cmd":"in","value":"line"}` | Switch source, reply `{"in":"line"}` plus new track info |
| Output mode | `{"cmd":"ch","value":"mono","ways":2}` | Set L/R (`"stereo"`), L+R (`"mono"`) or two-way (`"mono"` with `ways` 2), reply with `ch` and `ways`. Older apps leave `ways` out. While in two-way, ignore a `ch` without it: that app doesn't know a tweeter may be connected. Remember all three when the power goes. |
| Power | `{"cmd":"on","value":false}` | Go into standby, or come out of it, as the board's own button does. Reply with `on`. BLE stays on, so that the app can turn the board on again. Works in standby. |
| This phone | `{"cmd":"phone","id":"7f3a09c1","value":"ac:bf:71:00:11:22"}` | Learn whose app this is. Works in standby. See below. |
| Connect the music | `{"cmd":"link"}` | Call this app's phone over classic Bluetooth. Works in standby. See below. |
| Mono speaker | `{"cmd":"spk","value":"b"}` | Choose the speaker for one-way mono, reply with `spk`. Remember it. |
| Crossover | `{"cmd":"xo","value":3000}` | Set the two-way crossover, 1000–8000 Hz, reply with `xo`. Remember it. |
| Play | `{"cmd":"play"}` | Resume, reply `{"play":true}` |
| Pause | `{"cmd":"pause"}` | Pause, reply `{"play":false}` |
| Next | `{"cmd":"next"}` | Skip forward, reply with the new `title`/`artist`/`album`/`pos`/`dur` |
| Previous | `{"cmd":"prev"}` | iPod rule: past 3 s, restart the track (`{"pos":0}`); otherwise go to the previous track |
| Seek | `{"cmd":"seek","value":95}` | Jump to that second of the track, reply `{"pos":95}`. AVRCP has no seek, so for a Bluetooth track just reply with the real `pos`: the app snaps back. (The app seeks Music app tracks on the phone itself.) |
| EQ | `{"cmd":"eq","value":[6,4,0,-1,0]}` | Set all 5 band gains in dB, reply with `eq`. Remember them. |
| Low-volume bass | `{"cmd":"lbass","value":50}` | Set it, 0–100, reply with `lbass`. Remember it. |
| Speaker levels | `{"cmd":"drv","value":[-3,0]}` | Set both speakers' levels for the current limit in use, −30–0 dB, reply with `drv` and `drvauto` false. Remember them. |
| LEDs | `{"cmd":"led","value":45}` | Set brightness 0–100, reply with `led` |
| Chime volume | `{"cmd":"chime","value":50}` | Set the volume of the board's sounds, 0–100, reply with `chime`. Works in standby too. Remember it when the power goes. About 0.5 s after the last one, if the board is on, play the current input's sound once, so the user can hear the setting. |
| Karaoke | `{"cmd":"karaoke","value":true}` | Turn karaoke mode on or off, reply `{"karaoke":true}`. What karaoke mode does is the firmware's: the app only switches it and shows it. Remember it across reconnects and report it in the full state. |
| Room: sweep | `{"cmd":"measure","value":1}` | See §8 |
| Room: stage a set | `{"cmd":"calset","pre":-1.5,"value":[[92,4.32,-6.1],[260,2.1,4.8]]}` | See §8 |
| Room: keep | `{"cmd":"calkeep"}` | See §8 |
| Room: drop staged | `{"cmd":"caldrop"}` | See §8 |
| Room: use or bypass | `{"cmd":"calon","value":false}` | See §8 |
| Room: remove | `{"cmd":"calclear"}` | See §8 |
| Custom control | `{"cmd":"ctl","id":"bass","value":55}` | See §9 |
| Load | `{"cmd":"load"}` | Reply with the full state and `load`, counted since the last one. Only the Mac tool sends it. |
| Number to sign | `{"cmd":"nonce"}` | See §10. Only the Mac updater sends it. |

Ignore commands you don't recognise, and selecting an input that isn't in `avail`.

### The music's own connection

Bluetooth carries the music over a second, classic connection, which any phone or computer can hold. A phone hides its real address over BLE, so the board can't see on its own that the phone running the app is also the one that plays.

- `id` in `phone` is eight hexadecimal digits that the app made up when it was first used. `value` is the address of the Bluetooth speaker the phone plays through at that moment, or `""`. The app sends it once after `aud` first arrives, and again when the phone plays through something else.
- If `value` is the board's own classic address, the phone that is connected for music is the one the app runs on. The board remembers that pair, for its last 8 phones.
- When a known app connects, the board is on and plays Bluetooth, and no device is connected for music, the board calls that phone. It does the same as it is switched on or switched to Bluetooth. It tries 3 times, 7 seconds apart, and never cuts another device off. If the user disconnects the music, it stays disconnected until the next of these, or a `link`.
- The first time, the user pairs `Zboard_01` in the phone's Bluetooth settings. No app can do that for them.

## 6. How the app behaves (so the firmware doesn't fight it)

- **Optimistic UI.** The app shows a change as soon as the user makes it, then sends the command. The board's reply is the truth. If it clamps or refuses a value, send back what it actually applied and the app snaps to it.
- **Throttle while turning.** For `vol`, `eq`, `lbass`, `drv`, `led`, `chime`, `xo` and custom sliders, the app sends at once and then at most every 60 ms with the latest value while the wheel turns. The firmware will see bursts of up to about 16 commands a second.
- **Seek once.** Scrubbing a track moves only the app's clock while the wheel turns. One `seek` goes out when the finger lifts and the wheel has stopped.
- **Echo window.** For 0.5 s after the user last changed `vol`, `eq`, `lbass`, `drv` (and with it `drvauto`), `led`, `chime`, `xo`, `pos` (a seek), `karaoke`, `on` or a custom control's value, the app ignores those keys from the board, so a slightly old echo can't make the wheel jump back. After that, the board's value wins.
- **Reconnect.** The app remembers the last board and reconnects to it. Every new connection starts with `sync`, so don't rely on state saved from an earlier connection.
- **No board?** The app runs a built-in demo board until you connect a real one. The demo shows example values only.

## 7. Firmware checklist

- [ ] Advertise the service UUID and the name
- [ ] State characteristic: read returns full JSON; notify sends `\n`-terminated patches
- [ ] Command characteristic: buffer the writes, act on each `\n`
- [ ] MTU of 185 or more accepted
- [ ] `sync` → full state
- [ ] A patch on every change, from any source (app, buttons, AVRCP)
- [ ] `pos` once a second while playing; `v`/`i` at 2–4 Hz
- [ ] Clamp `vol`, `led`, `chime`, `lbass` to 0–100, `drv` to −30–0 and `eq` to ±`eqmax`, and echo what was applied
- [ ] `karaoke` command and state key, remembered across reconnects
- [ ] Room correction (§8): the sweep, a staged set, keep/drop/bypass/remove, and `sweep` in the full state once it all works
- [ ] Custom controls (§9), if your firmware adds any: `ctl` in the full state, and a reply to every `ctl` command

## 8. Room correction

The app measures the board in its room with the phone's microphone and works out up to 8 peaking filters that flatten the response at the listening spot, plus a level trim. The board's part is to play a known test sweep, and to run the filters it's sent. This is the SF_01's design, carried over.

**The correction sits underneath the graphic EQ.** It's a separate set of biquads before the user's 5 EQ bands, on both channels alike. The TAS5825M has 15 biquads a channel: 5 for the EQ and 8 for the correction leaves 2 spare. The EQ card's bands and presets don't show the correction; they start from the corrected response.

**The sweep.** An exponential (log) sine sweep at constant amplitude, from 30 Hz to 20 kHz (or 0.45 × the sample rate, if lower), over `sweep` seconds (6 s is a good length), at about −12 dBFS (amplitude 0.25), with a 10 ms fade at each end. An exponential sweep puts the same energy into every octave, which is what lets the app read the response straight off its spectrum without knowing when the sweep started. Play it on both channels, generated on the ESP32 into the I2S stream in place of the music.

**What each command does.**

| Command | Board should |
|---|---|
| `measure` 1 | Pause the music source (AVRCP pause, or mute the stream), bypass the user EQ **and** any correction, keep the volume as set, and play the sweep once. Send `{"meas":1}` as it starts and `{"meas":0}` when it ends, then resume normal playback (the music stays paused). |
| `measure` 2 | The same, but with the **staged** set (below) in place of the bypassed correction. If nothing is staged, use the stored set. The user EQ stays bypassed. |
| `measure` 0 | Stop a sweep at once and go back to normal playback. |
| `calset` | Stage a set: `pre` is the level trim in dB, `value` a list of `[frequency Hz, Q, gain dB]`, one per peaking filter (at most 8). Only measurement sweeps play through a staged set: **nothing the user hears changes.** Clamp: frequency 20–20000, Q 0.1–10, gain −18…+9 dB, `pre` −12…+6 dB. A new `calset` replaces the staged set. |
| `calkeep` | The staged set becomes the stored correction, saved to flash (NVS) and in use. Reply `{"cal":true,"calon":true}`. |
| `caldrop` | Forget the staged set. The stored correction, if any, is untouched. |
| `calon` | Use (`true`) or bypass (`false`) the stored correction. Reply `{"calon":…}`. Remember it across power cycles. |
| `calclear` | Delete the stored correction. Reply `{"cal":false,"calon":false}`. |

**How a run goes (what the app does).** It records a second of room noise, sends `measure` 1, and records for `sweep` + 1.6 s. It fits filters to that, sends them with `calset`, and sends `measure` 2 to hear them through the board. It refines the set from that, stages it, and sweeps once more. It keeps whichever set measured flatter, matches its level to the bare speaker's, and stages that. The user then keeps it (`calkeep`) or discards it (`caldrop`). Cancelling, or any failure, sends `measure` 0 then `caldrop`. The app abandons a run if the volume changes during it, so don't change the volume on the board's own during a sweep.

**Filters.** RBJ "Audio EQ Cookbook" peaking filters, as the app's `Model/RoomCorrection.swift` computes them, at the `fs` the board reports. Apply `pre` as a plain gain before the filters. The app never asks for a boost below 120 Hz or above +6 dB elsewhere, and keeps trim + largest combined boost under +9 dB.

## 9. Custom controls

The firmware is open source, so anyone who changes it can give their change its own controls in the app, with no app update. The board asks for them, and the app lists them on the Mode card under a separator that reads **CUSTOM ELEMENTS**, after the app's own rows (Output, Karaoke, LEDs, Board). The list scrolls, so there can be as many as you like; the wheel and touch work them like the app's own rows.

Three kinds, each with a name you choose:

| `type` | Looks like | Its `value` | The app sends |
|---|---|---|---|
| `"button"` | The name, then "Press" (it reads "Sent" for a moment once pressed) | none | `{"cmd":"ctl","id":"tone"}` each press |
| `"toggle"` | The name, "On"/"Off" and a switch, like Karaoke | bool | `{"cmd":"ctl","id":"loud","value":false}` |
| `"slider"` | The name and "NN%", like LEDs: the wheel's centre opens it, then the wheel sets it in steps of 5; expanded, drag along the row | int 0–100 | `{"cmd":"ctl","id":"bass","value":55}` |

**Asking for controls.** Send `ctl`, a list of control objects:

| Field | Type | Meaning |
|---|---|---|
| `id` | string, **required** | Your key for the control, unique on the board. The app sends it back with every command. |
| `type` | `"button"` \| `"toggle"` \| `"slider"` | **Required the first time** an `id` is sent. A control of an unknown type is skipped. |
| `name` | string | Its label. Defaults to the `id`. Keep it short: a long one is cut off with "…". |
| `value` | bool or int | A toggle's state or a slider's level (0–100, clamped). Ignored for a button. |

- A new `id` adds a control at the end of the list. The list keeps the order the board first sent them in.
- A known `id` changes only the fields sent, so `{"ctl":[{"id":"bass","value":40}]}` moves one slider, and `{"ctl":[{"id":"bass","name":"Low end"}]}` renames it.
- Send them in the full state, so the app gets them after `sync`. They can also come over several lines (the app takes 4 KB a line), or later, at any time, for example once a module has started.
- `ctldel` takes controls away: `{"ctldel":["night"]}`, or `{"ctldel":["*"]}` for all of them. In one line, removals happen before additions, so `{"ctldel":["*"],"ctl":[…]}` replaces the whole list.
- Each new connection starts with none: the app clears them when it connects and waits for the board's.

**Commands.** When the user works a control, the app shows the change at once and sends `{"cmd":"ctl","id":…,"value":…}` (no `value` for a button). Reply with the value applied, `{"ctl":[{"id":"bass","value":55}]}`, as for any other setting (§6): clamp or refuse it and the app snaps to your reply. A button needs no reply. Ignore an `id` you don't know.

What a control does is up to your firmware. The app only shows it and passes it on.

Example lines, board to app:

```json
{"ctl":[{"id":"loud","type":"toggle","name":"Loudness","value":true},{"id":"bass","type":"slider","name":"Bass boost","value":30},{"id":"tone","type":"button","name":"Test tone"}]}
{"ctl":[{"id":"bass","value":45}]}
{"ctldel":["tone"]}
```

### Zboard_01 0.2 controls

The existing `karaoke` boolean selects the estimated backing. The `vocals` custom toggle selects A cappella. These modes are mutually exclusive. Turning either active mode off restores the unprocessed mix. Both values are in the sync reply.

When the amp is on, Bluetooth is selected and the ADC is present, the `mic` custom slider controls analogue monitoring from 0 to 100. Zero mutes it. The board removes this control using `ctldel` on standby or line-in. The mic resets to zero on standby, source changes and room sweeps. No new app binary is required for clients supporting §9.

## 10. Firmware update

Connect to the board in Z_UI, then hold SW3 and SW4 together for 3 seconds. Amber LEDs indicate a 60-second window to begin one transfer on that connection. Choose a trusted ESP-IDF application binary in the device sheet. Keep the app open until the board accepts the image. The first installation requires a wired flash including the bootloader and partition table.

Send each frame as one ATT write request and wait for its response, which the board gives after processing the frame. From 0.4.0, 0x02 frames can also go to Command without a response while a transfer is open. Send at most seven of those in a row, then one to the update characteristic with a response. It fails if any of them did. All integers below are unsigned 32-bit little-endian. The opcode is one byte. There is no newline.

| Opcode | Remaining bytes | Action |
|---|---|---|
| 0x01 | Image length, then raw 32-byte SHA-256 of the entire file | Enter standby and open the inactive slot |
| 0x02 | Offset, then 1 to min(507, MTU − 8) image bytes | Append at the exact next offset, starting at zero |
| 0x03 | None | Verify length, hash, ESP image and project name, then select the new boot partition |
| 0x04 | None | Abort an incomplete transfer |
| 0x05 | The 36 bytes of 0x01, then a raw 64-byte ECDSA P-256 signature | Same as 0x01, without the buttons (below) |
| 0x06 | The 36 bytes of 0x01, then a raw 64-byte ECDSA P-256 signature | Same as 0x01, for a signed release, without the buttons (below) |

Minimum ATT MTU is 40. The app uses a single connection and suspends normal commands during transfer. Any unsuccessful write ends the attempt. A disconnect, 30 seconds without a frame, or an invalid sequence abandons the incomplete slot. Reconnect and re-arm to retry from byte zero. After a successful final response, the board restarts after about 1.5 seconds. Check `fw` after reconnecting. Acceptance of the image precedes the new firmware's boot checks.

**Back on after an update (0.6.0).** An update puts the board in standby. If it was on when the update began, it comes back on by itself, with the same input and volume, once the new firmware has passed its checks, about 5 seconds after it starts. It also comes back on if the transfer fails or stops. A board that was in standby stays there. The board does this once, so firmware that cannot start is rolled back and does not try again.

**Updates from a trusted computer (0.4.0).** A build can include the public key of one computer. That computer can start a transfer with 0x05 instead of 0x01, and nobody has to hold the buttons. The rest of the transfer is the same.

1. Send `{"cmd":"nonce"}`. The state then carries `nonce`, a 16-byte random number as 32 hex digits, new for every connection. No `nonce` means older firmware or a build that trusts no computer.
2. Sign these 68 bytes with ECDSA P-256 and SHA-256: the ASCII text `zboard_01 update`, the 16 bytes of the number, the 4-byte image length and the 32-byte image digest.
3. Send 0x05. It needs an ATT MTU of at least 104. Each connection allows one attempt.

**Signed releases (0.6.0).** Z_UI installs releases from GitHub by itself. The computer that holds the key signs each release once, so the signature covers no random number, and any phone can bring it. State has `rel` at `true` if the board can check it.

1. In the repository `sandgum/Triangulate-Zboard_01`, a firmware release has the tag `firmware-x.y.z`, for example `firmware-0.6.0`. Its text is the notes for the user. Its assets are `zboard_01.bin`, the image, and `zboard_01.json`:

   ```json
   {"version":"0.6.0","size":1879376,"sha256":"<64 hex digits>","signature":"<base64 of 64 bytes>"}
   ```

2. Check the image's length and SHA-256 against that file.
3. Send 0x06 with the image length, the digest and the signature, 101 bytes in all. It needs an ATT MTU of at least 104. The write fails if the signature is wrong. The signature is ECDSA P-256 with SHA-256 over these 53 bytes: the ASCII text `zboard_01 release`, the 4-byte image length and the 32-byte image digest.
4. Send the image with 0x02 and 0x03 as usual. The board refuses 0x03 unless the image's version is higher than the one it runs, compared as three numbers. That keeps an old release from being sent again. 0x01 and 0x05 can still install any version.

Without `rel`, use 0x01 and ask the user to hold the buttons.

The digest detects corruption. On its own it does not authenticate the publisher. With 0x01, the prototype permits custom firmware and relies on physical arming and a trusted phone and file. Treat the BLE control service as local and unauthenticated.
