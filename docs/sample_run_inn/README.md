# Sample run: Blood Moon Inn, reaching The Hunter's Night (6 messages)

A real session with `glm-5.3-flash`, recorded by the game itself on 2026-12-16
(`python cli.py --world blood_moon --session sample_inn --new`). Each message was typed after reading the
previous round's story, as a player would.

| Round | Player | What happened |
| --- | --- | --- |
| 1 | pays the innkeeper | innkeeper: suspicious -> cooperative. The hunter warns "nobody drinks that wine" but keeps the reason to himself (guarded, D19) |
| 2 | asks the innkeeper what he saw | he whispers the woodcutter's left hand was dripping blood (shared because he is cooperative toward the asker) |
| 3 | gives the hunter the blackberry wine | hunter: suspicious -> cooperative; he raises the rifle at the woodcutter |
| 4 | tells the hunter about the bleeding hand | the hunter holds the woodcutter at gunpoint; the woodcutter claims an axe cut and blames the chef |
| 5 | asks the innkeeper for the rope | persuasion lands (d20 18 + 1 vs a cooperative listener); the rope passes to her |
| 6 | ties the woodcutter down, hunter helping | held still, he cannot dodge; the hunter fires: **The Hunter's Night** |

Rounds took 11.4 to 19.3 s (5 to 6 model calls each, NPCs in parallel). No fallbacks, no invariant
failures, no leaks found by the leak check.

| File | What it is |
| --- | --- |
| `transcript.md` | Every round: each model call with its reply, the engine's verdicts and effects, notices, the story |
| `live.jsonl` | The live system log, one line per model call and engine record, as it happened |
| `events.jsonl` | The machine log: one event per round with state before and after, raw replies and dice |
| `state.json` | The final state |

Replay it: `python scripts/replay_inn.py docs/sample_run_inn` (expect `6/6 rounds replay identically`).
