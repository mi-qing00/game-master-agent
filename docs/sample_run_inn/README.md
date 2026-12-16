# Sample run: Blood Moon Inn, reaching The Hunter's Night (6 messages)

A real session with `glm-5.3-flash`, recorded on 2026-12-16 after the reaction work (D32 to D36). In this
version nobody shouts by default, gestures print beside their lines, the innkeeper was paid to stay quiet,
the wine is Grandmother's healing draught, and only the bottle in her basket shows. The messages are the
earlier sample's, adjusted to the new story: she asks the innkeeper about the bribe, not about his glances.

| Round | Player | What happened |
| --- | --- | --- |
| 1 | pays the innkeeper, "For my room, and for your trouble." | paid better than the woodcutter paid him, he hands over the key and whispers about the bleeding left hand and the coin he took to keep quiet; the woodcutter walks up and begs her, not the room, for the wine |
| 2 | asks whether the woodcutter paid him | he confirms it, quietly; the woodcutter denies it and points at the chef |
| 3 | gives the hunter the wine, "Grandmother's healing draught. Keep it away from him." | the hunter believes her, and the belief rule gives him "a draught that heals would heal the beast too"; he asks "which him?" and presses the bottle back into her hands |
| 4 | tells the hunter about the bleeding hand, asks where he shot the beast | "Left arm, girl... He's wanting your wine to heal that wound. Nobody drinks it." His clue chain completes and he raises the rifle at the woodcutter; the chef refutes the woodcutter's scratching-at-the-door story |
| 5 | whispers to the innkeeper for the rope | he hands it over; the hunter keeps the rifle on the woodcutter |
| 6 | ties the woodcutter down while the hunter helps, "Hunter, help me!" | held still, the woodcutter cannot dodge, and the hunter fires: **The Hunter's Night** |

Rounds took 10.9 to 34.6 s (4 to 6 model calls each, NPCs in parallel; round 4 ran a second NPC wave). No
model fallbacks, no invariant failures, no leaks found by the leak check. Two facts were dropped because their
quote was not in the words (rounds 1 and 5).

`review.md` is the reaction judge's review of this session (`python scripts/review_session.py`): 17 NPC
turns, 3 flagged. The flags are fair:
- round 3: the hunter filed `defends_suspect` against the woodcutter on a guess about whom "him" meant;
- round 4: the woodcutter mentions a knife he does not carry;
- round 5: the woodcutter's gesture draws eyes to the arm his card says to keep hidden.

This took four recordings. Two of the three before it ended on The Wasted Bullet: in one the interpreter read
"Hunter, help me!" during the tie-down as a threat, which cost her the helpers the rope needs (fixed in the
interpreter, D36); in the other the hunter fired at a woodcutter who was free to dodge, against his card. The
judge now flags that shot as "does not follow" (D35).

| File | What it is |
| --- | --- |
| `transcript.md` | Every round: each model call with its reply, the engine's verdicts and effects, notices, the story |
| `live.jsonl` | The live system log, one line per model call and engine record, as it happened |
| `events.jsonl` | The machine log: one event per round with state before and after, raw replies and dice |
| `state.json` | The final state |
| `review.md` | The reaction judge's verdict on every NPC turn |

Replay it: `python scripts/replay_inn.py docs/sample_run_inn` (recorded before D37: expect `4/6 rounds replay identically`; rounds 5 and 6 differ by design, see D37).
