# TDD on Rails

English | [繁體中文](README.zh-TW.md)

A Ruby on Rails TDD workflow for Claude Code, backed by a completion checklist that a script enforces. If the tests haven't run, the UI hasn't been checked, or lint fails, the AI can't claim it's done and can't open a PR.

> The workflow instructions (`SKILL.md`) and the checklist messages are written in Traditional Chinese. Claude is told to reply in your language, but messages printed by the scripts are still in Chinese.

## Quick install

```bash
git clone https://github.com/larrylai1993/tdd-on-rails.git ~/.claude/skills/tdd-on-rails
python3 ~/.claude/skills/tdd-on-rails/install.py
```

Then start a new Claude Code session and type:

```
/tdd-on-rails Let users filter the order list by date
```

The second command adds one hook to `~/.claude/settings.json` that runs the check before a PR is opened. It backs up the file first, leaves your other settings alone, and is safe to run more than once.

For Rails projects only. The workflow assumes RSpec, RuboCop, and Rails migrations.

You need `git`, Python 3.9+, and the [GitHub CLI](https://cli.github.com/) 2.99.0+ (for uploading screenshots with `gh pr create --attach`). It has only been used on macOS, and Windows is not supported.

| To | Run |
|---|---|
| Update | `git -C ~/.claude/skills/tdd-on-rails pull` |
| Uninstall | `python3 ~/.claude/skills/tdd-on-rails/install.py --uninstall`, then delete the folder |

## How it works

1. **Agree on the spec.** The AI asks about edge cases, writes a table of cases, and waits for your approval. This is the step most worth your time.
2. **Write tests and code separately.** Two AI agents that can't see each other's work write the tests and the implementation, so the tests don't just mirror the code. Small fixes take a shorter path without the split.
3. **Break it on purpose.** The code is broken in several places to confirm that the tests really fail.
4. **Use the real UI.** The AI clicks through the feature and takes screenshots.
5. **Open a PR.** Only when you ask, with the screenshots in the description.

## What the checklist requires

| Item | Passes when |
|---|---|
| Tests | Nothing fails, and RSpec ran at least 1 example |
| Lint | No offenses. If the project uses Pronto, it must be Pronto |
| Breaking on purpose | At least 1 break, and every break made a test fail |
| Screenshots | The files exist and are newer than the code |
| Case table | Every row has written evidence |
| PR (once opened) | The description has images, and the PR matches your local code |

- Changing the code invalidates earlier results, so those checks have to be redone.
- The AI can skip an item it can't do, but it must give a reason, and the reason is shown to you directly.
- Only work that uses this skill is checked. Normal conversations aren't affected.

To see the current progress, run this inside your project:

```bash
python3 ~/.claude/skills/tdd-on-rails/scripts/gate.py status
```

## Personal settings (optional)

When the spec is ready, the AI asks whether to save it as a note. You can say no.

To stop being asked, or to add your team's own rules, create a `local.md` in this folder and write them in plain language. Git ignores it, and updates won't overwrite it:

```markdown
- Save plans in ~/notes/plans/, named "<ticket> <plan name>"
- Write commit messages in English
- For UI checks, start the server with bin/dev on port 3100
```

## What it can't catch

- The AI writes the case evidence itself, and the script can't judge what a screenshot shows. A person still needs to look at both.
- After `/resume` or `/clear`, the check before replies stops working until you invoke the skill again. The PR check still works.
- Claude Code lets the AI stop after 8 blocks in a row.
- Only `gh pr create` is blocked. Opening a PR from the website is not.
- If the check script itself fails, it lets the action through and shows a message.

## After changing `gate.py`

```bash
python3 -B scripts/test_gate.py
```
