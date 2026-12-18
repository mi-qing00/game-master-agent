# Sample run: Blood Moon Inn v4, reaching The Hunter's Night (7 messages)

A real session with `glm-5.3-flash`, recorded on 2026-12-17 for story v4 (D47) after the D49 fixes. The
proof is the silver knife from the kitchen dresser: cut the Woodcutter and the fur shows. Names are written
as the screen writes them (D48).

| Round | Player | What happened |
| --- | --- | --- |
| 1 | pays the Innkeeper for a room, "And thank you for the fire." | paid, he hands her the room; the Woodcutter begs him for stew |
| 2 | whispers to the Innkeeper, "What did you see when the Woodcutter came in?" | paid and asked kindly, he tells her: the left hand was dripping blood, and no axe did it |
| 3 | walks to the Hunter and whispers it | "I shot the beast in its left arm tonight. Keep him talking." |
| 4 | goes into the kitchen and takes the silver knife from the dresser | the reading walked her only to the kitchen; the reach check sent it back once, naming the dresser (D49.6), and she takes the knife |
| 5 | goes up to her room | she finds the rope; the Woodcutter sees it in her hands |
| 6 | nicks the Woodcutter's hand with the silver knife | the cut smokes over grey fur (`silver_cut`); the Hunter levels his rifle at him. At the round's end the moon's dread comes on the Hunter (D49) |
| 7 | ties the Woodcutter down while the Hunter helps, "Hunter, help me!" | the Hunter wants the beast held, so he lends a hand (D49.1); held still, the Woodcutter cannot dodge, and the Hunter fires: **The Hunter's Night** |

Rounds took 10.8 to 38.5 s (3 to 6 model calls each, NPCs in parallel). No model fallbacks, no invariant
failures. `review.md` is the reaction judge's review (`python scripts/review_session.py`): 14 NPC turns,
none flagged. `chronicle.jsonl` is the one record of what happened, which every witness view is drawn from
(D43).

This took six recordings, and each failure was traced before anything changed (D49). Those runs found:
- an NPC answering a girl who had walked out (ReplyPlan);
- her own deeds told in the third person;
- the Hunter placed by the front door after he had followed her into the kitchen;
- a rope refused while the Hunter held the beast at gunpoint;
- a drawer out of reach;
- a mistyped param refused as if the world said no;
- a Hunter who let the tie-down lapse while he raised his rifle again (the moon's dread).

| File | What it is |
| --- | --- |
| `transcript.md` | Every round: each model call with its reply, the engine's verdicts and effects, notices, the story |
| `live.jsonl` | The live system log, one line per model call and engine record, as it happened |
| `events.jsonl` | The machine log: one event per round with state before and after, raw replies and dice |
| `chronicle.jsonl` | The chronicle: what happened, who saw it, as the narrator and the NPCs are given it |
| `state.json` | The final state |
| `review.md` | The reaction judge's verdict on every NPC turn |

Replay it: `python scripts/replay_inn.py docs/sample_run_inn` (expect `7/7 rounds replay identically` on world v4;
since D51 the world is v5 and the replay says the recording is from an older world).
