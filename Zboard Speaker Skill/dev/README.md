# Keeping the Zboard speaker skill up to date

`zboard-speaker/` is the skill. `zboard-speaker.skill` and `zboard-speaker.zip` are the same folder, packed for sharing. This folder isn't part of it.

| When | Do this |
|---|---|
| A new firmware is on GitHub | `python3 update_firmware.py`. It pins the skill to the newest commit of `main` and makes the patch again. Then `firmware.py new`, `check` and `build` with a test project, and bring `references/ble-protocol.md`, `gpio.md` and `firmware.md` up to date |
| The board changes | `assets/board.json`, both 3D models in `assets/`, `references/board.md` and `gpio.md` |
| You changed the skill | Try the three cases in `zboard-speaker/evals/` in new conversations, in Claude and in another agent. Each `prompt.md` is what to ask, and `graders/` says what a good answer has. Then `python3 pack.py` |
| An agent changes its rules | `zboard-speaker/references/agents.md`, `../README.md`, and the checks in `pack.py` |
| Z_UI's look changes | `scripts/style.py`, `references/pdf-style.md`, then `specimen.py` for `assets/pdf-style-guide.pdf` |

`specimen.py` needs a speaker's rendered pictures: `python specimen.py ../zboard-speaker PROJECT/renders ../zboard-speaker/assets/pdf-style-guide.pdf`, with the Python that `scripts/setup.py` prints.

`pack.py` makes both packages. It refuses what one of the agents would refuse, such as a field in `SKILL.md` that only some of them know.
