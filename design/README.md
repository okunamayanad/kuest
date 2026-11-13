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
