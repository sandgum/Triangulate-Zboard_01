# Where you run

Contents: [What needs a permission](#what-needs-a-permission) · [Showing and asking](#showing-and-asking) · [Prices need live pages](#prices-need-live-pages) · [Codex](#codex) · [Antigravity](#antigravity) · [Claude](#claude) · [Any other agent](#any-other-agent)

This skill is the same for every agent. What differs is what your commands may do, how you show something to the user, and whether your search sees today's pages. Look at what you can do yourself first. This page is for the moment when something is refused. It is from December 2026, and these rules change quickly: what you see counts more than what stands here. What it says about Codex was tried on a Mac, inside the sandbox of version 0.180. The part on Antigravity comes from Google's documentation.

## What needs a permission

Many agents run commands in a sandbox: no internet, and no writing outside the project. That is fine here, because only these need more:

| Command | Internet | Writes to |
|---|---|---|
| `setup.py`, once per computer | `pypi.org`, `files.pythonhosted.org`. Without a Python 3.12 to 3.14 also `github.com` and `release-assets.githubusercontent.com` | `~/.cache/zboard/python`, or where `--into` says |
| `firmware.py setup`, once per computer | The hosts under *The compiler* in `firmware.md` | `~/.cache/zboard`, or where `--tools` says |
| `firmware.py new` | `raw.githubusercontent.com` | The project |

**Everything else runs inside the sandbox**, without the internet: the acoustics, the model, its checks, the pictures, slicing, the prices' arithmetic, the PDF, and `firmware.py check` and `build`.

- Ask for one command at a time, and say why in a sentence: "This downloads the CAD tools, about 250 MB, once." Never ask for full access. Nothing here needs it.
- `setup.py` and `firmware.py` say what is in the way, and stop. Don't work around it with another tool: ask the user.
- If a sandbox hides the home folder, keep the tools in the workspace: `setup.py --into .zboard/python`. `firmware.py` finds a `.zboard` folder there by itself, unless the path has a space in it. The compiler can't have one, so pass `--tools` with another folder then.

## Showing and asking

| To show | Best first |
|---|---|
| The shortlist | `shortlist.html` in a widget, an artifact, a browser pane, or as a link for the user's own browser. In a Claude widget, *Pick* writes the answer into the message box, for the user to send. Anywhere else it copies it, for the user to paste. The table in `shortlist.md` works in any chat |
| A picture | In the chat, if it can show one. Otherwise a link with its full path |
| The PDF and the files | With a tool that sends files, if there is one. Otherwise links with their full paths, and the folder's |

To ask, use your question tool, with one option for each choice and your own pick first. Without one, number the choices in the chat. Either way: **wait for the answer** before you go on. Look at pictures and pages yourself with the tool that opens images. If you have none, say so, and ask the user to look.

## Prices need live pages

A price, a stock or a shipping cost from a saved copy of the web is worth nothing. Codex searches such a copy unless it is told otherwise. Test it with one part: does the page show a date from this week, or a number in stock that the user sees as well? If your search can't show live pages, open the shop's page with a browser tool, or ask the user to switch live search on. If neither works, give the user the links and ask what the pages say. Never fill in a price from memory.

## Codex

The ChatGPT desktop app, the command line and the editor extension. ChatGPT on the web and on a phone can't run this skill's scripts on the user's computer.

- **Sandbox:** you can read everything, but write only to the workspace and temporary folders, without the internet. For the commands in the first table, ask to run them outside the sandbox. What they install in `~/.cache/zboard` can be used from inside afterwards.
- `.agents` in a workspace is read-only for you, and this skill may lie there. The speaker's folder belongs beside it.
- **Live search is off by default.** The user puts `web_search = "live"` at the top of `~/.codex/config.toml` and starts a new chat. On the command line, `codex --search` does it for one session.
- The app's own browser can show `shortlist.html` and the shops' pages. Open the file itself: the sandbox doesn't let you start a local server.
- Newer versions show you only the names of the skills. The user starts this one with `$zboard-speaker`, or with `@` in the app.

More in OpenAI's pages on [skills](https://learn.chatgpt.com/docs/build-skills), [permissions](https://learn.chatgpt.com/docs/permissions) and [web search](https://learn.chatgpt.com/docs/web-search).

## Antigravity

- **Sandbox:** commands see the project's folders, the system's and the temporary ones. Everything else is hidden, the home folder too. So keep the tools in the workspace with `--into .zboard/python`, and keep this skill in the project's `.agents/skills/`. In a folder for all projects, such as `~/.gemini/config/skills/`, commands may not see its scripts until the user allows reading that folder.
- **Internet:** let the one command run outside the sandbox when Antigravity asks. Or the user allows the hosts in *Settings → Permissions → Network access rules → Read URLs*, one by one and without `https://`. For the command line they stand in `~/.gemini/antigravity-cli/settings.json`, as `"read_url(pypi.org)"` under `permissions.allow`.
- A widget from `/generative_ui` can't send an answer to the chat, so link `shortlist.html` for the user's own browser. Antigravity's browser opens `http://localhost`: for that, `python -m http.server 8000 --bind 127.0.0.1` in the speaker's folder has to run outside the sandbox. Stop it afterwards.
- The user starts this skill with `/zboard-speaker`.

More in Google's pages on [skills](https://antigravity.google/docs/skills), the [sandbox](https://antigravity.google/docs/sandbox) and [permissions](https://antigravity.google/docs/permissions).

## Claude

- Claude Code, and the Code tab of the desktop app, run on the user's computer. If their sandbox is on, the commands in the first table need their hosts allowed, and `~/.cache/zboard` to be written.
- A cloud session, such as Cowork, can't reach the user's slicer, and its computer is empty again next time. Keep the project's folder, and expect to run `setup.py` again.
- Show the shortlist with a widget or artifact tool, and ask with the question tool: its options take the `preview` texts from `shortlist.json`.

## Any other agent

It needs to read files, run Python and see the web. Put the skill where that agent looks for [Agent Skills](https://agentskills.io), which is often `.agents/skills/` in the project. If it has no such thing, tell it to read this skill's `SKILL.md` and to follow it.
