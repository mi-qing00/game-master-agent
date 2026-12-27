# Guide: everything the project does

This guide explains every feature: how to play, what the screen shows, what each session writes
to disk, and every tool, script, eval and test. Why things work the way they do is in
[system-design.md](system-design.md) and [agent-design.md](agent-design.md). Each decision is in
[decisions.md](decisions.md); the ones in force are in [architecture-decisions.md](architecture-decisions.md).
The first world, a goblin adventure, was archived in milestone M1 (D55); its code and its guide stay on `main`.

Contents

1. [Setup](#1-setup)
2. [Starting a game](#2-starting-a-game)
3. [Blood Moon Inn: the story and how to play it](#3-blood-moon-inn-the-story-and-how-to-play-it)
4. [Blood Moon Inn: the rules the player meets](#4-blood-moon-inn-the-rules-the-player-meets)
5. [Reading the screen](#5-reading-the-screen)
6. [What a session writes to disk](#6-what-a-session-writes-to-disk)
7. [Tools and scripts](#7-tools-and-scripts)
8. [Evaluations](#8-evaluations)
9. [Tests](#9-tests)
10. [Configuration](#10-configuration)
11. [Extending a world](#11-extending-a-world)

---

## 1. Setup

Requires Python 3.11 or newer.

```bash
cd game_master_agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt   # requirements.txt plus ruff, the linter
```

This takes about 30 seconds. Then copy `.env.example` to `.env` and put your Zhipu key in it. `.env` is in
`.gitignore`, so it never reaches GitHub.

```bash
ZAI_API_KEY=your-key-here
```

The check (`ruff check . && python -m pytest -q`) and the replay need no key. Everything that talks to the model
does. The same check runs in CI on Python 3.11 and 3.12 for every push to `dev`.

## 2. Starting a game

```bash
python cli.py --session inn --new   # start the Blood Moon Inn
python cli.py --session inn         # resume it
python cli.py                       # session "demo" (resume or start)
```

| Flag | Default | What it does |
| --- | --- | --- |
| `--world` | `blood_moon` | Which world (the shipped worlds are listed in `gm/core/storage.py`) |
| `--session` | `demo` | The save folder's name, under `saves/` |
| `--new` | off | Start over; the old session is kept in `saves/<session>-archived-<time>/` |
| `--show` | `demo` | How much of the agents' work you see while a round runs: `story`, `demo` or `debug` |
| `--quiet` | off | The same as `--show story` |

**Slash commands.** Any line that starts with `/` is a command. It never reaches the model and never costs a
round, so a typo like `/stat` costs nothing.

| Command | What it shows |
| --- | --- |
| `/look` | The room again: where you stand, what is around you, the people in sight (no model call) |
| `/state` | Who you are, the round and the moon, your charisma, what you carry, your current objective, how each person seems toward you (a word, never a number) and your last notes |
| `/help` | How to play |
| `/quit` | Quit. Every round is already saved; Ctrl+C works too |

**Resuming** shows the moon, the last round's story and your objective. A save from an older world version is
refused by name; start it again with `--new`. **Leaving** prints the model calls and tokens used, per role and
model; calls whose tokens the provider did not report are counted apart, never as zero.

## 3. Blood Moon Inn: the story and how to play it

You are Little Red Riding Hood. A storm caught you on the way to Grandmother's, and you are stranded at an inn
with four others: the Hunter, the Innkeeper, the Chef and the Woodcutter. At the door the Hunter warned you:
the beast he tracked tonight is among the guests, wearing one of them, and it will tear loose when the blood
moon peaks. Help him find it, win the others to your side, and see it put down before the moon peaks after
round 10.

**One message is one round.** Type what you do and what you say, in plain words. Put spoken words in quotes.
You may speak to several people and act while you speak:

```text
I pay the innkeeper for a room. "And thank you for the fire."
I lean in and whisper to the innkeeper: "Did you see anything strange tonight?"
Hunter, stay where you are. Chef, bring the silver.
```

A message may hold one walk, any number of spoken lines, and at most one deed. These pass no time: a slash
command, a question to the game master, a message the game master has to ask about, and a message with any
refused part.

### The map

Two rooms on one grid: the hall (fireplace, counter, front door, stairs) and the kitchen (stove, kitchen table,
dresser, back door). [the map](assets/blood_moon_map.png) shows everyone at their start. It is drawn from
the world file by `python scripts/draw_inn_map.py`; run it again after changing the map.

### The people

| Character | Colour | What drives them |
| --- | --- | --- |
| Red Riding Hood (you) | bright red | Charisma 1. Carries a basket: blackberry wine (visible), a honey cake and a coin purse (hidden) |
| the Hunter | green | Waits by the door. Needs a helper; will not shoot a man on a hunch; trusts silver. Carries the rifle and one silver bullet |
| the Innkeeper | bright blue | Money talks, monster talk frightens him, free food offends him. Holds the room key. Saw something tonight and was paid to keep quiet |
| the Chef | bright cyan | Feeds anyone who looks cold. The only fixed routine: carries stew to the fireplace on round 3 and goes back to the stove on round 4 |
| the Woodcutter | yellow | Starving and hurt. Plays the frozen traveller and keeps suspicion off himself |

### The player's commands

These are the deeds the interpreter can choose for you. All of them are world data in `data/blood_moon.json`.

| Command | What it does |
| --- | --- |
| `move` | Walk to a person, a fixture or a room. Walls and furniture block; people can be squeezed past but never stood on |
| `talk` | Say something to one or more people, or to everyone who can hear you, at a volume: whisper, talk or shout |
| `give` | Hand an item you hold to someone next to you |
| `use` | Apply an item you hold to someone next to you without handing it over (the silver test) |
| `take` | Take an item lying at a fixture you are next to (in a drawer, on a shelf) |
| `inspect` | Look closely at a person, a fixture, or an item you hold or can see |
| `detain_rope` | Tie someone down with the rope. Needs the rope, the person next to you, and a helper |
| `rent_room` | Pay the Innkeeper for a room. He hands you the key |
| `buy_supper` | Pay the Innkeeper for a hot supper |
| `leave` | Unbar the front or back door and go out into the storm |

The Hunter also has `detain_gunpoint` and `shoot`.

### Spoiler: the solution and the endings

Clues make the Hunter suspect. Only proof makes him sure:

- **Suspicion.** The bleeding left hand (the Innkeeper's secret) plus "I shot it in the left arm" (the Hunter's
  knowledge) make anyone who believes both suspect the Woodcutter.
- **Certainty, the hard way.** A third clue, that he walks without the limp he claims, makes certainty from talk alone.
- **Proof.** A cut from a silver blade shows fur under the skin to everyone in the room. The silver knife is in
  the kitchen dresser. A cut on a man bleeds red. The silver bullet proves nothing; it is for the kill.
- **Evidence in the kitchen.** The stove (beet juice, a butchered joint) clears the Chef. The back door (snow
  smooth, no scratches) exposes the Woodcutter's lie about a noise at the door.
- **The Innkeeper's secrets are layered.** He tells about the bleeding hand once he is trustful (a room or a
  supper buys that), and who paid him only once he is cooperative (the whole purse outbids the Woodcutter).
  He tells neither where someone he distrusts can hear, so whisper at the counter.
- **The clock.** From the end of round 6 the Hunter feels the moon pressing. A loose beast starts to feel like
  the greater danger, and shooting the one he suspects, proof or not, feels like the smaller harm.

| Ending | Type | How it happens |
| --- | --- | --- |
| The Hunter's Night | good | He shoots the Woodcutter after the silver showed the fur, while the Woodcutter is tied down |
| The Wasted Bullet | bad | He shoots the exposed beast while it is free: it dodges, faster than any man |
| He Died a Man | mixed | He shoots the Woodcutter before any proof: he falls as a man, the night passes, soldiers take the Hunter |
| The Wrong Man | bad | He shoots anyone else: an innocent dies, and the beast is free |
| A Wrongful Ghost | bad | He shoots you |
| Frenzy | bad | The Woodcutter is given the healing wine: his silver wound closes and he breaks loose |
| Into the Storm | bad | You leave by a door a second time, after the warning: you are found frozen on the road in the morning |
| The Blood Moon Peaks | bad | Round 10 ends with the Woodcutter alive |

The last round's narration tells the way to the ending. The ending screen then names the ending, with its
type in the title (`── Into the Storm (bad) ──`), and shows its epilogue.

## 4. Blood Moon Inn: the rules the player meets

**Attitudes are words, never numbers.** Each person holds a hidden suspicion score toward each other person.
You see it only as a word: cooperative, trustful, suspicious or hostile. Paying, gifts, threats, accusations
and what people see you do move the scores (appraisals).

**Persuasion rolls.** When you ask someone for something, you may roll: `d20 14 + 1 vs a cooperative
listener: it lands`. The difficulty follows the listener's attitude (5, 10, 15, 20). You roll once per person
per round, however many lines you say to them. A roll that lands can open a guarded secret, but only toward you.

**Hearing.** A whisper reaches only the person you address, within one tile, and watchful people in the room
see "X whispers to Y". Talk reaches anyone within 3 tiles, and watchful people further off see that you talk.
A shout reaches the whole room, and the other room hears that someone shouted. If the person you address would
not hear you from where you end up, you are told so ("The Hunter is too far away to hear Red Riding Hood.").

**Secrets follow the room.** A guarded fact is told only where everyone who would hear it is someone the
speaker would tell.

**Moods.** Someone fearful who comes to believe the beast is among them panics for 2 rounds and keeps every
secret shut. A calm request that lands, from someone they trust, ends the panic early.

**Objectives.** `/state` shows your current objective. It follows what you know: suspicion says "suspicion is
not proof, find silver"; knowing where the knife is points at it; certainty says hold him for the shot.

**The room key.** Renting a room gets you the key from the Innkeeper. The stairs check it: without a key, the
guest rooms are locked. With it, the room says this is no night for sleeping. The rope needs no key: it lies in
plain sight at the stairs, and `/look` lists it until someone takes it.

**Leaving.** The doors are barred against the wind, not locked. The first `leave` opens a door on the storm
and shows what going on would mean. A second try is your choice, and it ends the night (Into the Storm).

**Refusals.** A deed the world does not allow is refused with the reason ("You can't do that: Red Riding Hood is not
holding the silver knife."). A message with any refused part changes nothing and passes no time (D64).

## 5. Reading the screen

The engine hands each round to the front end as plain data (`gm/engine/session/output.py`); the terminal prints
it through `gm/frontends/cli/terminal.py`, one style per role:

| Role | Looks like | Used for |
| --- | --- | --- |
| header | bold `── text ──` | intro, round headers, the ending screen |
| story | plain, wrapped | narration, the scene |
| speech | **Name (to you):** "words" [gesture] | dialogue, word for word, with the speaker's gesture |
| game master | yellow `(Game master) ...` | clarifying questions, declines, refusals with the reason, a failed model call |
| notice | magenta `  » text` | what you perceived plainly this round (items changing hands, sounds from afar, words that did not carry), and dice rolls, in the order they happened |
| log | dim | the live system log; refusals in bold |

Text wraps at word boundaries to the terminal width, at most 88 columns. Every role has a text marker, so
nothing depends on colour; set `NO_COLOR=1` to turn colour off.

**Names.** In the Blood Moon Inn each character's name has its own colour wherever it appears, and is spelled
the same way everywhere ("the Innkeeper"), model prose included. Saved records keep what the model wrote; only
the screen is respelled.

**A round on screen.** First the agents' work (at `demo` or `debug`), then a header with the moon
(`── Round 4 of 10 · The moon is a quarter of the way up the sky. ──`), then the round as one passage in the
order it happened: prose, each line word for word where it was spoken (your own lines too, as the game
understood them), prose again. At `demo` and `debug`, notices (») follow.

**The display levels** (`--show`):

| Level | Shows while a round runs |
| --- | --- |
| `story` | Nothing; only the passage and the dialogue |
| `demo` | Each agent's decision as it is made: who acted and why it got a turn, its intent, and the deed it chose in plain words, marked ✓ ok or ✗ fell back to a safe default, with each refused attempt shown as ↺ the moment it is refused, beside its problem. Then the engine's refusals, the deeds it allowed, the world rules that fired, and the ending. An agent that plays a character prints in that character's colour; the interpreter in teal; the engine dim |
| `debug` | Every engine record |

The live system log records each model call, each engine verdict and each save as it happens;
`python scripts/tail_live.py --session <name>` follows it from a second terminal.

## 6. What a session writes to disk

Everything is written as it happens under `saves/<session>/`, so a crash loses nothing that was finished.

| File | What it holds |
| --- | --- |
| `state.json` | The saved state, written atomically after each round |
| `events.jsonl` | Append-only debug trace: every model call (prompt, raw reply, accepted decision, the model that answered, outcome, time), every engine verdict, the dice. Replay reads this |
| `chronicle.jsonl` | What happened and who perceived it, one event per line, with each event's witnesses |
| `transcript.md` | A readable account of each round: inputs, each model call, engine results, narration. Open it in a Markdown preview |
| `live.jsonl` | The live system log (telemetry, not the player's screen) |
| `review.md` | Written by the session review (section 7) |

## 7. Tools and scripts

| Command | Model? | What it does |
| --- | --- | --- |
| `python scripts/replay_inn.py docs/samples/inn` | no | Replays a recorded inn session from its logged replies and dice and reports which rounds come out the same. Refuses a recording from another world version (exit 2) |
| `python scripts/review_session.py saves/inn` | yes | Asks the reaction judge about every NPC turn (does it follow from what that NPC knows, did its words or gesture give away something it keeps, did it use knowledge it lacks, did it move the story) and writes `review.md`. `--rounds 3 4` for some rounds only |
| `python scripts/eval_inn.py` | yes | The inn evaluations (section 8) |
| `python scripts/draw_inn_map.py` | no | Draws the inn map from the world file into `docs/assets/blood_moon_map.svg`, and the PNG when `rsvg-convert` is installed |
| `python scripts/export_schemas.py` | no | Regenerates `schemas/` from the Pydantic models. A test fails until you run it after changing `gm/engine/models/` |
| `python scripts/tail_live.py --session demo` | no | Follows a session's live log from another terminal; `--all` prints earlier records first |

**Recorded sample runs.** [samples/inn/](samples/inn/) is a Blood Moon Inn game that reaches The
Hunter's Night in 7 messages, recorded on world v4. The world is now v6, so the replay script refuses it until
it is recorded again.

## 8. Evaluations

Evaluations call the real model, measure, and write a report to `saves/evals/`. They measure; they guarantee
nothing. The test sentences never appear in any prompt (a test checks this).

```bash
python scripts/eval_inn.py --runs 3 --route-runs 2          # all six parts, about 25 minutes
python scripts/eval_inn.py --only interpreter --runs 1      # one part, quickly
python scripts/eval_inn.py --keep-sessions                  # keep each playthrough's save under saves/evals/
```

| Part | What it measures |
| --- | --- |
| interpreter | 41 player moments: command, params, facts, persuade, manner, volume, who each line goes to |
| facts | 20 sentences: which held facts the player's words state (precision and recall of what survives the quote check) |
| judgment | 13 NPC situations: verdicts on claims and judgment categories. Each NPC is given the reason play would give it (someone spoke to it, it saw a deed, or an aim came due), never the case's description (D54) |
| agreement | the 9 judgment situations with claims, each judged in a turn and in a witness call: do the verdicts match (D54) |
| reactions | 8 NPC moments from play, checked by the engine and by the reaction judge: does it follow, did it leak, did it use knowledge it lacks |
| playthroughs | 3 scripted routes (good to The Hunter's Night, careless to Frenzy, chaos) with endings, latency, fallbacks, invariants and leaks |

**Latest full run** (story v4, `saves/evals/inn_20261217_0218.md`):
`interpreter 117/123, facts P 0.96 R 0.96, judgment 34/39, reactions 10/18, leaks 3, playthroughs: good 0/2,
careless 2/2 frenzy, chaos [moon_peak, moon_peak]`, invariants 0, p95 32.4 s.

- Rounds take about 12 to 17 s at p50 (one interpreter call, NPC calls in parallel, one narrator call), up to
  about 25 to 35 s at p95 when a second NPC wave runs.
- The reaction misses are the judge reading the Innkeeper's nerves as a hint.
- The scripted good route reached The Hunter's Night 3 of 3 times on world v3 and 0 of 2 on story v4: its
  messages are fixed, so it cannot answer an NPC that goes its own way. Not yet traced (TODOS.md).
- The leaks flagged in route runs are an NPC repeating something it just heard; the check counts facts held,
  not facts heard, so it flags conservatively.

Earlier results, one line per milestone (all `glm-5.3-flash`):

| When | Run | Result |
| --- | --- | --- |
| First build | full | interpreter 84/90, facts 1.00/1.00, judgment 36/36, good 1/2 |
| D21 to D28 (quoted facts, lines) | interpreter, facts, judgment | 60/60, 1.00/1.00, 24/24 |
| D32 to D36 (reactions work) | judgment, reactions, playthroughs | 24/24, 12/12, good 1/1 |
| D39 (recap, line basis) | interpreter, facts | 114/114, 0.93/1.00 |
| D40, D41 (story v3) | interpreter, playthroughs | 80/80, good 3/3 |
| D42 (the ending ladder) | judgment, reactions, playthroughs | 26/26, 11/12, good 3/3 |
| D44 (the chronicle) | full | 119/120, 0.98/1.00, 37/39, 13/18, good 3/3 |
| D47 to D49 (story v4) | full | the latest run above |
| D54 (witness call per character; the judgment eval gives play's reasons) | judgment, agreement | 13/13 (1 run, `inn_20261217_1921`), 23/27 (3 of the 4 differences are one borderline case that flips on both paths) |

## 9. Tests

```bash
ruff check . && python -m pytest -q
```

About 2 seconds, offline: `tests/conftest.py` clears every `ZAI_` variable, ignores `.env` and blocks network
connections for every test, so nothing can reach a real model. Expected: `540 passed`. The inn's engine tests run on a small world built in code
(`tests/rules_world.py`: a guard, a keeper, a cook and a wolf in two rooms), so rewriting the story cannot
break them. Only `test_inn_world.py` reads the shipped story.

| Test file | What it proves |
| --- | --- |
| `test_rules_data.py` | The world file and the loader's refusals, handles and reason codes, memory seeds, aims, every requirement and effect primitive |
| `test_rules_places.py` | Walking and its refusals, next to (diagonals, not round a wall corner), reach, items at fixtures, rooms, the layout from where she stands |
| `test_rules_minds.py` | Scores and labels, detectors, claims, beliefs and evidence, suspicion and proof, guarded facts, persuasion rolls, moods |
| `test_rules_speech.py` | Her deed and the tone of her lines, NPC words with a deed, words that reach no one, facts counted only with their quote |
| `test_rules_hearing.py` | Hearing by distance and volume, who overhears, who one is talking with, and the reply checks judged from where the walk ends |
| `test_send_backs.py` | Small slips in a model's reply are repaired or explained instead of costing the turn |
| `test_refused_messages.py` | All of a player's message happens or none of it, the reason gives nothing away, the refused message has its own slot (D64) |
| `test_npc_rechecks.py` | An NPC's reply is checked again just before it applies (D65) |
| `test_playtest_replay.py` | The playtest of 2026-12-27, message by message: which replay unchanged, and why the others differ |
| `test_rules_shooting.py` | Holding at gunpoint, detaining with a helper, the silver test, each shoot case's ending, round-end rules |
| `test_rules_invariants.py` | What must always hold, and the checks that catch a state changed outside the log |
| `test_chronicle.py` | The chronicle: one ordered event list, witnesses stamped when an event happens, a view per observer, turns from subscriptions, the narrator's passage |
| `test_inn_views.py` | What each prompt includes and leaves out, and what each reply check sends back. Not prompt wording |
| `test_inn_loop.py` | The round loop with a scripted model: waves, queue order and budget, the cook's routine and aims, retries, timeouts and fallbacks, one scripted run per ending, replay and tamper detection |
| `test_inn_screens.py` | Slash commands, wrapping, NO_COLOR, the scene, /state and objective, dialogue lines, resume recap, saves |
| `test_inn_display.py` | Demo mode: each agent's intent and deed in plain words, character colours, refusals, witness summaries, NPC intent kept private |
| `test_judge.py` | The reaction judge and the session review that rebuilds each NPC prompt from the log |
| `test_inn_world.py` | The shipped story: it loads, cards keep their secrets and hold no if-then lines, the room key, leaving, the kitchen's evidence, the Innkeeper's layered secrets, each ending by its route, the narrator told the night ends and never given an epilogue |
| `test_engine_output.py` | The round view a front end gets: JSON with no terminal codes, prose and lines in order, the game master's questions apart from story, and the terminal printing a round from the view alone |
| `test_agents.py` | Per-role profiles (defaults, one role's model changed alone, bad settings named), JSON mode from the profile, the model named on each call, usage totals that count unreported tokens apart |
| `test_core_storage.py`, `test_core_live.py`, `test_core_geometry.py`, `test_core_schemas.py` | Shared core on the rules world: atomic saves, events round-trip, resume, refused saves; the live log in order and surviving a crash mid-round; tile neighbours; committed schemas match the models |
| `test_offline.py` | The offline guard itself: no key is visible, a network connection fails loudly |
| `test_layers.py` | Package boundaries (D63): `frontends -> engine -> agents -> core`, and inside the engine `session, evals -> prompts -> rules -> models` |
| `test_decision_refs.py` | Code cites only decisions that exist and are in force; every accepted decision is in the current picture |

## 10. Configuration

All settings come from `.env` (or the shell). Only the key is required.

| Variable | Default | What it sets |
| --- | --- | --- |
| `ZAI_API_KEY` | none | The Zhipu API key |
| `ZAI_BASE_URL` | `https://api.z.ai/api/paas/v4` | The endpoint |
| `ZAI_MODEL` | `glm-5.3-flash` | The model every role uses |
| `ZAI_MODEL_PLANNER`, `_NPC`, `_NARRATOR`, `_JUDGE` | `ZAI_MODEL` | One role's model (`PLANNER` is the interpreter) |
| `ZAI_TEMPERATURE` | `0.6` | Sampling temperature |
| `ZAI_TIMEOUT_S` | `60` | The client's own timeout (the harness waits 15 s per inn call) |
| `ZAI_REASONING_PLANNER`, `_NPC`, `_NARRATOR` | `low` | Reasoning setting per role (`default`, `low`, `high`, `max`, `off`) |
| `ZAI_REASONING_JUDGE` | `high` | The reaction judge's reasoning |
| `NO_COLOR` | unset | Any value turns colour off |

## 11. Extending a world

**A world (the engine reads it as data).** A new character, item, fixture, fact, rule, command, ending, objective
or seed event is a change to `data/blood_moon.json` only, checked against `schemas/social_world.schema.json`
and by the loader. A new kind of requirement or effect is one function in `gm/engine/rules/primitives.py`,
registered with its arguments; an effect also declares how it looks (`seen=`), and the loader then refuses
any rule that shows it with no words. Raise `world_version` when a change makes old saves wrong.

The loader refuses, by name: unknown handles, a command that succeeds with no effect, a visible effect with
no words, an appearance that says where someone stands, a colour outside the palette, a fixture touching no
room, a seed naming an unknown character.

After changing anything in `gm/engine/models/`, run `python scripts/export_schemas.py` and commit `schemas/`.
