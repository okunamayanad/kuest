# AGENTS.md

kuest shows each Linux app window as its own native Meta Quest 3 window. KDE Plasma (KWin) does the compositing, Horizon OS does the 3D window management, and **we only build the bridge.**

## Read first
1. [`design/design.md`](design/design.md): what's decided. **This is the source of truth.**
2. [`design/ideas/`](design/ideas/): proposals that aren't decided yet.
3. [`design/research/`](design/research/): facts with sources.

## Rules
- **Don't build what KDE or Meta already do.** If a feature looks like compositor or VR window-manager work, stop and check `design.md`.
- **Don't change decisions on your own.** If your work needs a new design decision, stop and report the options. Don't pick one yourself.
- **Keep `design/` up to date:**
  - New research → `design/research/YYYY-MM-DD-topic.md`, with a source and a tag (CONFIRMED / REPORTED / TESTED / UNKNOWN) on every claim.
  - New idea → its own file in `design/ideas/`.
  - Only decided things go in `design.md`.
- **`design/` is an Obsidian vault.** Start new notes from `design/templates/`, and fill in the frontmatter (`type`, `status`, `date`, `tags`, `evidence`). Keep links as relative Markdown links (`[text](file.md)`), not `[[wikilinks]]`, so they still work on GitHub.

## Proving your work
Tests alone are not proof. **You must be able to *see* the change working.**
- **Quest connected over adb:** test on the real headset.
- **No Quest connected:** if your change affects anything the headset shows or does (the Quest app, the capture → encode → network → decode path, or input from the Quest), **stop and tell the user** that no Quest is connected. Don't continue unless they tell you to.
- **PC-only changes** (e.g. the KWin script) can be shown with screenshots of the PC desktop.
- There is **no desktop client**. Don't build one.
- Attach **screenshots and/or video** of real apps doing real work to the PR.

## Merging
**No merge without a Quest test and proof.** Before merging, every PR is tested on a real Quest 3 and the proof is attached to the PR.

## Commits
- Each agent commits the changes it makes before handing work back.
- Use a short, descriptive commit message that explains the change.
- Leave unrelated changes and temporary files, such as logs, out of the commit.
