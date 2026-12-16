# TODOS

## Rebuild the goblin world from the social engine's primitives

- **What:** Replace the goblin world's data commands, which today wrap the v5 Python tools through the
  `v5_tool` effect (decision D1 in `docs/briefs/blood-moon-decisions.md`), with real requirement/effect
  primitives.
- **Why:** The brief's C1 asks for the goblin world to be re-expressed as commands. Today that is shallow: the
  commands are declared in `data/world.json`, but each one calls `gm/tool_engine/tools/*`. "One engine, two worlds" is
  only half true.
- **Pros:** One engine for both worlds; `gm/tool_engine/` can retire, with its tools and dispatch.
- **Cons:** Needs new primitives (combat with initiative and HP, a hidden monster that chases, a gate that
  blocks sight). The goblin regression (`scripts/play_scripted.py` output) must stay identical. About a day
  of human work, about 40 min with Claude Code.
- **Context:** Start from the `commands` block in `data/world.json` and the `v5_tool` marker effect in
  `gm/social/primitives.py`. Diff the scripted demo's output before and after, as was done for D1.
- **Depends on / blocked by:** Nothing. Best done after the 2026-12-17 hand-in.

## NPCs that hide something should not incriminate themselves

- **What:** The werewolf NPC sometimes volunteers incriminating details ("the hunter's shot went through my
  cloak, my arm" in `docs/sample_run_inn/`, rounds 2 to 4).
- **Why:** It makes the mystery too easy and is out of character for a character hiding its identity.
- **Context:** Two parts. Measure it: extend the leak check (`gm/social/leaks.py`) or add an NPC eval situation for
  "secret-holder volunteers a supporting fact". Then fix it in the NPC briefing for characters whose card has
  a secret, the same way guarded facts are briefed (D19). Pre-existing, seen while re-recording on 2026-12-16.

## Optional semantic check for high-stakes facts

- **What:** The quote check (D23) proves a listed fact points at real words, not that those words state it.
  For facts where a misread changes the game (the room the werewolf is looking for), consider one batched
  verifier call per round, or a world-data flag that requires it.
- **Why:** In the scenario-1 check, "may I go up there to look for her" was quoted as stating Grandmother's
  room. A prompt rule and an eval case fixed it there (facts P 0.97, R 1.00 over 4 runs), but evals measure,
  they do not guarantee.
- **Cons:** One more call (latency) per round where it applies. Decide on eval numbers first.
