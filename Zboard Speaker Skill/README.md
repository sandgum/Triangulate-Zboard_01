# Zboard speaker skill

Design your own speaker around the Zboard_01, together with an AI agent. It finds drivers at today's prices where you live, calculates the box, models the enclosure for your 3D printer or for wood, and writes a build guide with a parts list and a picture of every step. If you want more from the board, it writes custom firmware that still works with Z_UI.

One folder works in Claude, ChatGPT Codex, Google Antigravity and other agents that know [Agent Skills](https://agentskills.io).

## Install

Ask your agent:

```
Install the skill "Zboard Speaker Skill/zboard-speaker" from https://github.com/sandgum/Triangulate-Zboard_01
```

Or do it by hand. `zboard-speaker.zip` holds one folder, `zboard-speaker`. Unpack it here:

| Agent | For one project | For all of them | Start it with |
|---|---|---|---|
| Claude Code | `.claude/skills/` | `~/.claude/skills/` | `/zboard-speaker` |
| Codex, in the ChatGPT desktop app, the command line or an editor | `.agents/skills/` | `~/.agents/skills/` | `$zboard-speaker`, or `@` in the app |
| Antigravity | `.agents/skills/` | `~/.gemini/config/skills/`, but its sandbox may hide the skill's programs there | `/zboard-speaker` |
| Another agent | Often `.agents/skills/` | See its manual | Its name |

In the Claude app, upload the zip where you manage your skills, or open `zboard-speaker.skill`, which holds the same. ChatGPT on the web and on a phone can't use the skill, because it runs programs on your computer.

## The first time

- **It installs its tools once**, a download of about 250 MB. In Codex and Antigravity the agent asks to run that command outside the sandbox. Custom firmware needs a compiler too, for which it asks you separately. Nothing needs full access.
- **Codex needs live search for real prices.** It searches a saved copy of the web unless you put `web_search = "live"` at the top of `~/.codex/config.toml` and start a new chat.

## If you are an agent

Were you asked to install this? Copy the folder `zboard-speaker` as a whole, and keep its name: its instructions have to end up at `zboard-speaker/SKILL.md`, in the folder that the table names for you. Leave out `example/` and `dev/`. Then tell the user how to start it.

## What is here

| | |
|---|---|
| `zboard-speaker/` | The skill |
| `zboard-speaker.zip`, `zboard-speaker.skill` | The same, packed |
| `example/` | A speaker made with it, with its guide |
| `dev/` | How to keep the skill up to date |

Its programs were tried on a Mac, by themselves and inside Codex's sandbox. What it says about Antigravity comes from Google's documentation, and nobody has tried it there yet.
