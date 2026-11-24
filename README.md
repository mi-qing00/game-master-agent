# Game Master Agent

A persistent text adventure where a language model is the game master: it reads the
player's free text, chooses which game tool to call, and narrates what happened.
Python owns every rule, dice roll, monster decision and saved value, so the model can
propose anything but can only change the game through legal actions.

**Core rule: the model proposes, the engine decides.**

> Status: weeks 1 and 2 of 3. Rules engine, schemas, save/resume, the LLM agent loop
> (Zhipu `glm-5.3-flash`), the terminal game and tests are done. The React GUI comes in week 3.

## The game

An 11 by 5 tile map with two zones joined by a gate that starts closed.

```text
###########
#..M.#....#      M  Odo the merchant: sells a sword for your bag of gold
#....G..g.#      G  gate: closed until you open it; you cannot see past it
#P...#....#      g  goblin: hidden at first; chases you once you enter the cave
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

Then create a file named `.env` in the project folder with your Zhipu key (it is in
`.gitignore`, so it never reaches GitHub):

```bash
ZAI_API_KEY=your-key-here
# optional: ZAI_BASE_URL (default https://api.z.ai/api/paas/v4), ZAI_MODEL (default glm-5.3-flash)
```

Check the key and find the right endpoint:

```bash
python scripts/smoke_test_zhipu.py
```

Takes 5 to 30 seconds. Expected result: at least one line ending in
`OK  {"action": "move", "argument": {"to": "merchant"}}`, then the `ZAI_BASE_URL=` line to add to `.env`.

## Play

```bash
python cli.py          # resume session "demo", or start it
python cli.py --new    # start over
```

Type what you want in plain words, for example `walk over to the merchant`, `buy the sword and equip it`,
`open the gate`. Under each line of story the terminal shows the agent's decisions:

```text
[exploration] > open the gate
  [planner]  interact {'target': 'gate'}
  [engine]   REFUSED target_not_adjacent: the gate is too far away.
  [planner]  move {'to': 'gate'}
  [engine]   LEGAL   player moved 3 tiles towards gate and arrived.
  [planner]  interact {'target': 'gate'}
  [engine]   LEGAL   The gate swings open.
  [planner]  done
  [narrator] writes
  » You spot the goblin.
  » The gate is now open.

The old oak gate groans on its hinges. Cold air spills out of the hillside, and in the dark
beyond, two yellow eyes blink at you.
```

Each turn takes a few seconds, depending on the model's response time. Quit with `/quit` or Ctrl+C;
every action is already saved. Running `python cli.py` again resumes from `saves/demo/state.json`.

### Reading the transcript

Every turn is also written to `saves/demo/transcript.md`: the observation the model was given, each
model call with what was fed to it, its reasoning and raw reply, how the engine responded (legal or
refused, dice, the goblin's turn, state changes, notices), and the narration. Open it in VS Code's
Markdown preview (Cmd+Shift+V). To print a single turn in the terminal, or rebuild the file from the
event log:

```bash
python scripts/show_log.py --event 3    # print turn 3
python scripts/show_log.py              # rebuild saves/demo/transcript.md from events.jsonl
```

## How the agent works

Three model roles share one model (`glm-5.3-flash`) but never one context. The engine sits in the
middle and is the only thing that changes the game.

| Role | Sees | Decides | Never sees |
| --- | --- | --- | --- |
| **Planner** | Compact state, recent journal, tool docs generated from the code | Which tool to call next, one at a time, reading each result; `decline`; `done` | Lore, narration, NPC facts |
| **NPC voice** (Odo) | His persona, his own memory, facts unlocked by the topic asked | What he says out loud | Anything he did not witness, facts nobody asked about |
| **Narrator** | Lore, the scene, this turn's story beats, NPC lines to quote, last narration | How the moment reads | Tool docs, monster HP, unseen things |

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
| Disclosure | Odo's facts unlock by topic and are marked as told, so he answers what you ask instead of reciting everything |
| Modes | Exploration: up to 3 tools per message. Combat: 1, so you decide every round. Ended: epilogue, then the session closes |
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
| More tool calls than the mode allows | Refused; the planner is told to finish |
| Network or API failure | Turn ends with a clear message; completed actions are already saved |
| Reasoning setting not supported by the API | Retried without it; noted in the transcript |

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

Takes about 1 second and needs no API key. Expected result: `127 passed`.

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
| `test_modes.py` | Combat allows one action per message; victory ends the game and writes an epilogue |
| `test_npc_and_notices.py` | NPC facts follow the state; notices report rolls, items and refusals; monster HP stays hidden |
| `test_transcript.py` | The readable transcript shows inputs, reasoning, replies and engine responses |
| `test_checks.py` | The consistency checker flags contradictions and passes clean narration |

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

```text
data/world.json        static content: map, items, NPC, gate, monster
gm/models/             Pydantic schemas and enums: the single definition of every file
gm/grid.py             walkable tiles, shortest paths, adjacency
gm/tools/              one module per action: validate, check (read-only), apply
gm/effects.py          what each item type does (trade, equip)
gm/behaviors.py        how each monster type decides (chase)
gm/engine.py           run_tool dispatcher, observe(), Game session, replay_step()
gm/scene.py            opening scene text built from saved state (no model call)
gm/storage.py          atomic save, load with version checks, event log
gm/perception.py       what the character can see and remembers
gm/modes.py            exploration / combat / ended, and the tool budget for each
gm/notices.py          player-facing system lines built from state changes
gm/conditions.py       `when` conditions for NPC facts and atmosphere hints
gm/transcript.py       the readable per-turn transcript
gm/witness.py          world events, the journal and NPC memories
gm/views.py            what each role sees: planner view, result diffs, narrator scene, story beats
gm/checks.py           narration consistency checks
gm/config.py           settings from .env (API key, endpoint, model)
gm/llm.py              Zhipu client with per-role reasoning, the three role prompts, tool docs from schemas
gm/agent.py            the three-role loop: planner, NPC voice, narrator; epilogue
cli.py                 terminal game showing model decisions and engine results
gm/migrations.py       upgrades for older schema versions
schemas/               exported JSON Schema files (regenerate with scripts/export_schemas.py)
scripts/               scripted playthrough, schema export, Zhipu smoke test, transcript viewer,
                       consistency checker, reasoning benchmark
tests/                 pytest suite
```

## Extending the game

| To add | Change |
| --- | --- |
| Another merchant, item or monster of an existing kind | `data/world.json` only |
| A new action (for example a persuasion check) | One module in `gm/tools/`, one `ActionName`, one registry entry |
| A new item effect (for example healing) | One effect model, one `ItemEffectType`, one handler in `gm/effects.py` |
| A new monster behavior | One function in `gm/behaviors.py`, one `Behavior` value |

After changing anything in `gm/models/`, run `python scripts/export_schemas.py` and commit the
`schemas/` folder; a test fails until you do.
