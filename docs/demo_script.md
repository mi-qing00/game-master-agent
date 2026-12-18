# Live demo script: Blood Moon Inn, to The Hunter's Night

About 5 minutes, 7 typed lines. Rounds take 10-40 s each, so talk over the agent lines while they print.
The route is the recorded win in `docs/sample_run_inn` (story v4), checked against world v5: since D51 the
room is a key the Innkeeper hands over, and the stairs check for it.

## Before you go on

```bash
python cli.py --world blood_moon --session live_demo --new --show demo
```

- `--show demo` prints one line per agent call: the interpreter in teal, each NPC in its own colour with
  its private intent and deed, and engine refusals in bold (D50).
- Have `docs/sample_run_inn/transcript.md` open in a second window as the fallback. The replay script
  refuses a v4 recording on world v5, so show that file rather than replaying it.
- Do one dry run the same day. The model runs at temperature 0.6, so no two games are the same.

## The run

Type each line exactly as written. The round numbers matter: the moon's dread comes on the Hunter at the
end of round 6, and the moon peaks at the end of round 10.

| Round | Type | What to point at |
|---|---|---|
| 1 | `I walk to the innkeeper and pay him for a room for the night. "And thank you for the fire."` | The interpreter turns plain words into one command (`rent_room`). The engine moves the key and the coins: the model never moves items. The Innkeeper warms to her (paid, so cooperative). |
| 2 | `I lean over the counter and whisper: "What did you see when the woodcutter came in? You can tell me."` | A whisper: only people next to her hear it. A guarded fact goes only to someone he trusts, and only where the wrong ears can't hear: "his left hand was dripping blood". |
| 3 | `I go to the hunter and whisper: "The innkeeper saw the woodcutter's left hand dripping blood when he came in from the storm."` | The Hunter links it to his own fact (he shot the beast in the left arm). That gives **suspicion, not proof** (D47): he wants evidence the room has seen. |
| 4 | `I go into the kitchen, open the dresser and take the silver knife from the drawer.` | If the reading only walks her into the kitchen, the check sends it back once, naming the dresser (D49.6). That shows the reach check at work. |
| 5 | `I go up the stairs to my room.` | The key in her hand opens the guest rooms (D51). She finds the rope on the stairs. Watch who sees her carrying it. |
| 6 | `I walk up to the woodcutter and nick the back of his hand with the silver knife.` | World rule `silver_cut`: the cut smokes over grey fur, in front of everyone, and he is `exposed`. The Hunter levels his rifle (`detain`, a standoff). At the round's end, rule `the_moon_presses_the_hunter` fires: a hidden mood, never shown, that changes how he acts. |
| 7 | `I tie the woodcutter down with the rope while the hunter helps me hold him. "Hunter, help me!"` | The rope needs a helper; the Hunter wants the beast held, so he counts (D49.1). Held still, the beast cannot dodge, and the Hunter fires: **The Hunter's Night**. |

Closing line: every outcome here came from the engine's rules. The model chose the words and the Hunter's
choice to fire; it never decided the ending.

## If it goes off track

The win needs one round where the woodcutter is both tied down (`held_still`) and held at gunpoint, and the
Hunter chooses to fire then. Each lasts 2 rounds and runs out on its own. Most failures are timing, so
act in the very next round.

| What you see | Type next |
|---|---|
| Round 7: the rope is refused, "nobody here is willing to help" | `"Hunter, you saw the fur yourself. Hold him while I tie him!"`, then repeat the round-7 line. |
| Round 7: tied down, but the Hunter talks instead of firing | Round 8, at once: `"Now, Hunter! He cannot dodge. Shoot!"` (the rope still holds this round). |
| Round 8: he talked again and `held_still` ended | `I tie the woodcutter down again with the rope.`, then `"Shoot him, Hunter, before he breaks free!"`. You have until round 10. |
| Round 4: refused, the knife is out of reach | `I take the silver knife from the dresser drawer.` (costs a round; the rest still fits before round 10). |
| Round 2: the Innkeeper won't tell | Go on with round 3 anyway, using your own words: `I go to the hunter and whisper: "The woodcutter's left hand was bleeding when he came in."` |
| Shot fired at a woodcutter who isn't tied down: The Wasted Bullet | The run is over. Say it out loud: that's the engine refusing to let the model win without the setup. Switch to the recorded transcript. |

Don't type `I wait` after round 6: the moon peaks at the end of round 10.

## Why this route, not the eval's good route

The eval's good route (`gm/social/evals.py`) adds a chef-question round, so the cut comes a round later,
and it has only two "Shoot" pleas to recover with. It went 0/2 at 01:35 and 02:18 on 2026-12-17, and 1/2 at 19:48.
This route is the one that was recorded winning.
