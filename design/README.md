---
type: index
---
# design/

Design notes for kuest. No code lives here.

| Path | What goes in it |
|---|---|
| [`design.md`](design.md) | **The current state of the project.** Only decisions that are actually made. If it's not decided, it doesn't go here. |
| [`ideas/`](ideas/) | Proposals, open options and deferred features. One idea per file. When an idea is decided, move its result into `design.md` and mark the idea file as `Status: decided`. |
| [`research/`](research/) | What we looked up or tested, with sources. One topic per file, named `YYYY-MM-DD-topic.md`. Research is facts, not decisions. |

## Rules
- `design.md` wins. If an idea or research file disagrees with it, `design.md` is the truth.
- Every research claim has a source link and a confidence tag:
  - **CONFIRMED**: official docs or source code
  - **REPORTED**: news, community or vendor claims
  - **TESTED**: we tried it ourselves on real hardware
  - **UNKNOWN**: not established yet
- Keep it short and scannable.

## Using it in Obsidian
This folder is an Obsidian vault. In Obsidian, choose **Open folder as vault** and pick `design/`.

| File | What it shows |
|---|---|
| [`ideas.base`](ideas.base) | Every idea, grouped by status (proposed / decided / deferred) |
| [`research.base`](research.base) | Every research note and experiment, newest first. The **Has unknowns** view lists notes with UNKNOWN claims. |
| [`map.canvas`](map.canvas) | `design.md`, the ideas and the research, with arrows for links between them |
| [`templates/`](templates/) | Starting points for a new idea or research note |

### Note properties
Every note starts with frontmatter:

| Property | Used on | Values |
|---|---|---|
| `type` | all notes | `design`, `index`, `idea`, `research`, `experiment` |
| `status` | ideas | `proposed`, `decided`, `deferred` |
| `decided` | decided ideas | date |
| `date` | research, experiments | date |
| `evidence` | research | the confidence tags used in the note: `confirmed`, `reported`, `tested`, `unknown` |
| `tags` | all except index | `kwin`, `quest`, `horizon-os`, `capture`, `input`, `video`, `performance`, `window-management`, `cursor`, `agent-tooling`, `prior-art`, `tech-stack`, `text` |

### Links
- Use relative Markdown links (`[text](file.md)`), not `[[wikilinks]]`, so links still work on GitHub. The vault is set up to write them this way.
- When an idea's status changes, update both the `status` property and the `**Status:**` line.
