# Game Master Agent

A persistent text adventure where a language model is the game master: it reads the
player's free text, chooses which game tool to call, and narrates what happened.
Python owns every rule, dice roll, monster decision and saved value, so the model can
propose anything but can only change the game through legal actions.

**Core rule: the model proposes, the engine decides.**

> Status: complete for the course hand-in (v4). Rules engine, schemas, save and resume, the three-role
> LLM agent loop (Zhipu `glm-5.3-flash`), the terminal game with a live system log, 164 tests and a
> planner evaluation (69/69). The project document is `docs/project_document.pdf`, the slides are
> `presentation/game_master_agent.pptx`, and a recorded run is in `docs/sample_run/`.
>
> v6 (branch `blood-moon`): a second world, the Blood Moon Inn, on a social engine with commands as data,
> suspicion scores shown as labels, conversations, persuasion rolls, parallel NPC turns, a harness with
> retries and replay, and evals. See [Blood Moon Inn](#blood-moon-inn-v6-branch-blood-moon).

## The game

An 11 by 5 tile map with two zones joined by a gate that starts closed.

```text
###########
#..M.#....#      M  Odo the merchant: sells a sword for your bag of gold
#....G..g.#      G  gate: closed until you open it; you cannot see past it
#P...#....#      g  goblin: hidden at first; chases you in the cave, fights on contact
###########      P  you, starting with 10 HP, attack 1 and a bag of gold
  village  cave
```

Four actions, each a tool the model can choose:

| Action | Example argument | What it does |
| --- | --- | --- |
| `move` | `{"to": "merchant"}` or `{"direction": "east", "steps": 2}` | Engine finds the path and walks up to 4 tiles, stopping next to the target |
| `interact` | `{"target": "gate"}`, `{"target": "merchant", "say": "what's next?"}` | Opens the gate, or talks to the merchant |
| `use_item` | `{"item": "gold", "target": "merchant"}`, `{"item": "sword"}` | Trades gold for the sword, or equips it (attack 1 to 3) |
| `attack` | `{"target": "goblin"}` | d20 roll, 8 or more hits, damage equals your attack |

The planner can also stop without a tool: `done` (finished, or the message was only a question),
`decline` (no tool can do it: magic, cheats, an item that does not exist) or `clarify` (the message
could mean different things, so the game master asks one question back).

Combat starts when you and the goblin become adjacent. Both roll initiative (d20, ties to you) and
then each side gets one action per round, in that order.

Every illegal proposal is rejected with a reason code (for example `gate_closed`,
`target_not_adjacent`, `item_not_in_inventory`) and leaves the game state unchanged.

## Setup

Requires Python 3.11 or newer.

```bash
cd game_master_agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Takes about 30 seconds. Expected result: `Successfully installed ... openai-... pydantic-... pytest-...`.

Then copy `.env.example` to `.env` and put your Zhipu key in it (`.env` is in `.gitignore`, so it
never reaches GitHub):

```bash
ZAI_API_KEY=your-key-here
# optional: ZAI_BASE_URL (default https://api.z.ai/api/paas/v4), ZAI_MODEL (default glm-5.3-flash)
```

## Play

```bash
python cli.py          # resume session "demo", or start it
python cli.py --new    # start over
```

Type what you want in plain words, for example `walk over to the merchant`, `buy the sword and draw it`,
`open the gate`. Put words your character says aloud in quotes: `ask Odo "what do you sell?"`.
While a turn runs, the terminal prints the live system log: each model call, each engine verdict
with the state it changed, and each save, as it happens. Then the system lines (») and the story:

```text
[exploration] > yea sure. i'll buy two
  21:42:10.512  [5]   turn      input "yea sure. i'll buy two"
  21:42:10.513  [5]   planner   asking the planner model
  21:42:13.435  [5]   planner   -> use_item {"item": "gold", "target": "merchant"}  (command: buy two swords)  [2922 ms]
  21:42:13.436  [5]   agent     plan: buy sword, buy sword
  21:42:13.440  [5]   engine    LEGAL use_item
                                  entities.merchant.stock: ["sword"] → []
                                  player.inventory: ["gold"] → ["sword"]
  21:42:15.010  [5]   planner   -> use_item {"item": "gold", "target": "merchant"}  (command: buy two swords)  [1570 ms]
  21:42:15.012  [5]   engine    REFUSED use_item (item_not_in_inventory): You are not carrying gold.; state unchanged
  ...
  » Obtained: sword.
  » Handed over: gold.
  » You are not carrying gold.

Odo pockets the coins with a delighted grin. "Pleasure doing business, friend! ..."
```

Each turn takes about 5 to 10 seconds, depending on the model's response time. `/state` prints a
character card. To follow the log from a second terminal: `python scripts/tail_live.py`. Quit with `/quit` or Ctrl+C;
every action is already saved. Running `python cli.py` again resumes from `saves/demo/state.json`.

### Terminal style

Both games print through `gm/core/terminal.py`, one style per role:

| Role | Looks like | Used for |
| --- | --- | --- |
| header | bold `── text ──` | intro, round headers, endings |
| story | plain, wrapped | narration, the scene |
| speech | **Name (to you):** "words" [gesture] | dialogue, word for word, with the speaker's gesture |
| game master | yellow `(Game master) ...` | clarifying questions, declines, a failed model call |
| notice | magenta `  » text` | rolls, items changing hands, refusals |
| log | dim | the live system log; refusals and errors in red |

Text wraps at word boundaries to the terminal width (at most 88 columns). Every role has a text marker, so
nothing depends on color; set `NO_COLOR=1` to turn color off.

In Blood Moon Inn every character's name has its own color (world data, `color`), wherever it appears, and is
spelled the same way everywhere ("the Innkeeper"), model prose included (D48).

### Reading the transcript

Every turn is also written to `saves/demo/transcript.md`: the observation the model was given, each
model call with what was fed to it, its reasoning and raw reply, how the engine responded (legal or
refused, dice, the goblin's turn, state changes, notices), and the narration. Open it in VS Code's
Markdown preview (Cmd+Shift+V).

## Blood Moon Inn (v6, branch `blood-moon`)

A second world on a new social engine. You are Little Red Riding Hood, caught by a storm on your way to
Grandmother's and stranded at an inn with a hunter, an innkeeper, a chef and a woodcutter. At the door the
hunter warns you: the beast he tracked tonight is among the guests, wearing one of them, and it will tear
loose when the blood moon peaks. Help him find it, win the others to your side, and see it put down first
(10 rounds). The innkeeper talks for money and frightens easily; the chef feeds anyone who looks cold; the
kitchen holds evidence for anyone who looks. Clues make the hunter suspect; only a cut from a silver blade,
showing the fur beneath, or a third clue makes him sure. He would rather not shoot an unproven man, but as
the moon nears its peak a beast left loose feels like the greater danger (D49). Shoot him
before the proof and he dies a man, and the soldiers take the hunter; shoot him free after it and he dodges;
tied down after it, the night is yours.
The map (everyone at their start) is `docs/blood_moon_map.png`, drawn from the world file by
`python scripts/draw_inn_map.py`; run it again after changing the map. The brief is `docs/briefs/blood-moon.md`; every decision
it did not settle is logged, with the player scenarios behind it, in `docs/briefs/blood-moon-decisions.md`.

```bash
python cli.py --world blood_moon --session inn --new   # start
python cli.py --world blood_moon --session inn         # resume
```

One message is one round. Type what you do and say, as in the goblin game; you may speak to several people,
and act while you speak ("I pay the innkeeper for a room. 'And thank you for the fire.'"). The game opens with the room and
the people in sight. `/look` shows the room again; `/state` shows who you are, round and moon, your charisma,
what you carry, your current objective, how each person seems toward you (a word, never a number) and your
last notes; `/help` explains how to play. Any line starting with `/` is a command and never costs a round,
nor does a question for the game master or a message it has to ask about. Resuming a save shows the moon, the
last round's story and your objective. While a round runs, `--show` sets how much of the agents' work you see:
`demo` (the default: one line per model call, ✓ ok, ↺ sent back once, ✗ fell back, plus the deeds the engine
allowed or refused and the rules that fired), `debug` (every engine record) or `story` (nothing; `--quiet` is
the same). Then comes a header with the moon (`── Round 4 of 10 · ... ──`) and the round as one passage, in
the order it happened: prose, then each line word for word where it was spoken (your own lines too, as the
game understood them; each speaker's gesture in brackets after their line), then prose again. At `demo` and
`debug`, notices (») follow: persuasion rolls (`d20 14 + 1 vs a cooperative listener: it lands`), refusals,
the ending. Everything is saved under `saves/<session>/` as it happens: `chronicle.jsonl` (what happened and
who perceived it, D44), `transcript.md`, `live.jsonl`, `events.jsonl`, `state.json`. A save from before the
chronicle cannot be resumed; start it again with `--new`. A recorded run that reaches The Hunter's Night on story v4 is in
`docs/sample_run_inn/` (D49); `python scripts/replay_inn.py docs/sample_run_inn` replays it.

After playing, `python scripts/review_session.py saves/<session>` asks the reaction judge about every NPC turn:
does it follow from what that NPC knows, did its words or gesture give away something it keeps, did it use
knowledge it does not have, and did it move the story or add suspense. It writes `saves/<session>/review.md`.

### One round

```text
player message
   │
   ▼
interpreter (1 call) ── act / question / clarify / decline: one move, spoken lines (to, why: named /
   │                      answer / continues / room, words, quoted facts, persuade), at most one deed, manner;
   │                      sees a recap of what she heard and saw last round and the room's layout
   │                      a reading whose walk leaves its deed out of reach goes back once (D41)
   ▼
engine: move, lines, then the deed ── requirements checked, effects applied, verdict logged
   │   a fact is kept only if its quote is in the words it came with (and holds a `said_with` word, if set)
   │   each deed, line, rule look and item passing becomes a chronicle event, its witnesses stamped
   │   then and there ── a line is heard by distance and volume (whisper: only its listener, next to
   │   her; talk: 3 tiles; shout: the room), the watchful see "X whispers to Y" ── a guarded fact is
   │   said only where everyone who would hear it is trusted ── appraisals move scores
   │   turns come only from events: spoken to, handed something, accused, alarmed; or a standing aim
   │   queue: addressed > reaction > aim, one turn per NPC, a reply right after the line it answers;
   │   turns past the budget are dropped, never carried into the next round
   ▼
NPC waves (parallel calls, budget 4 per round)
   │   each NPC sees only what it knows: labels, facts it holds, claims to judge, its own view of
   │   the chronicle (this round, and the last two rounds dated)
   │   reply: move, command, words, quoted facts, beliefs (verdict per claim), judgments
   │   code checks the reply (menu, facts it may share, every claim judged) ── retry once ── safe default
   │   engine applies replies in queue order; new reactions form the next wave
   ▼
witness call (others' judgments), the cook's routine, round-end rules, moods wearing off, endings
   │
   ▼
invariants checked ── narrator (1 call: the player's view in order, each line a slot {L1} it places but
   never writes; a passage missing a slot goes back once, then the engine tells the round) ── saved
```

Rules, commands, characters, facts and endings are data in `data/blood_moon.json`, checked against
`schemas/social_world.schema.json`. The goblin world's actions are also declared as commands in
`data/world.json` and play exactly as before.

### Tests, replay and evals

```bash
python -m pytest -q                                   # no API key, about 1 second
python scripts/replay_inn.py docs/sample_run_inn      # replays a recorded session from its logged replies and dice
python scripts/review_session.py saves/inn            # real model: did each NPC reaction make sense? writes review.md
python scripts/eval_inn.py --runs 3 --route-runs 2    # real model; about 25 minutes; writes saves/evals/inn_<stamp>.md/.json
python scripts/eval_inn.py --only interpreter --runs 1   # one part, quickly
```

`eval_inn.py` has five parts and prints a one-line summary:

| Part | What it measures |
| --- | --- |
| interpreter | 30 player moments: command, params, facts, persuade, manner, shouts |
| facts | 15 sentences: which held facts the player's words convey (precision and recall) |
| judgment | 12 NPC situations: verdicts on claims and judgment categories |
| reactions | 6 NPC moments from play, checked by the engine and by the reaction judge: does it follow, did it leak, did it use knowledge it lacks |
| playthroughs | 3 scripted routes (good -> hunters_night, careless -> frenzy, chaos) with endings, latency, fallbacks, invariants and leaks |

Expected results (2026-12-16, `glm-5.3-flash`, `--runs 3 --route-runs 2`, before the scenario-1 changes):

```text
interpreter 84/90, facts P 1.00 R 1.00, judgment 36/36, leaks 2, playthroughs: good 1/2 hunters_night; careless 2/2 frenzy; chaos [None, None], p95 24.8 s
```

After the scenario-1 changes (quoted facts, speech lines), `--only interpreter facts judgment --runs 2`:
`interpreter 60/60, facts P 1.00 R 1.00` and `judgment 24/24`. Playthroughs not re-run yet.

After the review fixes (a tone per line, interpreter-8.0, four new moments), `--only interpreter facts --runs 2`:
`interpreter 67/68, facts P 0.97 R 1.00`. The miss: once in two runs the model gave a harmless deed beside a
threat the threat's tone as well (`threat_and_inspect`); the line itself was read right.

After the reaction work (D32-D36: no default shout, gestures, claim evidence, the healing wine, the reaction
judge), `--runs 2 --route-runs 1` and reruns of single parts: `judgment 24/24, reactions 12/12, leaks 0,
playthroughs: good 1/1 hunters_night; careless 1/1 frenzy; chaos [None], p95 32.8 s`; interpreter and facts
below.

`--only interpreter facts --runs 2` (interpreter-8.2, 35 moments with the new `plea_during_tie`):
`interpreter 70/70, facts P 1.00 R 0.96`. The facts miss: once in two runs, "Silver burns those creatures,
doesn't it?" was not read as stating the silver fact. In the earlier run of this pass, the interpreter twice
listed a fact for a sentence that only named its subject ("it's for my grandma" as the healing wine); rule 4
now says naming the subject does not state the fact.

`--only interpreter facts --runs 3` (interpreter-9, D39: recap, why each line goes where it goes, `said_with`;
38 moments with `refuse_woodcutter`, `keep_talking` and `two_asked` from scenario 3): `interpreter 114/114,
facts P 0.93 R 1.00`. The facts misses were false positives, one of them on the room fact that world v3 removed.

World v3 (D40, D41: the new story, paying the innkeeper, panic, the layout paragraph, no "home", diagonals,
the player's reading dry-run), `--only interpreter playthroughs --runs 2 --route-runs 3` (interpreter-12, 40
moments): `interpreter 80/80, playthroughs: good 3/3 hunters_night; careless 3/3 frenzy; chaos [None, None,
wasted_bullet]`, invariants 0, p95 40.7 s. Earlier the same day: `facts P 1.00 R 1.00, judgment 26/26,
reactions 11/12`.

The ending ladder (D42: exposure by silver, He Died a Man, The Wrong Man, statuses' look as world data),
`--only judgment reactions playthroughs --runs 2 --route-runs 3`: `judgment 26/26, reactions 11/12,
playthroughs: good 3/3 hunters_night; careless 3/3 frenzy; chaos [None, None, None]`, invariants 0.

Story v4 (D47 to D49), the full suite (`saves/evals/inn_20261217_0218.md`, after the D49 fixes): `interpreter
117/123, facts P 0.96 R 0.96, judgment 34/39, reactions 10/18, leaks 3, playthroughs: good 0/2 hunters_night
(wasted_bullet, moon_peak); careless 2/2 frenzy; chaos [moon_peak, moon_peak]`, invariants 0, p95 32.4 s. The
run before the fixes (01:35) was within noise of it: `interpreter 118/123, facts 0.98/0.98, judgment 36/39,
reactions 12/18`, good 0/2. The reaction failures are the judge reading the innkeeper's nerves as a hint.

- Rounds take about 12 to 17 s at p50 (one interpreter call, NPC calls in parallel, one narrator call), up
  to about 25 s at p95 when a second NPC wave runs. Fallbacks and invariant failures: 0.
- The interpreter's misses mostly leave out a fact carried by the player's own words.
- The scripted good route reached hunters_night 3 of 3 times on world v3, and 0 of 2 on story v4, both
  before and after D49 (below): its messages are fixed, so it cannot answer an NPC that goes its own way. A
  player reading the story can; see `docs/sample_run_inn/`. Why the v4 route fails is not yet traced.
- The leaks flagged in route runs are an NPC repeating something it just heard; the check counts facts
  held, not facts heard, so it flags them conservatively.

### Inn tests

Engine tests run on a small world built in code (`tests/rules_world.py`: a guard, a keeper, a cook and
a wolf in two rooms), not on the shipped story, so rewriting the story cannot break them. Only
`test_inn_world.py` reads `data/blood_moon.json`.

| Test file | What it proves |
| --- | --- |
| `test_inn_rules.py` | Handles and refusals, every requirement and effect primitive, scores and detectors, perception, who her lines go to and their tone, quoted facts, beliefs, evidence and lies, guarded facts and leak words, persuasion, moods and calming, helpers who want the target held, refusals that name the place to stand, items at fixtures and on-arrival effects, next to with diagonals, walking past people, fixtures set in walls, the layout list, seed events, aims that let go (`times`, `every`), `none`, taking an item within reach, suspicion before proof, holding at gunpoint and every rung of the shoot ladder, exposure and hidden statuses, world rules and their looks, the loader's refusals (no-effect commands, visible changes with no look, an appearance that places its character), invariants, walking up to someone ends in their room, the reply plan the engine and its checks share |
| `test_chronicle.py` | The chronicle (D44): one ordered event list, witnesses stamped when an event happens, a view per observer, turns from subscriptions, the narrator's passage from the player's view and her own deeds marked as hers |
| `test_hearing.py` | Hearing by distance and volume (D45): whisper, talk and shout ranges, what the watchful and the next room perceive, who one is talking with, and the reply checks that send back a line its listener would not hear, judged from where the walk ends, including an answer to someone who has left |
| `test_inn_views.py` | What each prompt includes and leaves out (visible items, kept facts, evidence behind an accusation, no gestures for the narrator) and what each reply check sends back, hand-overs of items included. Not prompt wording, where each person in her room stands, her own deeds marked as hers for the narrator, readings whose params do not fit their command sent back |
| `test_inn_loop.py` | The round loop with a scripted model: waves, queue order and budget, the cook's routine and aims, retries, timeouts and fallbacks, one scripted run per ending, replay and tamper detection |
| `test_inn_screens.py` | The terminal (slash commands, wrapping, NO_COLOR), the scene, /state and objective, dialogue and gesture lines, resume recap, saves |
| `test_judge.py` | The reaction judge (feedback only) and the session review that rebuilds each NPC prompt from the log |
| `test_inn_world.py` | The shipped Blood Moon Inn: it loads, story facts and cards keep their secrets, cards hold traits and drives with no if-then lines, the room and supper deeds, the rope at the stairs, the innkeeper's layered secrets and panic, the kitchen's evidence and the silver knife, the hunter's memory of the door, suspicion before proof, the hungry woodcutter asking at most twice, and each ending reached by its intended route, the knife taken from the dresser, the Hunter's dread of the moon |
| `test_goblin_commands.py` | The goblin world through its data-declared commands |
| `test_layers.py` | Package boundaries: `core` imports neither engine, and the engines never import each other |


## How the agent works

Three model roles share one model (`glm-5.3-flash`) but never one context. The engine sits in the
middle and is the only thing that changes the game.

| Role | Sees | Decides | Never sees |
| --- | --- | --- | --- |
| **Planner** | Compact state, the last 3 messages, the journal, the last narration (marked: not evidence), tool docs generated from the code | The kind of message, a plan, then which tool to call next, one at a time, reading each result; `done`, `decline`, `clarify` | Lore, NPC facts, monster HP |
| **NPC voice** (Odo) | His persona, his own memory, facts the engine unlocked for the dialogue act, what he already told | What he says (talk), or how he reacts to what you did to him (react): a line, a gesture, or both | Anything he did not witness, facts nobody asked about |
| **Narrator** | Lore, the scene, this turn's story beats, NPC lines and gestures to quote, last narration | How the moment reads; quotes are checked against what was really said | Tool docs, monster HP, unseen things |

```text
player text ─▶ PLANNER ─tool call─▶ ENGINE ─result (changes only)─▶ PLANNER ─ … ─ done
                                      │ world events ─▶ journal + NPC memories
                         (if talked) NPC VOICE ─line─▶ ENGINE records it
                                      └─ story beats + NPC lines ─▶ NARRATOR ─▶ story
```

| Engine rule | What it means |
| --- | --- |
| Perception | The model only learns what the character has seen. The goblin stays hidden until the gate opens |
| World events | Every legal action becomes a neutral event, delivered to whoever could perceive it: your journal, Odo's memory. Refused requests produce nothing, because nothing happened |
| Disclosure | The planner names a dialogue act (greet, ask_about, ask_for_help, ask_for, bargain, ...); the engine picks which of Odo's facts fit it and the game's progress, and marks them told. When nothing new fits, a fact already told can lead to the next one (`unlocks`), so talk moves on without guessing keywords; `secret` facts are only told when asked directly |
| Modes | Exploration: up to 3 tools per message. Combat: one action each per round, in initiative order. Ended: epilogue, then the session closes |
| Conversation memory | The last few messages, what the planner made of them and what came of them, kept in the save |
| Player knowledge | The planner sees what the player could know: goods on display, a price only after Odo has said it, and things heard of but not seen (`heard_of`), with where they are said to be |
| Plan held in code | The planner's first reply lists its calls as entries; each call must be the next entry or the engine's suggested fix (walk up to an out-of-reach target), so it cannot add actions the player did not ask for |
| Opening | A hand-written intro and the goal come from `world.json` (`intro`, `goal`); the goal is shown again on resume |
| Notices | Plain system lines from the engine (rolls, items, refusals, victory), shown apart from the story |
| Hidden numbers | Monster health is never shown, only how hurt it looks |

Problem cases the agent handles, each covered by tests:

| Problem | What happens |
| --- | --- |
| Illegal action (gate closed, too far, item missing, friendly target) | Engine refuses with a reason code; the planner sees it and can try another step |
| Made-up action or cheating (`set_hp`) | Refused as `unknown_action`; state unchanged |
| Request no tool covers (a potion that does not exist) | The planner uses `decline`; logged and shown as a notice |
| Narration claims something that did not happen | State reflects only the engine; `check_consistency.py` flags it |
| Reply is not valid JSON | Up to two retries, then the turn ends safely |
| More tool calls than the mode allows | The planner is not asked again; unfinished plan entries are reported as a notice |
| Ambiguous message | The planner uses `clarify`; the answer is read together with the question next turn |
| Narrator invents a quote | Detected, rewritten once, then the sentence is removed |
| Network or API failure | Turn ends with a clear message; completed actions are already saved |
| Reasoning setting not supported by the API | Retried without it; noted in the transcript |

## Measuring the planner

```bash
python scripts/eval_planner.py --settings low    # about 5 minutes, needs the API key
```

Runs 23 fixed game moments (ambiguous speech, commands, illegal actions, whole turns) against the
real model 3 times each and writes a report to `saves/evals/`. Expected result: `low 69/69 correct`.
The test sentences never appear in the prompt; `tests/test_evals.py` fails if they do.

## Checking the narration

```bash
python scripts/check_consistency.py      # under a second
```

Compares every narration with the engine's record and writes `saves/demo/consistency.md`: a
weapon mentioned in a fight while bare-handed, a monster named before it was seen, monster HP as a
number, copied system labels, NPC lines not quoted exactly. On the second playtest log (before the
three-role design) it found the 4 bare-handed contradictions we had spotted by hand.

## Tuning speed

```bash
python scripts/benchmark_reasoning.py    # about 1 to 2 minutes
```

Times the planner and narrator with each reasoning setting (`default`, `low`, `high`, `off`) and
shows which ones the API accepts. Put the winners in `.env` as `ZAI_REASONING_PLANNER`,
`ZAI_REASONING_NARRATOR` and `ZAI_REASONING_NPC` (default `low` for all three).

## Run the tests

```bash
python -m pytest -v
```

Takes about 2 seconds and needs no API key. Expected result: `620 passed` (goblin and inn tests together).

| Test file | What it proves |
| --- | --- |
| `test_schemas.py` | `world.json` and saves match their schemas; bad files fail with the field named |
| `test_grid.py` | Paths, walls, the closed gate, movement limits; a 400-step random fuzz never breaks map rules |
| `test_tools.py` | Every reason code fires on its illegal case and changes nothing; legal actions do the right thing |
| `test_monster.py` | The goblin waits, chases, attacks, and never leaves the cave |
| `test_persistence.py` | Save and resume is exact; a crash during saving cannot corrupt the file |
| `test_replay.py` | A logged turn re-runs to exactly the same result; a tampered log is detected |
| `test_agent.py` | The three-role loop with a scripted fake model: tool chaining, recovery, cheating, bad JSON, limits, API failure, and that each role sees only its own context |
| `test_perception.py` | The model never learns about things the character has not seen |
| `test_modes.py` | Combat starts on contact, initiative order, one action each per round; victory ends the game with an epilogue |
| `test_npc_and_notices.py` | NPC facts follow the state; notices report rolls, items and refusals; monster HP stays hidden |
| `test_transcript.py` | The readable transcript shows inputs, reasoning, replies and engine responses |
| `test_checks.py` | The consistency checker flags contradictions and passes clean narration |
| `test_live.py` | The live log records each step in order and survives a crash mid-turn |
| `test_evals.py` | The planner eval builds its moments correctly and its sentences never leak into the prompt |
| `test_v4.py` | Conversation memory, exact plans, clarify, NPC reactions, the dialogue guard, the narrator's scene |
| `test_v5.py` | v5: the player-knowledge model, dialogue acts, the planner's reasoning fields |
| `test_v52.py` | v5.2: the planner held to its plan in code, engine-suggested fixes, heard-of knowledge, JSON NPC replies |

## Scripted demo without the model

Run it twice. The first run plays the village half and exits; the second run starts a new
process that loads the save from disk and finishes the fight.

```bash
python scripts/play_scripted.py --reset   # part 1: merchant, trade, equip, closed gate, open gate
python scripts/play_scripted.py           # part 2: resumes from saves/scripted/state.json
```

Each takes under a second. Expected result: part 1 shows one `ILLEGAL [gate_closed]` line and
ends at turn 6 with attack 3. Part 2 opens with `Welcome back. The game resumes.` and the same
turn, sword and attack, then ends with `Every monster has fallen. You have won.`

## Project layout

`gm/` has four packages. `core` is shared by both engines and imports neither; the two engines never
import each other (`tests/test_layers.py` checks this).

```text
                 cli.py, scripts/
                /                \
   gm/tool_engine/              gm/social/
   (goblin world, v5)           (Blood Moon Inn, v6)
                \                /
       gm/core/  +  gm/models/
```

```text
data/world.json, data/blood_moon.json   the two worlds: all content, rules and commands

gm/models/             Pydantic schemas and enums: the single definition of every file
                       (social.py and social_protocol.py are the inn's world, state and model replies)

gm/core/               shared by both engines
  config.py            settings from .env (API key, endpoint, model)
  llm.py               the model client (one call in, one timed reply out); no prompts
  harness.py           a model call with timeout, one retry with the problem, then a safe default
  judge.py             the reaction judge: reviews one character turn against the briefing it got (D35)
  terminal.py          how both games print: one style per role, wrapping, NO_COLOR, slash commands
  dice.py              seeded dice
  grid.py              walkable tiles, shortest paths, adjacency
  live.py              the live system log (live.jsonl and the terminal view)
  storage.py           atomic save, append-only events, session file paths

gm/tool_engine/        the goblin world: a planner model calls Python tools that enforce the rules
  agent.py             the agent loop: planner (run_turn, _plan), NPC voice, narrator; epilogue
  prompts.py           the planner, NPC, narrator and epilogue prompts; tool docs from schemas
  engine.py            run_tool dispatcher, observe(), Game session, replay_step()
  tools/               one module per action: validate, check (read-only), apply
  effects.py           what each item type does (trade, equip)
  behaviors.py         how each monster type decides (chase)
  storage.py           load world.json, new / load / check a save, read events, open_session
  migrations.py        upgrades for older save versions
  perception.py        what the character can see and remembers
  modes.py             exploration / combat / ended, and the tool budget for each
  notices.py           player-facing system lines built from state changes
  conditions.py        `when` conditions for NPC facts and atmosphere hints
  scene.py             opening scene text built from saved state (no model call)
  witness.py           world events, the journal and NPC memories
  views.py             what each role sees: planner view, result diffs, narrator scene, story beats
  plan.py              the planner's plan, held to in code
  rules.py             derived values (attack, HP state) computed from state on every read
  transcript.py        the readable per-turn transcript
  checks.py            narration consistency checks
  evals.py             the planner evaluation cases

gm/social/             the Blood Moon Inn: commands as data, scores and beliefs, the chronicle
  round.py             one round's state changes: scores and labels, beliefs, claims, persuasion, moods
  primitives.py        the requirement and effect building blocks world commands combine
  commands.py          check and run a command from the world file
  chronicle.py         the one record of what happened and who perceived it; each observer's view (D44)
  witness.py           the policy that stamps an event's witnesses when it happens
  scheduler.py         who gets a turn, from chronicle events (addressed, reaction, aim)
  hearing.py           who hears a line, by distance and volume; who is talking with whom (D45)
  speech.py            one line said aloud: guarded facts, persuasion, the speak effect
  handover.py          words and gestures that hand an item over, for the reply checks (D46)
  engine.py            a round's steps: player action, NPC turns, verdicts, queue, the dry run of a plan
  loop.py              the round loop: interpreter, NPC waves, narrator, save
  prompts/             one module per model role, built from what that actor knows
    views.py           what each actor knows and sees, shared by every prompt
    interpreter.py     the player's message -> spoken lines and at most one deed
    npc.py             one NPC's turn; the witness and one-werewolf choice calls
    narrator.py        the narration, and the dialogue printed word for word after it
  screens.py           the scene and its layout paragraph, /state card, /help, round header and resume recap (no model call)
  storage.py           load a social world, open or create a save, read its events
  grid.py              rooms, paths past people, next to (diagonals included) on the inn map
  leaks.py             the leak check: did a reply (words or gesture) give away a secret
  review.py            rebuild each NPC prompt from a logged round and judge it (scripts/review_session.py)
  log.py               the readable engine log and transcript lines
  display.py           what the terminal shows while a round runs (--show story, demo, debug)
  evals.py             interpreter, facts, judgment and reactions evaluation cases

cli.py                 terminal game showing model decisions and engine results
schemas/               exported JSON Schema files (regenerate with scripts/export_schemas.py)
scripts/               scripted playthrough, schema export, inn map drawing,
                       consistency checker, reasoning benchmark, planner and inn evals, replay,
                       session review, live log follower
tests/                 pytest suite
docs/                  the briefs and decisions log, the inn map, recorded sample runs (sample_run: the
                       goblin game at v4; sample_run_inn: Blood Moon Inn v4); project_document.pdf
                       describes the goblin game as handed in at v4, before Blood Moon Inn
presentation/          slides (PPTX) of the goblin game at v4
```

## Extending the game

| To add | Change |
| --- | --- |
| Another merchant, item or monster of an existing kind | `data/world.json` only |
| A new action (for example a persuasion check) | One module in `gm/tool_engine/tools/`, one `ActionName`, one registry entry |
| A new item effect (for example healing) | One effect model, one `ItemEffectType`, one handler in `gm/tool_engine/effects.py` |
| A new monster behavior | One function in `gm/tool_engine/behaviors.py`, one `Behavior` value |

For the inn's social engine: a new character, item, rule or command is a change to `data/blood_moon.json`
only. A new requirement or effect kind is one function in `gm/social/primitives.py`, registered with its
arguments; an effect also declares how it looks (`seen=`), and the loader then refuses any rule that shows
it with no look.

After changing anything in `gm/models/`, run `python scripts/export_schemas.py` and commit the
`schemas/` folder; a test fails until you do.
