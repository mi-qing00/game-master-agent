# Sample run: Blood Moon Inn, reaching The Hunter's Night (6 messages)

A real session with `glm-5.3-flash`, recorded on 2026-12-16 after the review fixes (D30, D31). The six
messages were first typed one at a time after reading each round's story, as a player would; this recording
plays the same six messages against the current engine: speech lines beside deeds, a tone per line, one
persuasion roll per listener per round, quoted facts, and dialogue printed word for word after the
narration, her own lines included.

| Round | Player | What happened |
| --- | --- | --- |
| 1 | pays the innkeeper, "For my room, and for your trouble." | he hands over the spare key and whispers about the woodcutter's bleeding left hand (and Grandmother's room); the woodcutter begs for the wine; the hunter warns her off |
| 2 | asks the innkeeper what he saw | persuaded, but he says nothing more aloud with the others listening; the hunter raises the rifle at the woodcutter, who points at the chef |
| 3 | gives the hunter the blackberry wine | the hunter keeps it corked and says he shot the beast in the left arm; the innkeeper defends the woodcutter |
| 4 | tells the hunter about the bleeding hand and asks where he shot the beast | "Left arm"; the woodcutter blames his axe; the innkeeper calls it slander and the hunter turns the rifle on him |
| 5 | whispers to the innkeeper for the rope | persuaded, he hands it over and repeats what he saw, quietly |
| 6 | ties the woodcutter down, "Hunter, help me hold him!" | both happen: her words persuade the hunter, the tie-down holds the woodcutter still, and the hunter fires: **The Hunter's Night** |

Rounds took 12.7 to 19.5 s (5 to 6 model calls each, NPCs in parallel). No model fallbacks, no invariant
failures, no leaks found by the leak check. One fact was dropped because its quote was not in the words
(round 5: the chef listed the quiet kitchen but did not say it).

Seen in this run and not yet handled: the woodcutter, who is the werewolf, explains his bleeding hand as "my
own axe" and keeps pointing at the chef. That is in character; the earlier run's self-incrimination ("went
through my cloak, my arm") did not recur here, but it is still only caught by the TODO in TODOS.md.

| File | What it is |
| --- | --- |
| `transcript.md` | Every round: each model call with its reply, the engine's verdicts and effects, notices, the story |
| `live.jsonl` | The live system log, one line per model call and engine record, as it happened |
| `events.jsonl` | The machine log: one event per round with state before and after, raw replies and dice |
| `state.json` | The final state |

Replay it: `python scripts/replay_inn.py docs/sample_run_inn` (expect `6/6 rounds replay identically`).
