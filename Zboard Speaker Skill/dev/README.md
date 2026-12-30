# Keeping the Zboard speaker skill up to date

`zboard-speaker/` is the skill, and `zboard-speaker.skill` is the same folder packed for sharing. This folder isn't part of it.

| When | Do this |
|---|---|
| A new firmware is on GitHub | `python3 update_firmware.py`. It pins the skill to the newest commit of `main` and makes the patch again. Then `firmware.py new`, `check` and `build` with a test project, and bring `references/ble-protocol.md`, `gpio.md` and `firmware.md` up to date |
| The board changes | `assets/board.json`, both 3D models in `assets/`, `references/board.md` and `gpio.md` |
| You changed the skill | Try the three cases in `zboard-speaker/evals/` in new conversations. Each `prompt.md` is what to ask, and `graders/` says what a good answer has |
| Z_UI's look changes | `scripts/style.py`, `references/pdf-style.md`, then `specimen.py` for `assets/pdf-style-guide.pdf` |

`specimen.py` needs a speaker's rendered pictures: `python specimen.py ../zboard-speaker PROJECT/renders ../zboard-speaker/assets/pdf-style-guide.pdf`, with the Python that `scripts/setup.py` prints.

To pack it, ask Claude to package the skill, or zip the `zboard-speaker` folder without `evals/` and name it `zboard-speaker.skill`.
