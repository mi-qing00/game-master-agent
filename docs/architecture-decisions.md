# Architecture decisions: the current picture

What holds **today**, organized by part of the system. Each line names the decisions behind it; the full
reasoning, with the player scenarios weighed, is in [decisions.md](decisions.md) (the history, append-only).

- **F1 to F12** are foundations: carried over from the goblin era (v4/v5) and the Blood Moon brief, never
  logged as D-numbers, and the base everything else stands on.
- **Proposed** means agreed but not built yet. A Proposed decision becomes Accepted when its code lands.
- A decision that was later replaced is not listed here; `decisions.md` marks it with a Status line.
- `tests/test_decision_refs.py` fails if code cites a decision that does not exist or was replaced, or if an
  accepted or proposed decision is missing from this page.

Last reorganized: 2026-12-19 (audit of D1 to D54, the roadmap and the brief; rulings C1 to C10 by Qing).
Updated 2026-12-19: world state storage and reproduction (D57) is the foundation; evals (D60) are built on it.

## 1. Foundations

| ID | Foundation |
| --- | --- |
| F1 | **Agents act through the engine; the engine enforces the game's rules.** The engine gives agents the ways to act on the world (capabilities and commands) and holds the rules they must follow; it records what happens and is the only thing that changes state. It does not pre-script outcomes: an open world cannot pre-code everything a player may try, and the engine should host many kinds of game rules. *Today* the inn's agents choose from closed command lists (F4). *Direction:* open-ended actions that a game-master agent rules on within the world's rules (for example an ability check), so the player feels free to try almost anything the rules allow |
| F2 | **Labels, never numbers, reach a model.** Scores, difficulties and limits stay in data and the engine; a model sees "suspicious", never 70 |
| F3 | **The world is data.** Characters, items, facts, rules, commands, endings and the clock live in the world file; no `if world_id`. Only a new kind of requirement, effect or detector needs code |
| F4 | **Closed lists, readable refusals.** Names and choices in a model reply must come from the lists it was given; anything else is sent back with a reason it can act on. Extra keys and over-long cosmetic text are tolerated, trimmed and logged, and every length cap is stated in the prompt (C8) |
| F5 | **Each actor sees only what it could know.** Views are built per character from what it perceived; the narrator never states a hidden truth |
| F6 | **Everything is logged.** Every model call, engine verdict, roll and rule firing is recorded, readably |
| F7 | **A model failure never crashes the game.** Each role has a safe default that invents no deed |
| F8 | **Separate roles, never one shared context.** Each agent call gets its own messages (v4's three roles; today interpreter, NPCs, witnesses, narrator) |
| F9 | **Memory is written by the engine, not by a model.** v4's journal, today's chronicle and recap: a model-written summary would be unverifiable text in other agents' prompts |
| F10 | **The player's experience and the system's health come first.** Simulate two or three player scenarios before deciding, and choose the design that plays best *and* keeps the architecture clean (generic, data-driven, clear boundaries, testable). Qing decides anything the player would notice |
| F11 | **Models are swappable.** One OpenAI-compatible client; `glm-5.3-flash` today, chosen for cost. The direction is a selection of models, possibly per role, chosen by measurement (D60) |
| F12 | **Deterministic and replayable.** Seeded dice; every model reply logged with the prompt that produced it; a session replays to the same state |

## 2. Product direction and code layout

- Portfolio-grade system first, then a thin playable web slice; long term, **one engine that hosts many
  worlds, with authoring that is not cumbersome**. The goblin engine is deleted; its graded code stays on `main`
  (D55).
- A world file declares its format; the inn has its own schema (D2).
- **Four packages, dependencies pointing inward:** `frontends -> engine -> agents -> core`; inside the engine
  `session, evals -> prompts -> rules -> models`. The engine never knows how its output is shown; a rule never
  builds a prompt; `agents` knows no game; `core` knows no game and no model. A modular monolith, not services.
  Enforced by `tests/test_layers.py` (D63).
- **Direction:** one engine composed of mechanic modules with strategies a world selects; designed in M2 (D63).

## 3. The world as data, and the loader

- Commands, requirements and effects are data; primitives are registered functions (`@requirement`,
  `@effect`, `@remedy`) (D3, D28, D46, D53).
- The loader refuses what would happen unseen or not at all: every effect declares how it looks; a visible
  change needs a look or words; a command with no effect needs a rule that reacts to it (D46).
- Positions come from the map, never from prose: appearances hold no places (D49). A place is a person, a
  fixture or a room; next to counts diagonals; people can be walked past; a fixture may sit in a wall (D41).
- Items may lie at fixtures, be taken (`take`, player only) and be hidden or shown as something else
  (`seen_as`) (D36, D47, D53).
- Statuses and moods carry their look in data; hidden ones never show in a view (D40, D42).
- Story pieces in data: seed events for memory before play (D47), aims with `times` and `every` (D47), only
  the cook keeps a routine (D38, D7), cards are traits and drives, never conditions (D40).
- Names are proper nouns with a colour each; the terminal respells model prose to them (D48).
- Story v4/v5 facts: proof is a silver-blade cut showing fur (D47); the ending ladder by exposure and
  holding (D42); the room is a key; leaving is allowed, warned once, and ends the night (D51); the moon's
  dread presses the hunter late in the night (D49); the inn's story choices (D36, D40, D47).
- Refusals say what would work, never where a hidden item is (D53).

## 4. State, history and saves

- **The chronicle is the single record of what happened**, witnesses stamped when it happens, views built
  per reader; it closes at the ending (D43, D44).
- Who is talking with whom is read from the chronicle, never stored (D45).
- All of a player's message happens, or none of it: any refused part means no change, no round and no narrator call,
  and she is told why in terms she could perceive (D12, D64). Only the latest refused message is kept, apart from
  the rounds, for the interpreter (D64).
- An NPC's reply is checked again just before it applies: words go to the named people still present, and a refused deed
  takes its words and gesture with it (D65).
- **Proposed, the foundation for everything after it (D57):** the record (world id and version, seed, inputs,
  model replies, dice, format version) is the source of truth. A **moment** (this world, this record, up to
  round N) is rebuilt from it by today's engine; snapshots are only caches; old records are upgraded, never
  refused. A save, a replay, a bug report and an eval case are the same object.
  - *Exact replay* feeds the recorded replies back (bugs, regressions); a *re-run* rebuilds the moment and asks
    the model fresh (eval trials). A recorded reply today's engine refuses marks the moment **stale**.
  - Every moment enters through one door: real play is recorded; a scenario written in world words compiles
    into **setup events**, like the seed events of D47; a round of a real session can be cut out as a case.
  - Writes are crash-safe: history first, then state, with repair on open.
  - How state is stored is designed in its own discussion at the start of roadmap M2. Until D57 is built, a
    save from an older format or world version is refused by name (D44).
- **Proposed (D56), designed with D57:** memory of events is the chronicle with its witness tags; knowledge of
  facts lives in each character's data. Something a character must keep in mind (a payment, a promise) is
  kept by what its view selects, with lasting event kinds declared in world data, not by a new store; each
  belief points to the event that taught it.

## 5. Rounds, turns and time

- Turns come only from chronicle events and standing aims; past the call budget they are dropped, not
  carried (D43, D44).
- Only the people addressed get a reply turn and a persuasion roll; everyone in earshot still hears (D22).
- No engine-made deeds: the hunter raises his own rifle, and his enmity is a standing aim in data (D46).
- A scheduled move still runs when the NPC also answers (D7).

## 6. Minds: claims, beliefs, persuasion

- Exposure needs every listed fact (D4); an accusation's speaker counts as one hearsay support (D5);
  accusations resting only on an exposed liar fall with the lie (D15).
- What backs an accusation is shown to the listener: evidence given, what it already knows (D33, D54).
- Knowing first-hand is kept apart from being told; a repeat teaches nothing (D53).
- One judgment view for turns and witness calls; one werewolf, chosen while judging (D54).
- One persuasion roll per speaker and listener per round (D30); tone repeated is not new information; extra
  reply keys are ignored (D24).

## 7. Speech, hearing and audience

- A message is lines (to, words, volume, quoted facts, persuade) beside at most one deed; each line has its
  own manner; the deed carries the message's manner, a walk is calm (D20, D21, D28, D30).
- An NPC may act and speak in one reply; its words always carry `to` and `volume`; the briefing states the
  default listener (D9, D27, D32, D53).
- Hearing is by distance and volume, from world data; who is addressed and who hears are separate
  questions (D45).
- The interpreter sees a recap of what she perceived and states why each line goes where it does (D39).
- A gesture or line that hands over an item must match a deed (D46, D53).

## 8. Secrets and leaks

- Guarded facts are kept out of words and gestures and checked against everyone who would hear (D17, D19,
  D32, D45).
- A fact counts only with a quote from the words; opt-in word lists (`said_with`) where a quote is not
  enough (D23, D39).
- Known limit: hand-over and leak word lists are English, and the hand-over defaults sit in the Python models
  rather than world data. They move to a per-language data pack with the authoring kit (C3).

## 9. The agents

- **Interpreter:** one call per message (D8); a reading is dry-run, and a walk that leaves the deed out of
  reach or a line out of earshot goes back once (D41, D45); the engine walks her up when reach is the only
  refusal (D18, D49); a reading that does not fit its command's shape goes back (D49).
- **NPCs:** verdicts and judgments inside their own turn, witness calls of their own for the rest (D6, D54);
  one reply plan read by every check and by the engine (D49); a private intent (D50); told their last turn
  and its outcome (D53); replies dry-run and sent back with the engine's reason (D37).
- **Narrator:** weaves the player's beats in order with lines as slots printed word for word by code (D25,
  D44); gets no gestures (D34); knows which deeds are hers (D49); is told the night ends, never the epilogue
  (D52).
- **Prompts suggest, they do not direct:** situations, not instructions; the engine holds the rules (D42,
  D44).
- The redesign after the player-view evaluation (D43) is built as D44 to D48.

## 10. The harness and reliability

- Every model call goes through one harness: timeout, one retry listing every problem, a safe default, every
  attempt recorded (D37, D53).
- Failures are visible, never "ok" (D37).
- **Proposed:** one sized pool for model calls and an admission limit on rounds in flight; overload says
  "busy" instead of NPCs going silent (D58).

## 11. Evaluation and auditing

- **Proposed:** the evaluation design, built on D57's moments: a case is a moment plus an input and a rubric;
  a trial is a re-run of it; graders, then a report per aspect. Scenarios are written in world words and
  compile into setup events. A judge from another model family counts only once calibrated against blind
  human labels (D60).
- **Proposed:** the round auditor, the judicator's first job: in debug or audit mode it reviews every round
  from outside and summarizes the session, never touching the game. It grows later into a rule-enforcing or
  safety agent (D62).
- Eval numbers recorded before D60 are rough reference only: the old scorers were lenient (C6).

## 12. The player's screen

- The player sees her own roll's label word, never the number (D11).
- Opening scene, layout, `/look` and `/state` are built by code from data (D26).
- Display levels story, demo (default) and debug; demo shows each agent's intent and deed (D31, D44, D50).
- Slash commands never spend a round; the game master's voice for clarify and failures (D31).
- The ending is named once, on the ending screen (D52); her notices come from her chronicle view (D53).

## 13. Performance and deployment (Proposed)

- Latency budget: first visible text within 3 s, full round p50 under 12 s (D61).
- The public slice: one container with a disk, a lock per session, server-made session ids, server-held keys
  with a daily allowance counted in rounds (D59).

## Open questions

| Question | Where it is being settled |
| --- | --- |
| Open-ended actions ruled on by a game-master agent (F1's direction) | A future decision; the v6 tabletop design explored it |
| How world state is stored, rebuilt from the record and upgraded | D57, the roadmap M2 design discussion |
| Lasting facts created in play: rebuilt from the chronicle's witness tags, with knowledge kept in each character's data | D56, designed in M2 |
| Language packs for word lists | the authoring kit (TODOS.md) |
| The auditor as an on-path rule enforcer or safety guard | after D62 is built |
| A second world as pure data, to prove one engine | roadmap M3 |
