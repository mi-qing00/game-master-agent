# TODOS

## Rebuild the goblin world from the social engine's primitives

- **What:** Replace the goblin world's data commands, which today wrap the v5 Python tools through the
  `v5_tool` effect (decision D1 in `docs/briefs/blood-moon-decisions.md`), with real requirement/effect
  primitives.
- **Why:** The brief's C1 asks for the goblin world to be re-expressed as commands. Today that is shallow: the
  commands are declared in `data/world.json`, but each one calls `gm/tools/*`. "One engine, two worlds" is
  only half true.
- **Pros:** One engine for both worlds; `gm/tools/*` and `gm/engine.py`'s tool dispatch can retire.
- **Cons:** Needs new primitives (combat with initiative and HP, a hidden monster that chases, a gate that
  blocks sight). The goblin regression (`scripts/play_scripted.py` output) must stay identical. About a day
  of human work, about 40 min with Claude Code.
- **Context:** Start from the `commands` block in `data/world.json` and the `v5_tool` marker effect in
  `gm/primitives.py`. Diff the scripted demo's output before and after, as was done for D1.
- **Depends on / blocked by:** Nothing. Best done after the 2026-12-17 hand-in.
