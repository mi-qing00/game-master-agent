# Agent design

The model agents: what each one sees, what it decides, how its reply is checked, what happens when it fails,
and how its work is observed. The engine around them is in [system-design.md](system-design.md). Numbers like
(D39) point to [decisions.md](decisions.md).

Contents

1. [The rule every agent follows](#1-the-rule-every-agent-follows)
2. [The agents](#2-the-agents)
3. [The harness: one way to call a model](#3-the-harness-one-way-to-call-a-model)
4. [The interpreter](#4-the-interpreter)
5. [NPC agents](#5-npc-agents)
6. [The witness call](#6-the-witness-call)
7. [The narrator](#7-the-narrator)
8. [The reaction judge](#8-the-reaction-judge)
9. [Keeping secrets out of prompts and replies](#9-keeping-secrets-out-of-prompts-and-replies)
10. [Prompts suggest, they do not direct](#10-prompts-suggest-they-do-not-direct)
11. [Observability](#11-observability)
12. [The goblin world's agents](#12-the-goblin-worlds-agents)
13. [Agent design decisions at a glance](#13-agent-design-decisions-at-a-glance)

---

## 1. The rule every agent follows

**The model proposes, the engine decides.** Every agent replies with one JSON object in a closed shape, naming
things only from lists it was given. Code checks the reply; the engine applies it or refuses it. No agent
writes to the state, and no agent sees a number the engine uses to decide (scores, difficulties, HP).

Each agent sees only what its character could know, built fresh each call from the state and the chronicle by
`gm/social/prompts/views.py`. Agents never share a context: the same model plays every role, but each call
gets its own messages.

## 2. The agents

All use `glm-5.3-flash`. Prompt versions are logged with every call, so a recording shows which prompt
produced each reply.

| Agent | When | Sees | Decides | Never sees | Version |
| --- | --- | --- | --- | --- | --- |
| **Interpreter** | Once per player message | The player's deeds, her facts, the people in sight with where they stand, the layout, who is in earshot, a recap of what she heard and saw in the last 3 rounds | The kind of message; one walk, her spoken lines (to whom and why, volume, quoted facts, persuade, manner), at most one deed | Others' minds, scores, hidden items, the story's truth | interpreter-13.2 |
| **NPC** (one per turn, in parallel) | When an event or a standing aim gives it a turn | Its card, its goal, why it acts now, the people here, what it holds, its attitudes as words, what it feels, what it knows and doubts, claims to judge, its own view of the chronicle, who it is talking with, whom its words go to when it names no one, its own last turn and what came of it, who is in earshot, the facts it may share | A private intent, one walk, at most one deed, words with `to` and volume, a gesture, quoted facts, verdicts on every claim, judgments | Other minds, hidden statuses, the facts it must keep, anything it did not perceive | npc-10.1 |
| **Witness** (one per character, in parallel) | When a character has claims to judge or saw a deed aimed at it or done in anger, but got no turn | Its goal, secret, temperament and how it treats people; the same judgment view as its turn: attitudes, feelings, what it knows and how, doubts, claims (with any accusation they would replace), its own view of the chronicle | Verdicts and judgments only, no words or deeds | Every other character, and everything an NPC never sees | witness-8.0 |
| **Narrator** | Once per round | The player's view of the round as ordered beats, with each spoken line as a slot; the scene; whether the night ends | Prose around the slots | Gestures, hidden facts, other minds, the epilogue | narrator-9.2 |
| **Reaction judge** | After play, never on the game's path | The exact messages one NPC got and its reply | Four labels: follows, leak, outside knowledge, story | Nothing hidden from it; it reviews | judge-1.1 |

## 3. The harness: one way to call a model

`gm/core/harness.py` `call_model` is the only way the inn calls a model:

```text
build messages ──▶ model (timeout 15 s) ──▶ parse JSON ──▶ schema (Pydantic) ──▶ check(reply)
                                                │ any problem                         │ a problem
                                                ▼                                     ▼
                                 one retry, with every problem stated ◀─────────────┘
                                                │ still wrong, or a timeout or an error
                                                ▼
                                       the role's safe default
```

- **One retry, with every reason.** The retry message quotes the problems in the engine's own words ("as
  things stand you cannot give: the Hunter is not next to you"), so the model can correct itself (D37). Every
  problem comes at once, numbered, and a schema failure lists every field, so one retry can fix them all
  (D53).
- **Cosmetic fields are trimmed, not refused.** A long intent or gesture is cut at a word and noted in the
  record; refusing it spent the retry, and sometimes the turn, on something no one acts on (D53).
- **Each attempt is reported as it happens** to an `on_attempt` listener: the live log writes an `attempt`
  record with the problem, and `CallRecord.errors` keeps one problem per attempt (D53).
- **Safe defaults** never invent a deed: the interpreter's is a clarify ("I lost the thread there; nothing
  happened. Try again."); an NPC's is an empty turn; the witness's is no verdicts; the narrator's is the engine
  telling the beats itself.
- **Replies ignore unknown keys** (world files stay strict), so an extra key costs nothing (D24).
- **Every call is recorded** as a `CallRecord`: role, actor, why, prompt version, messages, raw reply, the
  accepted decision as data, outcome (`ok`, `retried`, `default`, `timeout`, `error`) and time. The record is
  what replay, demo mode and the session review read (D50).
- **NPC calls in a wave run in parallel**; the engine applies their replies in queue order.

## 4. The interpreter

**Job.** Turn the player's free text into game actions, without writing story or deciding outcomes.

**Reply.** `kind` (act, question, clarify, decline), `intent`, `move`, `command` and `params`, `lines` (each
with `to`, `basis`, `volume`, `words`, quoted `facts`, `persuade`, `manner`), the deed's `manner`, and a
`question` or `reason` for clarify and decline.

**Why one call.** A planner loop (as in the goblin world) took 3 to 6 s before any NPC spoke. One call returns
the walk, the lines and the deed together (D8).

**Design choices:**

- **Lines are how she speaks.** One message may say different things to different people, beside a deed.
  Lines are said first, then the deed, so "help me hold him!" comes before the tie-down (D21, D28).
- **Each line says why it goes where it goes** (`basis`: named, answer, continues, room). The check sends a
  line back when the reason does not fit: an answer to someone who said nothing to her, a conversation she was
  not in. `named` is not checked, because a word match cannot verify a reference like "you at the counter"
  (D39).
- **A recap, built by the engine.** The interpreter sees what she perceived in the last rounds (lines heard,
  things seen), taken from the chronicle. It costs no call and cannot hold anything she did not witness. A
  model-written summary was rejected: an extra call and a place for knowledge to leak (D39).
- **Each line has its own manner.** "Thank you" to one person and a threat to another are read apart; a walk
  is calm when the message has a deed (D20, D30).
- **The volume is the model's choice**, with one generated sentence on how far each volume carries (D45).
- **The reading is dry-run.** A reading whose walk leaves its deed out of reach, whose addressee would not hear
  it, or whose params do not fit the command goes back once. A refusal that is true of the world (no rope,
  people in the way) still goes through, because she should hear it (D41, D45, D49).
- **Clarify is a real answer.** When the words could go to different people, it asks "to whom?" (D39).

## 5. NPC agents

**Job.** Play one character for one turn: decide whether and how to act and speak.

**Reply.** `intent`, `move`, `command` and `params`, `words` with `to` and `volume`, `gesture`, quoted `facts`,
`beliefs` (a verdict for every claim) and `judgments`. The same shape as the player's reading, so the engine
applies both the same way (D9). Words with a deed are said right after it (D27).

**One way to speak.** Speech is never a command for an NPC: `talk` is left out of its command list, and its
words always travel with `to` and `volume`. With `to` null the engine's default listener applies (whoever
addressed it, the one its deed is aimed at, the one it walks up to, the one it is talking with), and the
briefing states the result instead of the rule: `YOUR WORDS GO TO (when "to" is null): ["hunter"]`, or "no one
yet: name whom you speak to" (D53).

**What the prompt holds** (in this order): the card (temperament, traits, drives), the goal, why it acts now,
where it is and whether it is held, the people here with where they stand, what it holds, its attitudes as
words, what it feels (a mood as a feeling), what it knows and doubts, claims to judge with the evidence behind
each, what it perceived this round, what it perceived earlier tonight (dated), who it is talking with, who is
in earshot, the facts it may share, its deeds, and the handles it may name. Right after why it acts now comes
its own last turn: what it meant and what came of it, refusals with the engine's reason (D53).

**The reply check** (`check_npc`) sends a reply back once when:

- the deed is not one of its commands, or `to` names itself or someone who is not a person;
- it lists a fact it may not share, or one it keeps to itself ("rewrite your words");
- its words would reach no one (it names the people present; "everyone" only to shout);
- its gesture gives away something it keeps;
- its words or gesture hand over an item it does not hold, or one no command in the reply moves (D46). A
  hand-over word must act on the item as a verb ("hands her the knife", not "eyes on his hands"), and the
  problem quotes the words that matched (D53);
- someone who would hear the words may not hear a guarded fact in them;
- a claim has no verdict, or a judgment is not one of its categories;
- the plan fails on a scratch copy of the state, judged from where its walk ends: "as things stand you cannot
  talk: the Hunter is not in the kitchen" (D37, D47, D49);
- the person it addresses would not hear it from where it will stand (D45).

All of them are reported together. A second miss falls back to the safe default, except for words that reach no
one: then the walk and deed still happen and only the words go unsaid (D32).

**Refusals say what would work.** A requirement may carry a remedy, worked out from world data and the actor's
own commands, so "the Chef is not holding the silver knife" goes on "he has no way to pick things up; only
someone who can could fetch it". A remedy says whose hands a visible item is in, never where a hidden one lies
(D53).

**A private intent.** A few words on what the character wants from the turn. It is never said, seen or
recorded in the chronicle, and it can disagree with what the character did; demo mode shows the two side by
side, which is the point (D50).

## 6. The witness call

**Job.** A character who heard claims, or saw a deed aimed at it or done in anger, but got no turn (past the
budget, or a bystander) still judges what it perceived. Each gets its own call (`r{n}:witness:{npc}`), in its
own context, run in parallel after the NPC waves (D54). The calls have their own budget,
`witness_calls_per_round`; past it, claims wait for the character's next turn or call.

**Input.** The same judgment view an NPC turn reads (`JudgmentView` in `gm/social/prompts/judgment.py`):
attitudes, feelings, what it knows and how it learned it, doubts, claims to judge, and its memory of this round
and earlier, from its own view of the chronicle. The same judging rules, the same judgment table, the same reply
check. A test keeps the two briefings' judgment lines identical, so a verdict does not depend on which path
asked for it. It never sees anyone else's card: one character per context is what keeps one character's secret
from shaping another's verdict.

**One werewolf, decided while judging.** A claim that would replace an accusation the character already
believes says so ("conflicts with", and why the old one is held). Believing it is the choice, and the engine
drops the older belief, unless the older one rests on the character's own evidence and the new one does not
(D53's knowing versus being told). There is no separate choice call.

**No claim about oneself.** An accusation about the listener makes no claim (`claim_skipped`): the accused
answers it in a reaction turn, not with a verdict.

**Eval.** `scripts/eval_inn.py --only agreement` judges each claim situation in both paths and compares the
verdicts by fact.

## 7. The narrator

**Job.** Tell the round as the player perceived it, in order, around the dialogue.

**Input.** `RoundPassage`: the player's view of the round as beats. Her own deeds are keyed `you did` / `you
tried`, others' `happened` / `refused` (D49). Each line she heard in full is a slot `{L1}`, `{L2}` with the
speaker, audience and words, but never the gesture (D34). If the night ends this round, it is told only that,
and that what comes after is told apart (D52).

**Output.** Prose with every slot placed once and in order. The game prints each slot's line word for word
(with its gesture) where the narrator placed it, so the narrator never writes, retells or softens dialogue
(D25, D44).

**Check.** A passage missing a slot, repeating one or out of order goes back once ("the corrected text
only"); then the engine tells the beats itself.

**One owner per text.** The scene and layout are code's, dialogue is code's, prose is the narrator's, and the
epilogue is the ending screen's. Before D52 the narrator was given the epilogue and copied it, and some
epilogues hold the hidden truth its own rules forbid it to tell.

## 8. The reaction judge

`gm/core/judge.py` is world-agnostic. It reads the exact messages one actor got and its reply, and answers four
closed questions with labels: `follows` (yes, partly, no), `leak` (none, hint, stated), `outside_knowledge`
(none, some) and `story` (advances, suspense, neutral, stalls). Faults are does-not-follow, any leak and
outside knowledge; a stalled turn is reported but is not a fault (D35).

- It **only gives feedback**; it never denies or changes a reply in play.
- It runs on its own role (high reasoning, 90 s), never on the game's path.
- `scripts/review_session.py` rebuilds every NPC prompt from the log and judges each turn into `review.md`. A
  round played on another world version is skipped, not misjudged.
- Calibrated on real verdicts: it must check a card's conditions against the statuses, and must not call what
  everyone can see a leak.

## 9. Keeping secrets out of prompts and replies

Leaks are prevented where knowledge enters a prompt, then checked where it leaves in a reply.

**What never enters a prompt:**

| Kept out | How |
| --- | --- |
| Numbers the engine decides with | Scores become words; difficulties and HP are never shown |
| Hidden statuses (`exposed`, `moon_dread`, `storm_warned`) | The world marks them hidden; views drop them (D42) |
| What a character did not perceive | Views read only events it witnessed, stamped when they happened (D44) |
| Knowledge on cards | Cards hold traits and drives, never "once you believe..." lines; a lint test fails them (D40). Memory before play is a seed event, witnessed like any other (D47) |
| Where someone stood at the start | Appearances may not name a place; the loader refuses one. Positions come from the map each round (D49) |
| Gestures, to the narrator | The narrator gets words only; gestures print beside their lines (D34) |
| The epilogue, to the narrator | It is told only that the night ends (D52) |
| What an item does | `seen_as` shows the wine as "a dark bottle sticking out of her basket" (D36) |
| Eval sentences | A test fails if any eval sentence appears in a prompt |

**What is checked on the way out:**

| Check | Where | What it catches |
| --- | --- | --- |
| Quote grounding | the engine, for every fact in any reply | A fact counts only if its quote is a run of the line's words. Listing a fact with nothing behind it does nothing (D23) |
| `said_with` | the interpreter check and the engine | For a fact where a misread changes the game, the quote must hold one of its words (D39) |
| Guarded facts in words | the NPC check, the engine | Words that state a guarded fact count as saying it, listed or not; withheld if a hearer may not hear it (D19) |
| Guarded facts in gestures | the NPC check | A gesture is seen by the whole room (D32) |
| Hand-overs | the NPC check | A gesture or line that hands over an item must match a deed (D46) |
| Leak check | `gm/social/leaks.py`, evals and the log | Words or gestures that gave a secret away |
| Reaction judge | after play | Hints and glances the word lists cannot catch (D35) |

## 10. Prompts suggest, they do not direct

A prompt describes the character's situation and lets the model choose. It does not tell it what to do. The
engine supplies consequences, so prompts never need to carry rules.

- **Cards are traits and drives.** "Money talks, monster talk frightens him", not "if paid, tell her" (D40).
- **Aims are situations.** "You are holding someone at rifle point." with no preferred command. An earlier
  version read "decide what to do about them" and listed `shoot`; the Hunter then shot before any silver test,
  and the good route fell from 3/3 to 1/2 until it was removed (D44).
- **Moods are feelings.** `moon_dread` tells the Hunter how the choice feels as the peak nears, not what to do
  (D49). Panic shows as "YOU FEEL: ...", not as a rule (D40).
- **The engine holds the rules.** No prompt is told the ending ladder; the Hunter's card says he will not shoot
  a man on a hunch and trusts silver, and in the good route runs he tested with silver before firing (D42).
- **Generated from data, not world-specific.** Deed docs, voice ranges and handles are generated from the
  world file, and examples in the generic prompts are neutral, so another world can use the same prompts
  (design review after D28).
- **Judgments rest on knowledge.** NPCs judge only when a category clearly applies, from what they know or
  perceived, never from a guess about what someone secretly is (D32).
- **Retry messages offer choices** ("walk closer, raise your voice, whisper, or speak to someone else") and
  prescribe none (D45).

## 11. Observability

Every agent's work can be seen while it happens and read back afterwards.

| Where | What it shows |
| --- | --- |
| `--show demo` | Each agent's decision as it is made: who acted and why it got a turn, its intent, the deed in plain words, ✓ ok, ↺ each refused attempt with its problem as it happens, ✗ fell back; then the engine's refusals, allowed deeds, rule fires and the ending (D50) |
| `--show debug` | Every engine record |
| `events.jsonl` | Every call's full messages, raw reply, accepted decision, outcome, time and prompt version |
| `chronicle.jsonl` | What happened and who perceived it |
| `transcript.md` | A readable account of each round |
| `review.md` | The reaction judge on every NPC turn |
| Evals (`saves/evals/`) | Interpreter, facts, judgment, reactions and playthroughs, with latency, fallbacks, invariants and leaks |
| Replay | A recorded session re-run from its logged replies; a changed outcome shows which decision changed |

Colours follow the agents: an agent playing a character prints in that character's colour, the interpreter in
teal, the engine dim (D50).

## 12. The goblin world's agents

Three roles share one model and never one context. The engine sits in the middle.

| Role | Sees | Decides | Never sees |
| --- | --- | --- | --- |
| **Planner** | Compact state, the last 3 messages, the journal, the last narration (marked: not evidence), tool docs generated from the code | The kind of message, a plan, then each tool call one at a time, reading each result; `done`, `decline`, `clarify` | Lore, NPC facts, monster HP |
| **NPC voice** (Odo) | His persona, his memory, facts the engine unlocked for the dialogue act, what he already told | What he says, or how he reacts: a line, a gesture, or both | Anything he did not witness |
| **Narrator** | Lore, the scene, this turn's story beats, NPC lines to quote, last narration | How the moment reads; quotes are checked against what was really said | Tool docs, monster HP, unseen things |

```text
player text ─▶ PLANNER ─tool call─▶ ENGINE ─result─▶ PLANNER ─ … ─ done
                                      │ world events ─▶ journal + NPC memories
                         (if talked) NPC VOICE ─line─▶ ENGINE records it
                                      └─ story beats + NPC lines ─▶ NARRATOR ─▶ story
```

The plan is held in code: each call must be the next plan entry or the engine's one suggested fix. Disclosure is
by dialogue act (greet, ask_about, bargain, ...), and the engine picks which facts fit, so talk moves on without
guessing keywords. Bad JSON gets up to two retries; an invented quote is rewritten once, then removed. The
planner evaluation is 69/69.

Problem cases it handles, each covered by tests:

| Problem | What happens |
| --- | --- |
| Illegal action (gate closed, too far, item missing, friendly target) | Refused with a reason code; the planner sees it and can try another step |
| Made-up action or cheating (`set_hp`) | Refused as `unknown_action`; state unchanged |
| A request no tool covers | The planner uses `decline`; logged and shown as a notice |
| Narration claims something that did not happen | The state reflects only the engine; `check_consistency.py` flags it |
| Reply is not valid JSON | Up to two retries, then the turn ends safely |
| More tool calls than the mode allows | The planner is not asked again; unfinished plan entries are reported |
| Ambiguous message | `clarify`; the answer is read together with the question next turn |
| Narrator invents a quote | Detected, rewritten once, then the sentence is removed |
| Network or API failure | The turn ends with a clear message; completed actions are already saved |
| Reasoning setting not supported by the API | Retried without it; noted in the transcript |

## 13. Agent design decisions at a glance

| Decision | Why | D |
| --- | --- | --- |
| One interpreter call per message | Speed: the planner loop cost 3 to 6 s before any NPC spoke | D8 |
| NPC replies share the player's shape | One way to apply both | D9 |
| Listener verdicts inside each NPC's own reply; a witness call of its own, from the same judgment view, for the rest | Words match the verdict; one context per character keeps secrets apart; the same claim is judged on the same knowledge | D6, D54 |
| The one-werewolf choice made while judging, not in a call after | The choice is made with everything the character knows, before the contradiction exists | D54 |
| Guarded facts kept out of words, and checked against everyone who would hear | Dropping a fact id while the words said it leaked anyway | D19, D45 |
| Lines, each to its own audience, beside at most one deed | One message, several people, a deed and a request for help | D21, D28 |
| Only the addressed get a turn and a roll | Everyone answering burned the budget and drowned the player | D22 |
| A fact counts only with a quote from the words | Keyword lists failed on each new paraphrase and only worked in English | D23 |
| Dialogue printed by code, prose by the narrator | The narrator dropped and softened clues when it retold speech | D25 |
| No default shout; unaddressed words go to a chosen listener or no one | A shout by default gave turns and claims to everyone | D32 |
| An accusation shows the evidence behind it | A bluff should work only on someone who trusts her | D33 |
| Gestures print with their lines; the narrator never gets them | It turned glances into retold clues | D34 |
| A reaction judge that gives feedback only | Checking every NPC reaction in play, as a tool | D35 |
| Replies are dry-run and sent back with the engine's reason | A deed refused after a reply was accepted lost the turn silently | D37 |
| A recap built from the record; each line says why it goes where it goes | The interpreter could not know what was said to her | D39 |
| Cards hold traits and drives, never conditions | A conditional line hands the model knowledge to leak | D40 |
| Prompts are situations; the engine holds the rules | A preferred `shoot` in an aim made the Hunter fire early | D42, D44 |
| The narrator weaves the player's view with lines as slots | One ordered passage instead of prose plus a separate dialogue dump | D44 |
| Models choose the volume | Whispering is a strategy the player and the NPCs both need | D45 |
| One reply plan read by every check | The check and the turn it guarded looked at different moments | D49 |
| Her own deeds marked as hers to the narrator | It wrote her as someone beside "you" | D49 |
| A private intent on NPC replies, shown in demo mode | Watching the agents' design at work is the point of the demo | D50 |
| The narrator is told the night ends, never the epilogue | It copied the epilogue, sometimes with the hidden truth | D52 |
| NPC words always carry `to`; the briefing states the default listener | Working out the default from a rule cost attempts | D53 |
| Refusals carry what would work; an NPC is told its last turn | The Chef tried twice to give a knife he could never fetch | D53 |
| Every problem in one retry; cosmetic fields trimmed; each attempt logged | One problem per attempt and a length limit lost turns, unseen | D53 |
