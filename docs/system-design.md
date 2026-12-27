# System design

How the engine is built and why. The model agents that sit inside it are in [agent-design.md](agent-design.md);
what the system does for a player and a developer is in [guide.md](guide.md). Numbers like (D44) point to the
full reasoning in [decisions.md](decisions.md).

Contents

1. [Principles](#1-principles)
2. [Packages and layers](#2-packages-and-layers)
3. [One round, end to end](#3-one-round-end-to-end)
4. [The world file](#4-the-world-file)
5. [Commands, requirements and effects](#5-commands-requirements-and-effects)
6. [State: three stores](#6-state-three-stores)
7. [Minds: scores, claims, beliefs, secrets](#7-minds-scores-claims-beliefs-secrets)
8. [The chronicle](#8-the-chronicle)
9. [Hearing and talking with someone](#9-hearing-and-talking-with-someone)
10. [Turns](#10-turns)
11. [The map](#11-the-map)
12. [Endings and the clock](#12-endings-and-the-clock)
13. [Persistence, replay and invariants](#13-persistence-replay-and-invariants)
14. [The terminal](#14-the-terminal)
15. [System design decisions at a glance](#15-system-design-decisions-at-a-glance)
16. [Known gaps](#16-known-gaps)

---

## 1. Principles

| Principle | What it means in the code |
| --- | --- |
| **The model proposes, the engine decides** (today's form of F1, see architecture-decisions.md) | A model reply is a proposal in a closed shape. Python checks it against the rules and is the only thing that changes state. A refused proposal changes nothing |
| **One record of what happened** | Every deed, line, rule look, item passing and ending is a chronicle event with its witnesses stamped when it happens. Every view (NPC prompts, the narrator, the recap, turns, the display) reads it (D44) |
| **The world is data** | Characters, items, facts, rules, commands, endings, statuses and the clock live in the world file. The engine names no character, item or verb (D1, D28, D42) |
| **One owner per text** | The scene, layout and /state are built by code; dialogue is printed word for word by code; prose is the narrator's; the epilogue is the ending screen's (D25, D26, D52) |
| **Fail visibly** | A walk that cannot get there, words nobody hears, a deed refused after a reply was accepted: each is refused or sent back with the engine's own reason, never "ok" (D37, D45) |
| **Deterministic and replayable** | Seeded dice, every model reply logged with the prompt that produced it; a session replays to the same state, and a tampered log is detected |
| **Simulate before deciding** | Each decision in the log lists two or three player scenarios and why the choice wins |

## 2. Packages and layers

One engine, split by concern (D63). Dependencies point inward, and `tests/test_layers.py` fails if any import
points the wrong way. The engine never knows how its output is shown; a rule never builds a prompt or touches a
file; `agents` knows models but no game; `core` knows neither.

```text
   cli.py, scripts/
        |
   gm/frontends/   how the player sees and types (cli/ today; web/ later, on the same session and output)
        |
   gm/engine/      the one engine          session/, evals/  ->  prompts/  ->  rules/  ->  models/
        |
   gm/agents/      the model gateway: provider, per-role profiles, harness, usage
        |
   gm/core/        no game, no model: dice, geometry, schema base, live log, storage
```

```text
data/blood_moon.json   the world: all content, rules and commands
schemas/               JSON Schema exported from gm/engine/models (scripts/export_schemas.py)

gm/core/
  config.py            the .env loader
  dice.py, geometry.py seeded dice; tile neighbours
  schema.py            StrictModel (unknown fields are errors) and Pos
  live.py, storage.py  the live log (telemetry); atomic saves, append-only logs, session paths, the WORLDS table

gm/agents/
  client.py            what every client offers: one call in, one timed ModelReply out (it names its model)
  zhipu.py             the Zhipu provider, serving each role from its profile
  profiles.py          AgentSettings: per role, the model, reasoning setting, JSON mode and temperature (F11)
  harness.py           a model call with a timeout, one retry with every problem, then a safe default
  usage.py             calls, tokens and time per role and model

gm/engine/models/
  world.py             the world file and the state (SocialWorld, SocialState, ChronicleEvent, CHARACTER_COLORS)
  protocol.py          the model replies (InterpreterReply, NpcReply, WitnessReply)
  enums.py             Terrain

gm/engine/rules/       pure: data and state in, state changes out; no prompts, files or models
  steps.py             a round's steps: the player's action, NPC turns, ReplyPlan, dry runs, verdicts
  round.py             Round: one round's working context (trace, chronicle, queue, lines, rolls)
  minds.py             scores and labels, detectors, beliefs, accusations, claims, persuasion, moods
  commands.py          check and run a command from the world file
  primitives.py        the requirement and effect building blocks commands and rules combine
  chronicle.py         the record, its views (ChronicleView, ViewConfig) and the narrator's passage
  witness.py           WitnessPolicy: who perceives an event, stamped when it happens
  hearing.py           who hears a line, by distance and volume; who is talking with whom
  speech.py            one line said aloud: guarded facts, persuasion, the speak effect
  scheduler.py         TurnScheduler: turns from chronicle events
  handover.py          words and gestures that hand an item over
  grid.py              rooms, paths past people, next to with diagonals, whereabouts
  leaks.py             did a reply give away a secret

gm/engine/prompts/     one module per model role (see agent-design.md); views.py is what each actor sees,
                       shared by the prompts and the player's screens; judgment.py is the judgment view the NPC
                       turn and the witness call share (D54)

gm/engine/session/
  loop.py              the round loop: interpreter, NPC waves, witness calls, narrator, save
  output.py            RoundView: what a front end gets after a round, as plain data
  storage.py           load a world, open or create a save
  log.py               the readable engine log and transcript

gm/engine/evals/       the evaluation cases, the reaction judge (D35) and the session review

gm/frontends/cli/
  main.py              the terminal game (cli.py calls it)
  screens.py           the scene, /state, /help, round header, resume recap
  display.py           what the terminal shows while a round runs (story, demo, debug printers)
  terminal.py          one print style per role, wrapping, names and colours, slash commands
```

**Direction (M2, D63).** The rules become mechanic modules (space, perception, speech, minds, items,
scheduling), each owning its slice of the state and offering strategies a world selects by name and version.

Patterns used, each where it removed a real duplication or coupling:

| Pattern | Where | Why |
| --- | --- | --- |
| Observer | `Chronicle` and its `ChronicleListener`s (the turn scheduler) | Turns come from what happened, not from a second bookkeeping path |
| Strategy | `WitnessPolicy`; the display printers behind `printer(level)` | Hearing replaced the first witness rule without touching callers; one display interface, three levels |
| Registry | `@requirement` / `@effect` in `primitives.py` | A new primitive is one function; the loader checks arguments and looks from the registration |
| Value object | `ViewConfig` presets (`NPC_NOW`, `NPC_EARLIER`, `NARRATOR_VIEW`) | Each consumer's view of the record is named, not re-filtered in place |
| Single plan | `ReplyPlan` | One statement of what an NPC reply will do after its walk; the checks and the engine read the same thing (D49) |

## 3. One round, end to end

```text
player message
   │
   ▼
interpreter (1 call) ── act / question / clarify / decline: one walk, spoken lines (to, why, words, volume,
   │                      quoted facts, persuade), at most one deed, manner; sees a recap of what she perceived
   │                      last round and the room's layout. A reading whose walk leaves its deed out of reach,
   │                      or whose addressee would not hear it, goes back once (D41, D45)
   ▼
engine: walk, lines, then the deed ── requirements checked, effects applied, verdict logged
   │   a fact is kept only if its quote is in the words (D23)
   │   each deed, line, rule look and item passing becomes a chronicle event, witnesses stamped then (D44)
   │   a line is heard by distance and volume; a guarded fact is said only where every hearer is trusted (D45)
   │   appraisals move scores; turns come only from events or a standing aim (D43.3)
   │   queue: addressed > reaction > aim, one turn per NPC, a reply right after the line it answers;
   │   turns past the budget are dropped, never carried into the next round (D44)
   ▼
NPC waves (parallel calls, budget 4 per round)
   │   each NPC sees only what it knows (agent-design.md)
   │   the reply is checked on a scratch copy from where its walk ends; sent back once; then a safe default
   │   replies are applied in queue order; new reactions form the next wave
   ▼
witness calls (one per character who got no turn, in parallel, own budget, D54) ── the cook's routine
   │   ── round-end world rules ── moods and statuses wear off ── endings
   ▼
invariants checked ── narrator (1 call: the player's view in order, each line a slot it places but never
   writes; a passage missing a slot goes back once, then the engine tells the round) ── chronicle committed,
   state saved
```

A round makes 3 to 5 model calls on the critical path: one interpreter, one per NPC turn (in parallel within a
wave), the witness calls (in parallel, one per character who perceived something but got no turn), and one
narrator. p50 is about 12 to 17 s.

A message that passes no time (a question, a clarify, a decline, any part refused) commits nothing and runs no NPC
turns (D12, D31, D64). The engine finds a refusal by carrying the whole message out on a scratch copy first
(`refusal` in `steps.py`).

## 4. The world file

`data/blood_moon.json` (`format: "social"`) is checked against `schemas/social_world.schema.json` and then by
the loader. Its sections:

| Section | Holds |
| --- | --- |
| `world_version`, `title`, `intro`, `goal`, `lore` | Identity and opening text. Raising `world_version` refuses older saves by name |
| `map`, `legend`, `areas` | The grid, what each character means, the rooms and their descriptions |
| `clock` | One moon line per round; its length is the round limit |
| `rules` | Attitude bands, persuasion die and difficulties, the hostile score, call budget, NPC order, engagement rounds, facing, moods and statuses with their looks; with defaults for the hearing volumes, the speech command, hand-over words and `manner_repeat_rounds` |
| `commands` | Every deed: typed params, optional params, requirements, effects (or `cases`), how it is described, what other rooms hear |
| `fixtures`, `items` | Furniture (with `inspect`, `reveals`, `on_arrive`), and items with their holder (a character or a fixture), tags, visibility and `seen_as` |
| `facts` | Every sentence that can be known: true facts, lies (`l_`), accusations (`a_`), with `supported_by`, `exposed_by`, `leak_words`, `said_with` |
| `world_rules` | Rules on an event, a belief, or round end: a match, requirements, effects, an optional look and importance |
| `endings` | Type (good, mixed, bad), title, epilogue |
| `objectives` | What /state suggests next, chosen by what the player knows |
| `seed` | What happened before round 1, as round-0 chronicle events with witnesses (D47) |
| `characters` | Name, colour, position, charisma, tags, what they know, card (traits and drives), commands, starting scores, guarded facts, appraisals, what alarms them, aims, schedule |

**Loader checks.** The file is refused, with the field named, if it has an unknown handle, a command that
succeeds with no effect, a visible effect with no words (D46), a param of the wrong type, an appearance that
names a place (D49), a colour outside the palette (D48), a fixture touching no room (D41), or a seed that names
an unknown character or a `said` with no words (D47). A test lints cards: a line written as a condition
("once you believe...") fails, because it hands the NPC knowledge (D40).

## 5. Commands, requirements and effects

A command is data:

```json
"rent_room": {
  "params": {"target": "character"},
  "requires": [{"op": "holds", "item": "coin_purse"}, {"op": "target_tag", "tag": "innkeeper"},
               {"op": "target_holds", "item": "room_key"}, {"op": "adjacent", "who": "$target"}],
  "effects": [{"op": "transfer_item", "item": "coin_purse", "to": "$target"},
              {"op": "transfer_item", "item": "room_key", "to": "actor"},
              {"op": "notice", "text": "{target} pockets the coins, slips a key off his ring ..."}]
}
```

- **Handles are typed.** A param accepts only its type (character, fixture, item, area, fact), so a reading
  that passes the wrong kind of thing is a shape failure, sent back to the model, not a world refusal (D49).
- **Requirements** (`holds`, `adjacent`, `within_reach`, `reachable`, `at_fixture`, `helper`, `attitude`,
  `status`, `knows`, `can_see`, `any`, `none`, `turn_at_least`, ...) each return a reason code and an engine message on failure. A failure for want
  of reach records the place to stand (`Outcome.reach`), which the walk-up-first fix and the interpreter check
  both use (D18, D49).
- **Effects** (`move`, `transfer_item`, `consume`, `reveal`, `notice`, `set_status`, `set_fixture_state`,
  `kill`, `wound`, `believe`, `speak`, `end_game`, `cases`, ...) each declare how they look: `UNSEEN` (a belief, bookkeeping), `TELLS` (writes its own record)
  or `SHOWS` (a visible change with no words). The loader refuses a rule that shows something with no words
  (D46).
- **`cases`** runs the first case whose `when` holds; an empty `when` always holds. The shoot command's ending
  ladder and the leave command's warn-then-go are both cases (D42, D51).
- **`on_arrive`** on a fixture runs effects on whoever walks up to it (the stairs check the room key, D40).
- **`heard_afar`** says what the other rooms hear ("A gunshot cracks from the hall.", D37).
- **`describe`** is the command's own sentence. The chronicle, the demo display and the narrator's events use
  it with the world's names, never ids (D50).

A new kind of requirement or effect is one registered function in `gm/engine/rules/primitives.py`.

## 6. State: three stores

`SocialState` (schema version 3) holds three kinds of truth, each held once:

| Store | Holds | Read by |
| --- | --- | --- |
| Physical | Positions, item holders, fixture states, statuses with their rounds, the round, the ending | Requirements, the screens, every prompt's people rows |
| Minds | Each character's scores toward each other, beliefs (stance, strength, speakers), pending claims, persuasion results, moods, aim turns | The engine's appraisals and guards; a character's own prompt only |
| History | The chronicle: every event with its witnesses | Views: NPC prompts, the narrator, the recap, the scheduler, the display, the leak check |

Statuses have a look in the world file: some have words ("held still (tied down: cannot dodge)"), some are
hidden (`exposed`, `moon_dread`, `storm_warned`). A hidden status is engine bookkeeping and never appears in
another character's view (D42).

What is missing is a store for lasting facts that arise in play (a deal, a debt, a promise). Today such a
thing lives only in history and fades from an NPC's window after two rounds; the room key is the interim
answer, and a design is proposed in [TODOS.md](../TODOS.md) (D51).

## 7. Minds: scores, claims, beliefs, secrets

**Scores and labels.** Each character holds a hidden suspicion score toward each other. Bands turn it into a
word (cooperative below 20, trustful below 40, suspicious below 100, hostile). Models see only the word.
Appraisals move scores: an event appraisal (paying, -40; a threat), a manner appraisal (a threatening tone,
counted again only after `manner_repeat_rounds`), and judgments an NPC files (`wild_accusation`,
`gives_away_stock`) (D24).

**Claims and beliefs.** A fact said aloud becomes a claim to everyone who heard it, except to someone who knows
it first-hand (D53), and except an accusation to the one it accuses (D54). Each hearer gives a verdict
(believe or doubt) on its next turn or in its witness call, both from the same judgment view (D54). A
belief records how it was learned (`source`, `strong`) apart from who else said it (`speakers`). Rules:

- A fact already believed and heard again teaches nothing: no journal line, no rules. A new speaker is added
  as support only behind hearsay, and only when the listener believes that speaker's claim; a doubt refuses
  the support and leaves the belief standing (D53).

- An accusation's own speaker counts as one hearsay support; baseless shouting is countered by the listener's
  judgment (D5).
- A lie is exposed only when the listener believes every fact in its `exposed_by` (D4), and accusations that
  rest only on an exposed liar's word fall with the lie (D15).
- An accusation shows the listener what backs it: evidence given this round and facts the listener already
  believes. A bare accusation says "evidence given: none you can check: only their word" (D33, D54).
- A conclusion from clues is a suspicion (`strong: false`); proof is first-hand (the silver cut) or a third
  clue (D47).
- There is one werewolf. A claim that would replace a believed accusation says so in its row, so the choice is
  made while judging; believing the new one drops the old, unless the old rests on the character's own
  evidence and the new does not (D54).

**Persuasion.** One roll per speaker and listener per round, against the listener's band; later lines reuse
the result (D30). A landed roll opens a guarded fact only toward the persuader, and only when the persuader
named the listener (D19).

**Guarded facts.** A character tells a guarded fact only if it feels right (by band) toward everyone who would
hear the words, or was persuaded this round (D19, D45). Words or gestures that state a guarded fact count as
saying it, listed or not; if the speaker may not, the line is withheld ("starts to say something, then thinks
better of it").

**Moods** are statuses a world rule sets: `panicked` (fearful people who believe the beast is here, 2 rounds,
every guard shut, ended early by a calm landed request from someone trusted) and `moon_dread` (the Hunter, from
the end of round 6). A mood reaches the prompt as a feeling, not a rule (D40, D49).

## 8. The chronicle

Before D44, what happened reached the agents through four channels (memory strings, a perceived list, notices,
carried turns) that disagreed. Now there is one.

```text
 engine deed / speech / rule look / item passing / ending
        │  Chronicle.record(kind, text, witnesses = WitnessPolicy..., partial = ...)
        ▼
 Round.chronicle.pending ──commit when the round is kept──▶ SocialState.chronicle + chronicle.jsonl
        │ listeners
        ├─▶ TurnScheduler: spoken to / handed something / accused / alarmed → a queued turn with the event's seq
        │
 views (ChronicleView(observer, ViewConfig)):
        ├─▶ NPC prompt: this round + the last 2 rounds dated (older only if "high"), at most 12
        ├─▶ interpreter recap: what the player heard and saw
        ├─▶ narrator: the player's view as ordered beats; lines become {L1}, {L2} slots
        ├─▶ display printers, leak check, session review
        ├─▶ the player's screen notices: what she perceived, her refusals, rolls placed by seq (D53.10)
```

- **Event kinds:** said, did (with outcome), moved, transferred, revealed, status changed, rule fired (only
  rules with a look), notice, ending, and seed events at round 0.
- **Witnesses are stamped when the event happens** (`full` or `partial`) and never derived again. Beliefs,
  hidden statuses, rule ids and fact truth never enter another character's view.
- **Ordering.** Every event has a `seq`. A queued turn carries the seq of the event it answers, so a reply
  follows the line it answers.
- **Closure.** The `ending` event closes the chronicle; anything after it is refused and logged, except the
  last words said with the deed that ended the night (D37).
- **Seed events** are memory from before play (the Hunter's warning at the door), so there is no second memory
  channel and no card line that hands out knowledge (D47).
- **Old saves** from before the chronicle are refused, not converted: converting would invent witnesses and
  order (D44).

## 9. Hearing and talking with someone

Two questions, answered apart (D45):

| Question | Answered by | Gives |
| --- | --- | --- |
| Who is this line *to*? | the `to` the speaker chose | a turn to answer (if they hear it), the persuasion roll |
| Who *hears* it? | distance and volume (`hearing.audience`) | the words in their view, claims to judge; never a turn |

Volumes are world data (`rules.hearing`): whisper (the addressed, within 1 tile; the watchful see that you
whisper), talk (3 tiles; the watchful further off see that you talk), shout (the room; the other room hears
someone shout). Tiles count diagonals as one step.

**Talking with** is not stored. It is read from the chronicle: the other side of one's latest exchange, within
`engagement_rounds`, still in the room. Two exchanges never merge, and it cannot drift from what was said. This
replaced stored conversation groups, which snowballed and let anyone in a group hear every line.

**Unaddressed words** go to whoever addressed the speaker, else the target of its deed, else the person it just
walked up to, else the person it is talking with, else no one. No one is never "everyone": a shout happens only
when the speaker says "everyone" (D32).

Rooms are rectangles; walls inside a room are not modelled. A bigger map would make `audience` follow line of
sight behind the same function.

## 10. Turns

- **Turns come only from events** (spoken to and heard, handed something, accused, alarmed by something on the
  NPC's alarming list) or from a **standing aim** whose `when` holds ("You are holding someone at rifle
  point."). Score changes give no turn (D43.3, D44).
- **Queue order:** addressed, then reactions, then aims; then by the seq of the event answered; then the world's
  fixed NPC order. One turn per NPC per round.
- **Budget:** 4 NPC calls per round. A turn past the budget is dropped, not carried: the event stays in that
  NPC's view, so it can bring it up later (D44).
- **Aims can let go:** `times` caps how many turns an aim may give and `every` spaces them, so a refused request
  is not repeated every round (D47).
- **Routines:** only the cook keeps one (stew to the fireplace on round 3, back on round 4). Tendencies go on
  the card as traits (D38).
- **The engine makes no deeds of its own.** It used to raise the Hunter's rifle when his score crossed into
  hostile; now holding at gunpoint is his choice, and his enmity is an aim (D46).

## 11. The map

`gm/engine/rules/grid.py` is the world's geometry on top of `gm/core/geometry.py` (tile neighbours).

- Walls and furniture block a path; people are squeezed past but never stood on (D41).
- Next to means the eight tiles around, except round a wall corner (D41).
- A fixture may sit in a wall tile touching a room, and belongs to that room (D41).
- A walk with no free path is refused (`no_path`); a walk up to someone ends in their room (D37, D49).
- Walk targets are always a person, a fixture or a room; there is no "home" (D41).
- The layout paragraph ("Around you: ...") is built from the map and the facing in the world file, and the
  people rows say where each person stands in the same words (D40, D49).

## 12. Endings and the clock

Endings are world data reached through effects: the shoot command's cases (the ladder), the wine rule, the
leave command's second try, and the round-end rule at the moon's peak. The `ending` effect records a chronicle
event witnessed by the living, sets the state's ending, and closes the record. Ending types are good, mixed and
bad (D42). The narrator is told only that the night ends; the epilogue belongs to the ending screen (D52).

## 13. Persistence, replay and invariants

- **Saves** are written atomically (write a temp file, then rename), so a crash while saving cannot corrupt
  the file. Logs are append-only. A round is committed only when it is kept.
- **events.jsonl** holds every model call (`CallRecord`: role, actor, why, prompt version, messages, raw reply,
  the accepted decision, outcome, time) and the dice. **Replay** feeds those replies and dice back through the
  current code (`RecordedClient`) and compares the state; a log edited by hand is detected.
- **World version.** A save or recording from another world version is refused by name, not half-loaded (D51).
- **Invariants** are checked after every round: one werewolf, no NPC believing accusations against two people,
  no belief without a source or a claim behind it, no score moved outside the score log, at most one silver
  bullet fired, no one acting twice in a round. A failure is logged and counted in evals.

## 14. The terminal

One style per role (header, story, speech, game master, notice, log), wrapping to the terminal at most 88
columns, a text marker for every role so nothing depends on colour, and NO_COLOR (D31). Names are registered
from the world: the terminal respells model prose to the world's spelling and paints each name in its
character's colour after wrapping, so escape codes never count toward line width (D48). The log keeps to dim
and bold, because hues belong to the characters; an agent playing a character prints in that character's
colour and the interpreter in teal (D50).

## 15. System design decisions at a glance

The decisions that hold today, with their reasons, are in one place: [architecture-decisions.md](architecture-decisions.md),
organized by part of the system. The history of each is in [decisions.md](decisions.md).

## 16. Known gaps

Open work is in [TODOS.md](../TODOS.md); open design questions are at the end of
[architecture-decisions.md](architecture-decisions.md#open-questions).
