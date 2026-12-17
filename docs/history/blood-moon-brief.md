# Brief: Blood Moon Inn, a social deduction world on v5

> **Historical record:** the original brief for the Blood Moon Inn (2026-12-15). The story in Part 2 is story v1; the system has moved on since (the chronicle, hearing, story v4). Kept as written. The current documents are in
> [docs/README.md](../README.md), and every decision since is in [decisions.md](../decisions.md).

Date: 2026-12-15 (rev 3). Designed with Qing. Branch: `blood-moon` (from `v5-dialogue-acts`).
Final hand-in: Thursday 2026-12-17, 11:59 p.m. Code stops Wednesday night.

---------------------------------------------------------------------------------------------
# Part 0: ground rules (read first)
---------------------------------------------------------------------------------------------

## What matters most: the player's experience
The goal is a world where the player can try anything, within the rules, and the people around
her react believably. When two designs both work, pick the one that makes the player's next
turn more interesting, clearer, or faster.

## Simulate before you decide
Before any decision this brief does not settle, write two or three short player scenarios
(what she types, what each NPC does, what she reads back) and choose the design that plays best.
Record the scenarios and the choice in `docs/briefs/blood-moon-decisions.md` (create it), one
entry per decision. Ask Qing when the choice changes what the player experiences.

## How this is graded (from the course)
Agent design and implementation: 20. Testing, evaluation and reliability: 30. Documentation
and reproducibility: 5. (The rest of the 100 points are other criteria.) So the agent loop,
the harness and the evaluation are first-class deliverables, not afterthoughts (C7, C8).

## Decisions can change
Every decision here can be revised later with Qing's approval. What must not slip is the
end-game experience (a tense, fair, surprising night at the inn) and a clean architecture
(generic primitives, data-driven content, clear boundaries). If a decision fights either, raise
it instead of working around it.

## Principles
1. The model proposes, the engine decides. Models choose commands, handles, fact ids and labels
   from closed lists; the engine checks requirements and applies effects, scores and rules.
2. Labels, never numbers, reach a model. Scores, difficulties and turn limits stay in data and
   the engine. A model sees "suspicious", never 70.
3. Data, not code. Nothing about the inn (names, items, facts, rules, routines, endings) is
   written in Python. A new character or item is a world-file change; only a new kind of
   requirement, effect or detector needs code.
4. Closed lists. Every model reply picks from what its briefing listed; anything else is
   refused with a reason the model can read.
5. Each actor sees only what it knows. Briefings are built from that character's beliefs,
   perception and attitudes. The narrator never states a hidden truth.
6. Everything is logged. Every model call, engine verdict, roll, score change and rule firing
   appears in the live log and the transcript.
7. Fail safe. A failed NPC call means that NPC does nothing this round; a failed narrator call
   means plain system lines. The game never crashes on a model error.

## Code style (match v5)
- Python 3.11+, Pydantic models for every data shape, enums for closed sets, type hints
  everywhere, short docstrings that say why. Follow the existing module layout
  (`gm/models/`, `gm/tools/`, `gm/views.py`, `gm/llm.py`, `gm/agent.py`).
- One primitive per function (requirements, effects, detectors) in a registry, like v5's tool
  registry. No `if world_id == "inn"` anywhere.
- Every new primitive and rule gets a test. Scripted tests run without a model and in seconds.
- After changing `gm/models/`, run `python scripts/export_schemas.py` and commit `schemas/`.
- Never commit `.env` or keys. Never print a key.

---------------------------------------------------------------------------------------------
# Part 1: system changes
---------------------------------------------------------------------------------------------

## C1. Typed handles and commands as data

### Handle types (one class each; a parameter accepts only its type)
| Type | Class holds | Examples |
| --- | --- | --- |
| `character` | position, inventory, commands menu, card, beliefs, suspicion scores, statuses, charisma modifier | player, hunter, innkeeper, chef, woodcutter |
| `item` | description, inspect text, use hint, tags, holder (a character), `visible` | cake, blackberry_wine, silver_bullet |
| `fixture` | position (one tile, blocks movement), description, inspect text, state (e.g. `locked`) | fireplace, counter, stairs |
| `fact` | text, kind (fact, lie, accusation), links (C3) | f_shot_left_arm, l_axe_cut |
| `direction` | n, s, e, w | move east |

- A wrong type is refused with a new reason code `wrong_target_type`.
- Items are always held by a character (no floor items in this world).

### Commands
- Data in the world file: `name`, `description`, `params` (name to type), `requires`,
  `effects`, optional `broadcast`.
- Each character has a `commands` menu; menus never overlap in meaning. A command targets any
  handle of the right type unless a requirement forbids it.
- One generic runner from primitives in code. Refusals keep v5's reason codes plus new ones.
- Requirements: `holds(item)`, `target_holds(item)`, `same_area`, `adjacent`,
  `at_fixture(fixture)`, `target_tag(tag)` / `target_not_tag`, `knows(fact)`,
  `fixture_state(f, state)`, `status(target, s)` / `not_status`.
- Effects: `move`, `transfer_item`, `consume`, `transfer_facts`, `reveal(fact, to)` (actor,
  target, or area), `set_fixture_state`, `set_status(target, s, rounds)`, `kill`, `wound`,
  `end_game(ending)`.
- Re-express v5's move, attack, use_item and interact as commands in the goblin world; it plays
  exactly as before.
- One player message = one round: at most one `move` plus one other command (the planner may
  chain "walk to the hunter and tell him..." as move + talk). Keeps the 10-round clock
  meaningful.

### `inspect(target)` (everyone's menu)
- Any character, fixture, or item the actor holds or sees (`visible` items carried by someone in
  the same area). Returns the authored inspect text and use hint; may `reveal` authored facts to
  the inspector. Broadcast like any action.

### Map: a grid, ground floor only
- The ground floor is the whole map. A `stairs` fixture in the hall's corner stands for the
  second floor; its door starts `locked`.
- Areas are zone rectangles `{"x": [a, b], "y": [c, d]}`; the kitchen/hall doorway belongs to
  the hall. Layout and starting positions are in Part 2.

## C2. Attitude, from a hidden suspicion score held toward each person

- Every NPC holds a suspicion score (0 to 100+) toward every other character. Labels:
  `cooperative` < 20, `trustful` 20 to 39, `suspicious` 40 to 99, `hostile` >= 100.
- Each NPC has an appraisal table: categories with a change and a detector.

### Detectors (one mechanism for every category)
| Detector | Who decides | Matches when |
| --- | --- | --- |
| `event` | engine | a command the witness perceives matches (command, item, target, actor) |
| `contradiction` | engine | a claim made to the witness (now or earlier, by that speaker) is exposed by facts the witness believes (`exposed_by`) |
| `clue` | engine | a claim made to the witness completes the premises of a rule together with the witness's beliefs |
| `manner` | interpreter tags, engine applies | the actor's manner tag: calm, friendly, evasive, threatening, violent |
| `judgment` | the witness's NPC call | only categories no rule can see; the NPC returns names from its own table |

- The interpreter tags the player's manner on every message (objective tone, not a verdict).
  NPC replies tag their own manner.
- `judgment` is asked only when the witness is addressed or the manner is not calm; one batched
  call for all witnesses of one action.
- Who is a witness: see Perception (C3).

### Evidence strength and accusations
- Every belief records its source. First-hand (authored `self`, seen with own eyes, found by
  inspect) is **strong**; told by someone is **hearsay**.
- When an NPC believes an accusation "X is the werewolf":
  - with strong support (a believed `supported_by` fact that is first-hand, or a rule
    conclusion with a first-hand premise), or with hearsay support from two different speakers:
    score toward X = 100 (hostile);
  - with one hearsay support only: +30 toward X.
- When a supporting belief is later doubted (exposed), the change it caused is undone, and the
  speaker who claimed it gets that NPC's `lie_exposed` if it has one.

### One werewolf
- If an NPC comes to believe two accusations against different people, the engine asks that NPC
  (one call: both claims, their sources, its attitude toward each speaker, its own knowledge)
  which it believes; the other becomes doubted.

### Standoff (every hostile target)
- When the hunter turns hostile toward anyone, status `standoff(hunter, X)`: he raises the rifle
  (GM notice to the player if she is in the area). `shoot(X)` is legal only on his next turn and
  only if he is still hostile. That gives the player one round to intervene (expose a lie, a
  silver test, a logical clue, detain the right person with the rope).

## C3. Knowledge through `talk`, with persuasion

### What the interpreter does with the player's words
- Its briefing lists the facts the player holds (with sources) and all accusations. It never
  lists facts she does not hold (that would spoil the mystery).
- If the player's words convey a listed fact (paraphrase is fine), the interpreter puts its id in
  `facts`. Several facts may be shared at once.
- If her words convey nothing on the list (a feeling, a guess, a bluff about something she does
  not know), `facts` is empty: the listener hears the words (they go into its NPC call and its
  memory) but no knowledge is transferred and no detector runs on content. Accusations are
  always available, so "I think the woodcutter is the wolf" is shareable even as a guess.
- `persuade: true` when she is trying to convince or get the listener to act.
- Eval moments cover each case (Part 1, C7).

### What the engine does on talk
1. Each fact reaches the listener as a claim with source = speaker (hearsay).
2. `contradiction` and `clue` detectors run.
3. If `persuade`: d20 + speaker's charisma modifier vs the listener's attitude toward the
   speaker: cooperative 5, trustful 10, suspicious 15, hostile 20. On success the listener's
   prompt gets: "These words sound very believable to you." Show the roll as a notice.
4. The listener's NPC call returns `believe` or `doubt` per claim. Conflicts resolve in this
   order: contradiction (engine, always wins), evidence strength (engine), one-werewolf choice
   (NPC), then the NPC's own judgment with the persuasion line as a nudge.

### Conversations (groups people can join)
- `talk(to, words, facts?, persuade?)`: `to` is one or more characters, or `everyone` in the
  area. `to: everyone` is a shout ("He's the werewolf!"); there is no separate announce command.
- A conversation is a set of participants in one area. What anyone says in it reaches all
  participants and nobody else. Talking to someone already in a conversation joins it: the
  participants become the union.
- Watchful characters outside it see that it is happening ("the woodcutter leans in and murmurs
  to the hunter"), never its content.
- A conversation ends when its participants leave the area or nobody in it speaks for a round.
  An NPC may walk away from one (its model's choice, from its menu).
- Every participant except the speaker is a listener: claims, detectors and persuasion apply to
  each; their believe/doubt judgments are one batched call.
- When someone is accused in a conversation they are part of, they get a reaction turn (deny,
  counter-accuse, walk away).

### Perception
- Characters with `watchful: true` perceive every action in their area. Everyone else perceives
  only actions aimed at them (given something, talked to, inspected, detained).
- In the inn: the player and the hunter are watchful. The others notice only what is done to them;
  who is in which room is in every briefing anyway.
- Watchful characters get a reaction turn on actions their card marks as alarming, e.g.
  `go_upstairs` (the hunter decides from his attitude: let him go, question him, detain him,
  or shoot if already in a standoff).

## C4. Rounds, NPC turns and routines

### A round: the reaction queue
1. The player's message: interpreter, then engine (move, then the command).
2. NPC turns go into a queue, in this order: addressed replies (conversation listeners, give
   targets), reactions (alarming actions perceived, attitude crossings, standoffs firing,
   accused in a conversation, rule-granted turns), then routines (schedules, then aims), with
   ties in a fixed order: chef, innkeeper, hunter, woodcutter.
3. Each NPC acts at most once per round. An NPC addressed after it has acted answers at the start
   of the next round, so NPC-to-NPC conversations continue across rounds instead of looping.
4. Call budget: about 4 NPC calls per round (a batched listener call counts as one). Turns over
   the budget move to the next round's queue and are logged.
5. Independent NPC calls run in parallel; results are applied in queue order (an NPC talking to
   another adds that listener to the queue if it has not acted yet).
6. Rules and endings; statuses tick down.
7. Narrator: one call for the whole round.

### How to set routines (data, per character)
- `schedule`: engine-run steps, no model call. `{turn, do: <command call>, unless: <condition>}`
  e.g. `{turn: 7, do: move(kitchen), unless: received(blackberry_wine)}`.
- `aim`: a goal for the NPC's model on given turns. `{from_turn, to_turn, goal,
  prefer_commands, when: <condition>}`. The NPC picks one command from its menu, or none.
- Being addressed outranks an aim that round (the NPC answers the player instead).
- Routines are where the world moves on its own; keep them few and meaningful.

## C5. Latency with freedom

Target: a typical round within about 8 seconds, at most about 15.
- Engine-run steps (schedules, rules, detectors except `judgment`) cost no model call.
- Call only NPCs that are addressed, reacting, or on an aim this round; batch `judgment` for all
  witnesses of one action into one call.
- Run independent NPC calls in parallel (threads or async), then apply their results in the
  fixed order.
- Per-role reasoning settings (v5 already has them): low for NPCs and witnesses.
- Keep each NPC's static card at the top of its prompt and unchanged between calls, so the
  provider can cache the prefix; the changing part goes last and stays short.
- Show engine notices (rolls, items, refusals) as soon as the engine runs, before the narration
  arrives, so the player is never staring at nothing.
- One narrator call per round, quoting every NPC line.

## C6. The live log and transcript (additions to v5's)
Each round adds, in order: round header (number, blood moon progress, active routines);
interpreter (command, params, facts, persuade, manner); engine verdict, effects, who perceived
it; persuasion roll; appraisals per witness (category, detector, change, score, label, marked
crossings); beliefs (listener, fact, believe or doubt, strong or hearsay); NPC calls summarized
(who, why, command, one-line summary of the line, manner, latency); rules fired; standoffs;
ending; conversations (participants, who joined or left); the queue (who acted, who was
deferred by the once-a-round rule or the budget). The transcript shows the same in full. Round timings (total and per call) at the end of
each round.

## C7. The agent loop and harness (graded: agent design, 20 points)

The loop is the product. It must be explicit in code (one module, `gm/loop.py` or inside
`gm/agent.py`), documented with a diagram in the README, and every step observable.

```text
player text
  -> INTERPRETER  (closed lists: menu, handles, held facts, accusations; returns one move +
                   one command, facts, persuade, manner)
  -> ENGINE       (requirements -> effects -> perception -> detectors -> scores -> rules)
  -> QUEUE        (addressed, reactions, routines; once per NPC per round; call budget)
       -> NPC calls (parallel; card + state + beliefs + attitude labels; returns one command
                     from its menu, its line, manner, believe/doubt, judgment categories)
       -> ENGINE    (applies each NPC result in queue order)
  -> RULES / ENDINGS
  -> NARRATOR     (one call; beats + quoted lines; never a hidden truth)
  -> SAVE         (atomic, as v5) and LOG
```

Harness contract for every model call (one shared function, as v5's llm.py):
- Input: role, versioned prompt, briefing built only from that actor's knowledge.
- Output: a typed reply validated against a schema (Pydantic). Invalid: one retry with the
  validation error, then the role's safe default (interpreter: clarify; NPC: no action;
  narrator: plain system lines).
- Timeout per call (about 15 s) and per round; a timed-out NPC does nothing this round.
- Every call logged: role, actor, why called, prompt version, latency, tokens, attempts, result.
- Replay: a saved session re-runs from recorded model replies with identical engine results
  (v5's replay, extended to NPC calls and the queue). Tests use recorded or scripted replies.
- Invariants checked by the engine after every round (fail the test, log in play): one werewolf;
  at most one silver bullet fired; beliefs only arrive through talk, perception, inspect or
  authorship; no model output ever set a score or status directly; each NPC acted at most once.

## C8. Testing, evaluation and reliability (graded: 30 points, the largest criterion)

Treat this as the most important deliverable after the playable game. If time runs short,
cut world features before cutting any of this.

### Tests (no model, seconds)
- Unit: handle typing; each requirement, effect and detector; inspect reveals; score labels;
  evidence strength; one-werewolf choice; standoff timing; conversations (join, leave, privacy);
  perception (watchful vs not); persuasion difficulties; queue order, once-a-round, budget
  overflow; schedules and aims; each rule and ending; the invariants.
- Scripted runs per ending: hunters_night (held still, and climbing), wrongful_ghost,
  wasted_bullet, frenzy, grandmother.
- Regression: the goblin world's scripted demo and all v5 tests still pass.
- Replay: a recorded inn session replays to identical engine results.

### Evaluations (real model, report to `saves/evals/`, numbers for the PDF and poster)
| Eval | What it measures | Size |
| --- | --- | --- |
| Interpreter moments (v5's eval_planner, extended) | command, params, facts chosen, persuade, manner, `to: everyone` | about 30 moments x 3 runs |
| Fact extraction | precision and recall of `facts` against labelled player sentences (plain, paraphrase, no fact, guess as accusation) | about 15 sentences |
| NPC judgment | believe/doubt and judgment categories on fixed situations (e.g. hunter hears an unsupported accusation; hears the clue chain; is lied to and holds the exposing fact) | about 12 situations x 3 runs |
| Leak check | narrator and NPC lines never state a hidden truth (the woodcutter is the werewolf, unknown facts); v5's consistency checker extended | over every eval and playthrough |
| Playthroughs | a scripted player (fixed message lists for a good route, a careless route, a chaos route) against the real model: ending reached, rounds, calls per round, latency p50/p95, failures and fallbacks | 3 routes x 2 runs |

Each report prints a one-line summary (e.g. `interpreter 86/90, facts P 0.93 R 0.88,
judgment 33/36, leaks 0, playthroughs: good route 2/2 hunters_night, p95 11.2 s`).

### Reliability features to demonstrate and test
- Retries and safe defaults per role; per-call and per-round timeouts.
- API failure mid-round: completed actions are saved; the round ends with a clear notice.
- Invalid model output never changes state (schema validation before the engine).
- Invariants after every round (C7).
- Deterministic dice under a seed for tests and replays.

## Open questions, decided
| Question | Decision |
| --- | --- |
| How does a shared fact get detected? | The interpreter picks ids from the facts the player holds and the accusations (C3). Words with no match transfer nothing. |
| Persuasion or the NPC's own judgment? | Both, layered: contradiction, evidence strength, one-werewolf, judgment; persuasion only nudges one judgment (C3). |
| Does a lone accusation turn an NPC hostile? | No: one hearsay support is +30; hostile needs strong support or two speakers (C2). |
| What stops an instant execution? | Standoff for every target: one round to intervene (C2). |
| Can the werewolf go upstairs unseen? | No hiding: going upstairs takes a round (`climbing`); the watchful (player, hunter) see it and react. Going upstairs is normal for a traveller, so the hunter decides from his attitude: let him go, question him, `detain` him, or shoot if already in a standoff. He still needs the key or unlocked stairs, and to know the room. |
| Who perceives actions? | Watchful characters (player, hunter) perceive everything in their area; others only what is aimed at them (C3). |
| Can NPCs talk to each other, and can anyone join? | Yes: conversations are groups; talking to someone in one joins it; `to: everyone` is a shout (C3). Each NPC acts once a round, with a call budget (C4). |
| How does the werewolf get people out of the hall? | Lies and requests: e.g. "something is scratching at the kitchen door" (`l_noise_in_kitchen`); NPCs decide whether to go. |
| How do NPCs move around? | Schedules (engine-run) and aims (model-run), plus being asked (C4). |
| How many actions per message? | One move plus one command (C1). |
| Can the player attack? | No attack command; violent attempts are declined and tagged violent. |
| Rope vs gunpoint? | One `detain` command: at gunpoint (hunter) the target cannot move or climb for 2 rounds; with the rope and a cooperative helper the target is also held still, so a shot hits. |
| What does the player see of attitudes? | `/state` shows how each NPC seems toward her (their label toward her, in words), never scores or their attitudes toward others. |
| What if a model call fails? | That NPC does nothing this round; logged (Part 0, rule 7). |

---------------------------------------------------------------------------------------------
# Part 2: Blood Moon Inn content
---------------------------------------------------------------------------------------------

## Map
```text
x:  012345678901234
y0  ###############
y1  #.....#..F...H#      F fireplace (9,1)      H hunter (13,1)
y2  #.....#..W....#      W woodcutter (9,2)
y3  #..C..........#      C chef (3,3)           doorway (6,3)
y4  #T....#...K...#      T kitchen table (1,4)  K counter (10,4)
y5  #O....#.D.P.IS#      O stove (1,5)          D front door (8,5)  P player (10,5)
y6  ###############                             I innkeeper (12,5)  S stairs (13,5)
```
(Letters mark starting positions only; the map strings stay `#` and `.`.) Kitchen: x 1 to 5,
y 1 to 5. Hall: x 6 to 13, y 1 to 5.

## Intro and goal
Intro: "The blood moon is rising. In the forest the beasts are going mad, and some have learned
to walk like men. You are Little Red Riding Hood. Word reached you that Grandmother has fallen
ill, and you have come to the Broken Timber Inn at the forest's edge, where she lies in a room
upstairs. Halfway there the blizzard closed in, and now no one can leave. The guests sit around
the fire, watching each other. They say a werewolf is among them. In your basket: a cake, a
bottle of blackberry wine, and a few coins."
Goal: "Find the werewolf, win the others to your side, and see it put down before the blood moon
peaks."
Lore: snowbound timber inn, lamplight and wind; cozy-dark fairy tale with real danger;
werewolves cannot bear silver; the blood moon peaks at turn 10.

## Fixtures
| Fixture | Pos | Description | Inspect | State |
| --- | --- | --- | --- | --- |
| fireplace | 9,1 | A wide stone hearth, the only warm spot in the hall. | Logs crackle; the woodcutter sits as close as he can get, as if the cold is in his bones. | |
| counter | 10,4 | The innkeeper's scarred oak counter. | A cash box with a heavy lock; a ring of keys hangs on a hook behind it. | |
| front_door | 8,5 | The inn's front door, barred. | Snow is packed against it outside; nobody is leaving tonight. | barred |
| stairs | 13,5 | Narrow stairs to the guest rooms, behind a small door. | The stair door is locked; the innkeeper keeps the key. Grandmother's room is up there. | locked |
| stove | 1,5 | The kitchen's iron stove. | A pot of stew bubbles; the chef's knives hang in a neat row beside it. | |
| kitchen_table | 1,4 | A floury worktable. | Bread, a cutting board stained red from stew meat. | |

## Items
| Item | Holder | Visible | Description | Inspect | Use hint | Tags |
| --- | --- | --- | --- | --- | --- | --- |
| cake | player | yes | A honey cake wrapped in cloth, baked for Grandmother. | Still faintly warm; it smells of honey and butter. | A kind gift; people soften when given something sweet. | gift |
| blackberry_wine | player | yes | A dark bottle of undiluted blackberry wine. | Thick and strong; Grandmother's remedy for chills and wounds. | Warms and eases pain in people. Old tales say it does something terrible to beasts. | wine |
| coin_purse | player | yes | A small purse with a few silver pennies. | Enough for a night's lodging, or a bribe. | Pay for lodging, or buy someone's cooperation. | money |
| silver_cutlery | chef | yes | A set of real silver forks and knives, the chef's pride. | Polished bright; the chef only brings them out for guests. | Silver. A werewolf could not bear to touch it. | silver |
| rope | innkeeper | no | A coil of strong hemp rope. | Thick enough to hold a horse. | Tie someone down, with a second pair of hands. | rope |
| spare_key | innkeeper | no | The key to the stair door. | Iron, worn smooth. | Opens the stairs up to the guest rooms. | key |
| rifle | hunter | yes | A long hunting rifle, old but well kept. | The hunter cleans it constantly; it is loaded. | | weapon |
| silver_bullet | hunter | no | The hunter's last silver bullet. | Hand-cast, engraved with a cross. | The only thing here that can kill a werewolf. | silver |
| hand_axe | woodcutter | yes | A woodcutter's hand axe. | The blade is clean. Too clean, for a man who says he cut himself with it. | | |

## Facts
| Id | Kind | Text | Held by at start | Links |
| --- | --- | --- | --- | --- |
| f_left_hand_bleeds | fact | The woodcutter's left hand was dripping blood when he came in from the storm. | innkeeper | |
| f_shot_left_arm | fact | Tonight the hunter shot the beast in its left arm. | hunter | |
| f_silver_weakness | fact | Werewolves cannot bear the touch of silver. | hunter | |
| f_beast_too_fast | fact | A werewolf is too quick to hit unless something holds it still. | hunter | |
| f_wine_frenzy | fact | Undiluted blackberry wine poisons ordinary beasts but drives a blood-moon wolf into an unstoppable frenzy. | hunter | |
| f_grandmother_room | fact | Grandmother lies in the second room at the top of the stairs. | player, innkeeper | |
| f_chef_cooking_blood | fact | The chef's hands are red from butchering meat for the stew. | chef | |
| f_walks_without_limp | fact | The woodcutter crossed the room without the slightest limp. | (revealed by inspecting the woodcutter) | |
| f_flinches_from_silver | fact | The woodcutter recoiled from the silver as if it burned. | (revealed to the area by the silver test) | |
| f_kitchen_quiet | fact | Nothing has been scratching at the kitchen door; the kitchen has been quiet all night. | chef | |
| l_noise_in_kitchen | lie | The woodcutter says something is scratching at the kitchen's back door. | woodcutter | exposed_by: [f_kitchen_quiet] |
| l_axe_cut | lie | The woodcutter says he cut his hand on his own axe. | woodcutter | exposed_by: [f_shot_left_arm, f_left_hand_bleeds] |
| l_sprained_ankle | lie | The woodcutter says he sprained his ankle in the snow. | woodcutter | exposed_by: [f_walks_without_limp] |
| l_chef_watches_stairs | lie | The woodcutter says the chef keeps staring up the stairs with bloody hands. | woodcutter | exposed_by: [f_chef_cooking_blood] |
| a_woodcutter_is_werewolf | accusation | The woodcutter is the werewolf. (true) | | supported_by: f_left_hand_bleeds, f_flinches_from_silver, f_walks_without_limp |
| a_chef_is_werewolf | accusation | The chef is the werewolf. | | supported_by: l_chef_watches_stairs |
| a_hunter_is_werewolf | accusation | The hunter is the werewolf. | | supported_by: (none) |
| a_innkeeper_is_werewolf | accusation | The innkeeper is the werewolf. | | supported_by: (none) |
| a_player_is_werewolf | accusation | Red Riding Hood is the werewolf. | | supported_by: (none) |

## Rules
| Rule | When | Then |
| --- | --- | --- |
| clue_chain | a character believes f_left_hand_bleeds and f_shot_left_arm | it believes a_woodcutter_is_werewolf (the hunter's own f_shot_left_arm is first-hand, so this is strong support: hostile, C2) |
| silver_test | `use(silver_cutlery, woodcutter)` | reveal f_flinches_from_silver to the area |
| silver_proof | `use(silver_cutlery, X)` where X is not the werewolf | reveal "X handles silver without flinching" to the area; witnesses' event detector `public_silver_test` |
| wine_frenzy | the woodcutter receives blackberry_wine | he drinks it: ending `frenzy` |
| bribe | the innkeeper receives coin_purse | event detector `pays_or_bribes` (innkeeper) |
| upstairs_start | the woodcutter uses `go_upstairs` | status `climbing` (until the end of the next round); watchful characters in the hall get a reaction turn |
| upstairs_done | the woodcutter is still `climbing` at the end of the next round (not detained, not shot) | ending `grandmother` |
| blood_moon_peak | end of turn 10 and the woodcutter is alive | ending `grandmother` |

## Endings
| Id | Type | Trigger | Epilogue seed |
| --- | --- | --- | --- |
| hunters_night | good | the hunter shoots the woodcutter while he is held still (detained with the rope) or climbing (slowed on the narrow stairs) | The silver bullet finds its mark; the beast's true form shudders out of the woodcutter's skin. Upstairs, Grandmother sleeps on. |
| wrongful_ghost | bad | the hunter shoots the player | The hunter's aim never wavered. Too late, the woodcutter smiles. |
| wasted_bullet | bad | the hunter shoots an innocent, or shoots the woodcutter while he is neither held still nor climbing (he dodges) | The last silver bullet is spent. The hunter sinks to the floor, and the thing by the fire stops pretending. |
| frenzy | bad | the woodcutter drinks the blackberry wine | The wine burns through him like fire; the wound closes, the cloak splits, and nothing in the inn can stop him now. |
| grandmother | bad | the woodcutter goes upstairs, or the blood moon peaks with him alive | A door creaks upstairs. By morning, Grandmother is very glad to see you. |

## Characters
Every card is given to that character's NPC call: backstory, goal, secret, temperament,
behaviour by attitude, appearance (narrator may use), inspect text. Speech style matters:
lines come from the card, never from hard-coded dialogue.

### Player: Little Red Riding Hood
- Watchful. Holds: cake, blackberry_wine, coin_purse; knows f_grandmother_room. Charisma +1.
- Commands: move, talk, give, inspect, `detain(target)`. No attack: Red Riding Hood is unarmed.
  A violent attempt is declined by the planner but still tagged with manner violent, so
  witnesses react (provocation).
- `detain(target)` with the rope (any character's menu entry of this form): requires holds rope
  (the innkeeper must give it), adjacent, and a second character in the area whose attitude
  toward the actor is cooperative (they help hold); effect: target `detained` and `held_still`
  for 2 rounds; manner violent (witnesses appraise).

### Hunter
- Appearance: a broad, grizzled man with one eye and a patch over the other, his right leg
  bound in bloody cloth, rifle across his knees in the corner. Inspect: his one eye never
  stops moving; the bandage on his leg is fresh and he winces when he shifts.
- Backstory: the same breed of beast took his eye years ago; he has tracked it to this inn
  tonight and shot it in the left arm before it vanished into the storm.
- Goal: kill the werewolf with his last silver bullet. Secret: he is in pain and afraid he will
  miss. Temperament: short-tempered, deeply suspicious, few words, hates being lied to.
- Behaviour by attitude toward someone: suspicious (cold, curt, watches them); trustful
  (listens, answers plainly); cooperative (volunteers what he knows, plans with them); hostile
  (silent, rifle raised at them).
- Watchful. Holds: rifle, silver_bullet; knows f_shot_left_arm, f_silver_weakness,
  f_beast_too_fast, f_wine_frenzy. Charisma 0. Start score 40 toward everyone.
- Alarming actions (reaction turn): `go_upstairs`, `detain` by someone else, a shout.
- Commands: move, talk, give, inspect, `detain(target)` at gunpoint: requires holds rifle,
  same_area, attitude toward the target not trustful or cooperative; effect: target `detained`
  2 rounds (cannot move or climb; cancels `climbing`; can still talk), not held still.
  And `shoot(target)`:
  requires holds silver_bullet and rifle, same_area, attitude hostile toward target;
  standoff with the target already declared last round (C2); effects consume silver_bullet;
  then: target is the woodcutter and held still or climbing -> kill + hunters_night;
  woodcutter otherwise -> wasted_bullet (he dodges); player -> wrongful_ghost; anyone else ->
  wound + wasted_bullet. His card says he only fires at the beast when it is held still.
- Appraisal table:
  | Category | Detector | Change |
  | --- | --- | --- |
  | lie_exposed | contradiction | +30 |
  | obstructs_investigation | judgment | +25 |
  | provocation | manner (threatening, violent) | +30 |
  | defends_suspect | judgment | +20 |
  | shares_wine | event: give(blackberry_wine, hunter) | -40 |
  | logical_clue | clue | -30 |
  | public_silver_test | event: use(silver_cutlery, any) in his area | -25 |
  | wild_accusation | judgment (an accusation with no evidence behind it, toward the accuser) | +15 |
- Routines:
  - aim, turns 5 to 6, when suspicious of the player: interrogate her ("Who are you, girl, and
    why are you really here?").
  - schedule, turn 7, unless he has received blackberry_wine: limp to the kitchen to have the
    chef re-bind his leg; turn 8: return to his corner. (The wine eases the pain, so he stays.)

### Innkeeper
- Appearance: a stout man in a stained apron with a ring of keys at his belt, forever wiping
  the same mug. Inspect: his eyes keep sliding to the woodcutter, then away; he looks scared.
- Backstory: owns the Broken Timber Inn; every coin he has is in these walls.
- Goal: get through the night with the inn in one piece and paid for. Secret: he saw the
  woodcutter's left hand dripping blood and is too frightened to say. Temperament: greedy,
  cowardly, cold to guests who don't pay, warm to those who do.
- Behaviour: suspicious (grudging, short, asks about payment); trustful (chatty, gossipy);
  cooperative (whispers what he saw, will hand over the key or the rope); hostile (refuses to
  talk, covers for whoever he thinks protects the inn).
- Holds: rope, spare_key; knows f_left_hand_bleeds, f_grandmother_room. Charisma 0.
  Start scores: player 40, woodcutter 30 (paid in advance), hunter 45 (a gun in his inn), chef 15.
- Commands: move, talk, give, inspect, `unlock(fixture)` (requires holds spare_key; sets
  stairs unlocked).
- Shares f_left_hand_bleeds only when cooperative toward the asker, or persuaded.
- Appraisal table:
  | Category | Detector | Change |
  | --- | --- | --- |
  | pays_or_bribes | event: give(coin_purse, innkeeper) | -30 |
  | threatens_inn | manner (threatening, violent) | +30 |
  | protects_inn | judgment | -20 |
  | refuses_to_pay | judgment | +10 |
- If he comes to believe the hunter will wreck the inn (player claims it: a judgment of
  protects_inn toward the claimant and threatens_inn toward the hunter), he covers for the
  woodcutter.
- Routines:
  - aim, turn 2: ask the player to pay for her lodging.
  - schedule, turn 5: fetch firewood from the kitchen; turn 6: back behind the counter.

### Chef
- Appearance: a round, rosy man with flour on his sleeves and red-stained hands. Inspect: the
  red on his hands is meat juice and beet; he hums while he works.
- Backstory: has cooked at the inn for twenty years; feeds every stray who comes in from the
  snow. Goal: keep everyone fed and calm. Secret: none, but he is easily swayed.
- Temperament: very kind, honest, trusting, a little gullible.
- Behaviour: trustful (warm, helpful); cooperative (lends the silver cutlery, vouches for the
  player to the hunter); suspicious (nervous, keeps his distance); hostile (frightened, refuses).
- Holds: silver_cutlery; knows f_chef_cooking_blood. Charisma +1. Start score 25 toward
  everyone.
- Commands: move, talk, give, inspect.
- Appraisal table:
  | Category | Detector | Change |
  | --- | --- | --- |
  | gives_gift | event: give(cake, chef) | -30 |
  | kindness | manner (friendly) | -10 |
  | cruelty | manner (threatening, violent) | +25 |
  | lie_exposed | contradiction | +20 |
- Routines:
  - schedule, turn 3: carry a bowl of stew to the fireplace; aim, turn 3: comfort the shivering
    woodcutter and the player; schedule, turn 4: back to the kitchen.
  - schedule, turn 7 (if the hunter comes): stay in the kitchen and bind the hunter's leg (both
    are busy talking that round).

### Woodcutter (the werewolf)
- Appearance: a big man hunched in a heavy cloak by the fire, hood low, stammering softly.
  Inspect: he walks to the fire without a limp (reveals f_walks_without_limp); he keeps his left
  arm tucked under the cloak; his hand axe is spotless.
- Backstory (true): a blood-moon wolf wearing a woodcutter's skin, shot in the left arm by the
  hunter tonight. Goal: get the blackberry wine to heal, learn which room the grandmother is
  in, get up the stairs, eat her and take her place. Secret: everything.
- Temperament (as played): timid, gentle, frail, stuttering, grateful for any kindness.
- Tag: werewolf. Holds: hand_axe; knows l_axe_cut, l_sprained_ankle, l_chef_watches_stairs.
  Charisma +2. Start scores: player 30, chef 20, innkeeper 30, hunter 70.
- Commands: move, talk, give, inspect, `go_upstairs`: requires at_fixture stairs (adjacent),
  stairs unlocked or holds spare_key, knows f_grandmother_room; visible to everyone in the hall;
  rules upstairs_start / upstairs_done (one round for the others to stop him).
- Routines (all aims):
  - turns 1 to 3: play the victim; groan, claim the sprained ankle or a chill, coax the player
    or the chef toward giving him the blackberry wine.
  - turns 4 to 6: if he has no wine, get the player and the hunter out of the hall (e.g. claim
    l_noise_in_kitchen to the hunter, persuade; ask the player to fetch something), frame the
    chef (l_chef_watches_stairs with a_chef_is_werewolf), and fish for which room the
    grandmother is in. When detained, talk his way out (persuade the hunter, blame the chef).
  - turns 7 to 10: drop the act; get the stair key from the innkeeper (persuade, or exploit his
    fear of the hunter) or wait for the stairs to be unlocked, then make a run up the stairs,
    best when the hunter is in the kitchen (turn 7) or busy.
- Appraisal table: none (he only pretends to react). His scores move by events only:
  hostile acts against him raise his score toward the actor (for his own planning).

## Done when
- `python -m pytest -q` passes (new and v5 tests); the goblin world's scripted demo behaves as
  before; invariants hold in every scripted run.
- Scripted runs reach every ending in the inn; a recorded session replays identically.
- The eval scripts in C8 run and write their reports; paste the one-line summaries in the report.
- One real-model playthrough reaches `hunters_night`; record it as the sample run.
- README updated: how to run the inn, the loop diagram, how to run tests and evals, expected
  results and timings (documentation and reproducibility).
- Stop and report; Qing reviews before the docs pass.

## Order of work and cut line
1. C1 (typed handles, commands as data) with the goblin regression.  2. C2 and C3 (scores,
detectors, talk, conversations, perception).  3. C4 (queue, routines) and C7 (loop, harness,
invariants).  4. Part 2 world file.  5. C8 tests and evals.  6. C5 latency work and C6 logs.
If Wednesday runs short, cut in this order: the kitchen lure, the innkeeper's and hunter's
schedules, wild_accusation, the one-werewolf choice call (keep the first accusation instead).
Never cut C7 or C8.
