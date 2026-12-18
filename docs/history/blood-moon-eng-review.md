# Engineering review: blood-moon branch

> **Historical record:** the engineering review of the first build (2026-12-16). Its fixes are logged as "Review fixes" and D30 in the decision log. Kept as written. The current documents are in
> [docs/README.md](../README.md), and every decision since is in [decisions.md](../decisions.md).

Reviewed 2026-12-16 at commit `bdc002e` against `main` (74 files, +14k lines). Scope was accepted as set by
the brief (D1). Each finding below was quoted from the code before it was reported. Decisions D1 to D15 here
are this review's questions, not the D1 to D19 in `blood-moon-decisions.md`.

## What already exists (reused, not rebuilt)

- `gm/llm.py` (Zhipu client), `gm/storage.py` and `gm/live.py` (session files, live log), dice: reused by
  the social loop.
- The v5 goblin engine: the goblin world is declared as data commands that wrap the v5 tools (shallow; see
  TODOS.md).
- One round's data flow is diagrammed in README "Blood Moon Inn > One round".

## NOT in scope

- Cutting brief features (kitchen lure, routines, wild_accusation, one-werewolf call): built and tested; D1
  kept scope.
- Rebuilding the goblin world from primitives: deferred to TODOS.md (D15).
- Distribution: still a CLI run from the repo; nothing new to ship.

## Implementation Tasks

Synthesized from this review's findings. Each task derives from a specific finding.

- [x] **T1 (P1, human: ~2h / CC: ~10min)**: engine scoring. Pay the clue bonus on "believe", once per
  (listener, speaker, fact), with `cause=fact`.
  - Surfaced by: outside voice #1, D8. `gm/social.py:350-353` pays `appraise(..., Detector.CLUE, ...,
    cause=claim.id)` on hearing; a doubted clue repeated pays again; exposure never undoes it.
  - Files: `gm/social.py`, `tests/test_social_engine.py`
  - Verify: tests "repeated doubted clue pays nothing", "exposed clue bonus is undone"; `pytest -q`
- [x] **T2 (P1, human: ~half day / CC: ~20min)**: guarded facts. Measure and block guarded-fact leaks.
  - Surfaced by: outside voice #5, D10. `gm/leaks.py:48` skips facts the speaker holds;
    `gm/conversations.py` delivers words after dropping a guarded fact id.
  - Files: `gm/leaks.py`, `gm/conversations.py`, tests
  - Verify: a guarded fact said to an untrusted listener is flagged by `check_round`, and the listener's
    memory gets no words
- [x] **T3 (P1, human: ~1h / CC: ~5min)**: loop. Freeze `addressed_by` per job and use it for both the check
  and the apply.
  - Surfaced by: Architecture, D2. `gm/loop.py:187-197` recomputes `addressed_by` after earlier replies in
    the wave.
  - Files: `gm/loop.py`, `tests/test_social_loop.py`
  - Verify: two-talkers-in-one-wave test; replay of `docs/sample_run_inn` still 6/6
- [ ] **T4 (P2, human: ~2h / CC: ~10min)**: conversations. One `audience()` function for speak,
  default_audience and the reply check; delete `told_by_reply`.
  - Surfaced by: Code quality, D4.
  - Files: `gm/conversations.py`, `gm/social_engine.py`, `gm/social_prompts.py`
  - Verify: parity test for shout, named and default cases
- [ ] **T5 (P2, human: ~half day / CC: ~20min)**: world data. Move status words, the vulnerable-status list
  and the interpreter examples into `data/blood_moon.json`; regenerate schemas.
  - Surfaced by: Architecture, D3. `gm/social_prompts.py:61-64, 163-173, 329`.
  - Files: `gm/models/social.py`, `gm/social_prompts.py`, `data/blood_moon.json`, `schemas/`
  - Verify: test that the words come from the world file; `python scripts/export_schemas.py`
- [ ] **T6 (P2, human: ~half day / CC: ~25min)**: harness. Round time budget, retry skipped when late,
  `retry_skipped` logged and obeyed on replay; client timeout = call timeout with `max_retries=0`.
  - Surfaced by: Performance D7, revised by D9 and D11. `gm/harness.py:84-88`, `gm/llm.py:62`.
  - Files: `gm/harness.py`, `gm/llm.py`, `gm/loop.py`, `gm/models/social.py` (rules), tests
  - Verify: slow fake client test; replay test with a skipped retry
- [ ] **T7 (P2, human: ~1h / CC: ~5min)**: NPC prompt. Always show a due aim in `npc_user`.
  - Surfaced by: outside voice #4, D12.
  - Files: `gm/social_prompts.py`, `tests/test_social_loop.py`
  - Verify: addressed woodcutter in round 8 still sees the stair-key aim
- [ ] **T8 (P2, human: ~1h / CC: ~5min)**: persuasion. "Sounds believable" note only on the persuader's
  claims.
  - Surfaced by: outside voice #6, D13. `gm/social_prompts.py:286`.
  - Files: `gm/social.py`, `gm/social_prompts.py`, tests
  - Verify: two speakers, one persuasion, note on one claim only
- [ ] **T9 (P2, human: ~1 day / CC: ~30min)**: tests. Cover the leak checker, eval scorers, CLI loop and
  `replay_inn.py` exit code; stop flagging repeats of doubted claims.
  - Surfaced by: Tests, D6.
  - Files: `tests/test_social_evals.py` (new), `tests/test_social_loop.py`, `gm/leaks.py`
  - Verify: `pytest -q`
- [ ] **T10 (P2, human: ~2h + run / CC: ~10min + run)**: evals. hold_fire_free requires an action; chaos
  is reported as endings only; per-case pass fractions; playthroughs run one at a time; re-run and update
  the README numbers.
  - Surfaced by: outside voice #3 and #7, D11 and D14.
  - Files: `gm/social_evals.py`, `scripts/eval_inn.py`, `README.md`
  - Verify: `python scripts/eval_inn.py --runs 3 --route-runs 2`
- [ ] **T11 (P3, human: ~15min / CC: ~2min)**: cleanup. Delete the self-assignment at `gm/loop.py:200` and
  `kept_facts`.
  - Surfaced by: Code quality, D5.

## Failure modes

| New codepath | Realistic failure | Test | Handled | User sees |
| --- | --- | --- | --- | --- |
| NPC reply check vs apply | listeners change mid-wave, guarded words go out | no (T3) | partly | silent spoiler: **critical gap** until T2/T3 |
| Clue detector | repeated doubted clue farms trust | no (T1) | no | silent: **critical gap** until T1 |
| Model call | slow API, chained timeouts | yes | default reply | frozen terminal up to ~150 s (T6) |
| Leak checker | misses guarded-fact leaks | no (T2) | no | wrong eval numbers |
| Replay | timing-dependent retry | no (T6) | n/a | "state_after differs" |
| Persuasion note | wolf's claim believed via the player's roll | no (T8) | no | silent, odd NPC belief |

## Worktree parallelization

| Step | Modules touched | Depends on |
| --- | --- | --- |
| T1, T8 | gm/social.py, gm/social_prompts.py | none |
| T2, T3, T4 | gm/conversations.py, gm/loop.py, gm/leaks.py | none |
| T5, T7 | gm/models, gm/social_prompts.py, data/ | none |
| T6 | gm/harness.py, gm/llm.py | none |
| T9, T10 | tests/, gm/social_evals.py, scripts/ | T1 to T8 |

Lane A: T1 then T8. Lane B: T3, T4 then T2. Lane C: T5 then T7. Lane D: T6. Then T9 and T10 last.
Conflict flag: lanes A, C and D all touch `gm/social_prompts.py` (and D's T6 touches `gm/models` with C);
run them one after another unless they're split carefully. Practical choice tonight: sequential.

## Completion summary

- Step 0: scope accepted as-is
- Architecture: 2 issues (D2, D3)
- Code quality: 2 issues (D4, D5)
- Tests: diagram produced, 5 gaps (D6)
- Performance: 1 issue (D7)
- Outside voice: ran (Claude subagent; Codex not installed). 7 findings; 2 cross-model tensions resolved
  (D9 changed D7, D10 widened D6); 5 new findings accepted (D8, D11 to D14)
- NOT in scope, What already exists: written
- TODOS.md: 1 item proposed, added
- Failure modes: 2 critical gaps (T1, T2/T3)
- Lake score: 14/14 recommendations chose the complete or recommended option

## GSTACK REVIEW REPORT

| Review | Runs | Status | Findings |
| --- | --- | --- | --- |
| Eng review (DIFF) | 1 | issues_open | 12 (2 arch, 2 quality, 5 test gaps, 1 perf, plus 7 outside voice; overlaps merged into 11 tasks) |
| Outside voice (Claude subagent) | 1 | issues_found | 7, all confirmed or reasoned; 2 tensions resolved by the user |

VERDICT: NOT READY TO SHIP at review time. Update 2026-12-16: T1, T2 and T3 are done (331 tests, sample run
re-recorded and replaying 6/6). Re-recording also found D20 (manner applied to the move), fixed. The P2 tasks
T4 to T10 and P3 T11 remain.

NO UNRESOLVED DECISIONS
