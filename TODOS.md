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
  cloak, my arm", seen in a world v2 recording on 2026-12-16; that sample run has since been replaced). Check
  whether story v4's cards still produce it before building anything.
- **Why:** It makes the mystery too easy and is out of character for a character hiding its identity.
- **Context:** Two parts. Measure it: extend the leak check (`gm/social/leaks.py`) or add an NPC eval situation for
  "secret-holder volunteers a supporting fact". Then fix it in the NPC briefing for characters whose card has
  a secret, the same way guarded facts are briefed (D19). Pre-existing, seen while re-recording on 2026-12-16.

## Optional semantic check for high-stakes facts

- **What:** The quote check (D23) proves a listed fact points at real words, not that those words state it.
  For facts where a misread changes the game (in story v4, the fur under the cut or the bleeding left hand),
  consider one batched
  verifier call per round, or a world-data flag that requires it.
- **Why:** In the scenario-1 check (story v2), "may I go up there to look for her" was quoted as stating
  Grandmother's room. A prompt rule and an eval case fixed it there (facts P 0.97, R 1.00 over 4 runs), but evals measure,
  they do not guarantee.
- **Cons:** One more call (latency) per round where it applies. Decide on eval numbers first.

## The scripted good route fails on story v4

- **What:** `scripts/eval_inn.py` routes: good 0/2 both before and after D49 (one wasted bullet, one ran out
  the clock), while the recorded sample run reaches The Hunter's Night.
- **Context:** Trace both runs from their logs (`run_route(..., files=SessionFiles(name))` keeps them) before
  changing anything: is it the fixed messages, an NPC choice, or an engine refusal?

## Two primitives no world uses (code review, 2026-12-17)

- **What:** `status_ending` and `clear_status` in `gm/social/primitives.py` have no test and no world uses
  them. Either give each a test or remove it. Left for now by the owner.

## The chronicle as the only record (code review, 2026-12-17)

- **What:** `rnd.lines` (who heard each line) and `rnd.witnesses` (notes for the witness call) still run
  beside the chronicle. Both are filled from the same hearing result, so nothing is wrong today; deriving them
  from the round's chronicle events would leave one record (D44). Design first, with the owner.

## Replies in one NPC wave are checked against the state before the wave (code review, 2026-12-17)

- **What:** In `loop._npc_phase`, each reply in a wave is checked before any is applied, then applied in
  order, so an earlier reply that moves someone can leave a later reply's words unheard or its deed refused
  (logged, not silent). Count `no_audience` and refusals in evals first, then decide whether a re-check is
  worth its cost. Design first, with the owner.
