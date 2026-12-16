# Sample run: Blood Moon Inn, reaching The Hunter's Night (6 messages)

A real session with `glm-5.3-flash`, recorded by the game itself on 2026-12-16 after the engineering review fixes
(`python cli.py --world blood_moon --session sample_inn3 --new`). The six messages were first typed one at a
time after reading each round's story, as a player would; this recording plays the same six messages
against the engine with the review fixes.

| Round | Player | What happened |
| --- | --- | --- |
| 1 | pays the innkeeper | innkeeper: suspicious -> cooperative; he leans in to talk quietly |
| 2 | asks the innkeeper what he saw | he whispers that the woodcutter's left hand was dripping blood (he is cooperative toward the asker). The hunter overhears and demands to see the woodcutter's arm |
| 3 | gives the hunter the blackberry wine | hunter: suspicious -> cooperative. He believes what he overheard, the clue chain completes (credit to the innkeeper, whom he believed first), and he raises the rifle at the woodcutter |
| 4 | tells the hunter about the bleeding hand | the woodcutter claims an axe cut; the innkeeper and chef push back; the rifle stays on him |
| 5 | asks the innkeeper for the rope | the rope passes to her. The hunter twice tried to say guarded facts to the whole room; both replies were sent back and he passed the round (the D19 guard working, no leak) |
| 6 | ties the woodcutter down, hunter helping | held still, he cannot dodge; the hunter fires: **The Hunter's Night** |

Rounds took 11.0 to 19.6 s (4 to 6 model calls each, NPCs in parallel). One model fallback (round 5, above),
no invariant failures, no leaks found by the leak check.

| File | What it is |
| --- | --- |
| `transcript.md` | Every round: each model call with its reply, the engine's verdicts and effects, notices, the story |
| `live.jsonl` | The live system log, one line per model call and engine record, as it happened |
| `events.jsonl` | The machine log: one event per round with state before and after, raw replies and dice |
| `state.json` | The final state |

Replay it: `python scripts/replay_inn.py docs/sample_run_inn` (expect `6/6 rounds replay identically`).
