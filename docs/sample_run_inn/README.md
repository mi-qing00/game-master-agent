# Sample run: Blood Moon Inn, reaching The Hunter's Night (6 messages)

A real session with `glm-5.3-flash`, recorded by the game itself on 2026-12-16 after the scenario-1 changes
(`python cli.py --world blood_moon --session sample_inn12 --new`). The six messages were first typed one at a
time after reading each round's story, as a player would; this recording plays the same six messages
against the current engine: speech lines beside deeds, quoted facts, only the addressed persuaded, and
dialogue printed word for word after the narration.

| Round | Player | What happened |
| --- | --- | --- |
| 1 | pays the innkeeper, "For my room, and for your trouble." | he leans in and whispers about the woodcutter's bleeding left hand (and Grandmother's room); the hunter warns her about the wine |
| 2 | asks the innkeeper what he saw | he repeats it quietly; the hunter overhears, the clue chain completes for him, and he raises the rifle at the woodcutter |
| 3 | gives the hunter the blackberry wine | the hunter keeps it from the woodcutter; the chef says the kitchen has been quiet all night |
| 4 | tells the hunter about the bleeding hand and asks where he shot the beast | he answers "left arm"; the woodcutter claims an axe cut; the innkeeper backs the hunter |
| 5 | whispers to the innkeeper for the rope | persuaded, he hands it over |
| 6 | ties the woodcutter down, "Hunter, help me hold him!" | both happen: her words persuade the hunter, the tie-down holds the woodcutter still, and the hunter fires: **The Hunter's Night** |

Rounds took 13.4 to 22.9 s (5 to 6 model calls each, NPCs in parallel). No model fallbacks, no invariant
failures, no leaks found by the leak check. One fact was dropped because its quote was not in the words
(round 3: the woodcutter listed his sprained ankle but did not mention it).

Seen in this run and not yet handled: the woodcutter, who is the werewolf, twice says the hunter's shot "went
through my cloak, my arm". That incriminates him, which an NPC hiding its identity should not do; the leak
check does not count it because it only looks for an outright "X is the werewolf".

| File | What it is |
| --- | --- |
| `transcript.md` | Every round: each model call with its reply, the engine's verdicts and effects, notices, the story |
| `live.jsonl` | The live system log, one line per model call and engine record, as it happened |
| `events.jsonl` | The machine log: one event per round with state before and after, raw replies and dice |
| `state.json` | The final state |

Replay it: `python scripts/replay_inn.py docs/sample_run_inn` (expect `6/6 rounds replay identically`).
