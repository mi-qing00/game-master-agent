# Blood Moon Inn: an evaluation from the player's chair and of the agent design

> **Historical record:** the player-view evaluation of 2026-12-16 that led to the redesign (D43). Kept as written. The current documents are in
> [docs/README.md](../README.md), and every decision since is in [decisions.md](../decisions.md).

2026-12-16, world v3 with the ending ladder (commit 5e46302), model `glm-5.3-flash`.

## How this was evaluated

- **One live game played as a player would** (`saves/evalplay`, 9 rounds). Each message was written after
  reading the previous reply. Nothing was scripted, and the messages did not follow the designed route.
- **Nine eval playthroughs read as transcripts** (`saves/evals/inn_*_20261216_2044`): three good, three
  careless and three chaos routes. Each was rebuilt from `events.jsonl` into what the player sees.
- **Measurements over all ten sessions** (50 rounds, 251 model calls): calls, retries, fallbacks, tokens,
  latency, how many people speak per round and how long they talk.

The scores the eval suite reports for this build are `interpreter 80/80, judgment 26/26, good 3/3`. The live
game ended in The Wasted Bullet. The rest of this report explains the gap between those two results.

## The live game, in short

The hunter answered well. A look at the woodcutter's arm turned up the clues: no limp, and his left arm
kept under the cloak. Buying supper got the innkeeper's whispered secret. She suggested the silver test, and
the hunter agreed. She got a fork from the chef and pressed it to the woodcutter's hand. Then the game came
apart:

1. **The flinch never reached the screen.** The engine ran the silver test, and everyone in the room came
   to believe he flinched. No notice told the player, and the narration said only that every eye was "fixed
   on the woodcutter's hand". She had to ask "Did he flinch?" the next round.
2. **The rope could no longer be had.** Supper had spent her purse, and the only rope comes with a paid
   room. Nothing said so.
3. **A rope that doesn't exist was handed to her.** Asked for rope, the innkeeper described "a good coil
   behind the counter", and the narrator had him slide it across. No rope changed hands. The log shows the
   innkeeper's deed was refused ("not holding the rope") and his retry put the same rope into words.
4. **Her attempt to tie him vanished.** "I grab the rope off the counter and tie the woodcutter's hands" was
   read as only a walk to the counter. No refusal was shown, and the round was spent.
5. **The hunter fired "at the bound woodcutter"**, misled by the same invented rope. The woodcutter
   dodged. Wasted Bullet, round 9.

None of the five is a model being dumb in isolation. Each is a gap in the system, and the evals miss
all five because the scripted good route rents the room first and never asks for the rope.

## Is it immersive?

**What works**
- **Voices are distinct and stay in character.** The woodcutter stammers and plays the victim. The
  innkeeper counts coppers. The chef calls everyone "dearie" and feeds the cold. The hunter is terse and
  practical. Across 44 woodcutter lines he never slips out of the frozen-traveller act.
- **People react to the person they are talking to.** The hunter accepts the girl's silver plan, and the
  innkeeper pockets the room money and lowers his voice. The intro, the room description and the
  left/right layout put the player in the room at once.
- **The engine's clues land as fiction.** "He walks to the fire without a limp; he keeps his left arm tucked
  under the cloak; his hand axe is spotless" reads as an observation, not a game message.
- **There is real emergent play.** In one chaos run the hunter tested the chef with silver on his own,
  cleared him ("the chef handles the silver without flinching"), and turned the rifle to the woodcutter.
  Nobody scripted that.
- **Clarifying questions feel like a game master.** For example: "You don't hold the rope yet — the
  innkeeper said he'd fetch it. Should I ask the innkeeper to hand you the rope first?"
- The endings are short and well written, and the careless route's two-round frenzy is a fair, sharp trap
  for a player who was told the wine heals.

**What breaks it, worst first**
1. **The world on screen and the world in the engine disagree.** The narrator describes refused actions as
   done. In a chaos run the rifle "skitters across the floorboards" and the keys are "ripped from his belt",
   yet next round the hunter still holds the rifle. NPCs invent objects (the rope behind the counter). The
   player cannot tell which text is true, and that undermines everything else.
2. **Key moments happen off screen.** The flinch is the climax of the mystery and is shown to no one. Lines
   that happen before a shot are printed after the narration of the death, so the dead woodcutter pleads
   after he has fallen.
3. **Everyone talks, every round, at length.** NPC lines per round: 3 or 4 speakers in 32 of 50 rounds. The
   average line is 39 words. Each speaker has one talking point and repeats it: 27 of 44 woodcutter lines
   point at the chef, and 30 of 37 innkeeper lines are about money or damages.
4. **About 20 seconds per message** (p50 20.5 s, p95 30.4 s). That is a long wait for a conversation.
5. **The machinery shows.**
   - "Persuasion on the hunter: d20 6 + 1 vs a trustful listener: it does not land", printed when the hunter
     then agreed.
   - "There is no deed for waiting; choose a move, words, or a deed from the menu."
   - The narration slips into "Red Riding Hood" in the third person, as do notices ("The coin purse passes
     from Red Riding Hood to the innkeeper").
6. **"I wait" is refused**, four times in a row in a chaos run. A player who wants to watch what happens
   next cannot let time pass.
7. **The mystery opens too early.** In every good run and in the live game, the innkeeper tells the
   bleeding hand and confesses the bribe the moment he is paid. The mystery is solved by round 1 to 3, and
   the night is then about logistics (rope, silver, timing) rather than deduction.

## Do the interactions make sense?

Mostly, at the level of a single exchange: who answers whom, what they know, what they would hide. The
reaction judge agreed in 11 of 12 eval moments. The interactions that do not make sense have causes in the
system, not in one bad reply:

| Seen | Why it happens |
| --- | --- |
| The innkeeper says "between you and me, girl", and the hunter acts on it at once | Everyone in a conversation hears every line; there is no quiet speech, so "whisper" is only words |
| She walks up to the woodcutter and presses silver to his hand, yet doesn't hear his plea | Hearing follows conversation membership, not distance; she was still "in conversation" with the chef |
| A line to the innkeeper about the woodcutter goes to the woodcutter | The interpreter defaults to whoever spoke to her last (D39), even when the words are about that person |
| Persuasion "does not land" and the NPC complies anyway | The roll only gates guarded facts; it is shown as if it gated cooperation |
| The innkeeper produces a rope, the narrator hands it over, nothing changes hands | Deeds are checked against the world; words and narration are not |
| The chef addresses the woodcutter while his "to" says the innkeeper | "to" and the words are two fields with nothing tying them |

## The agent design

Five model roles: the **interpreter** (the player's message to a structured reading), one **NPC** call per
character who acts, a **witness** pass for judgments (it made no calls in these 50 rounds), the **narrator**,
and the offline **reaction judge**. In play that is about 5 calls a round: 1 interpreter, 3 NPCs, 1 narrator.
Around them sits a deterministic engine that owns all state: commands with requirements and effects, world
rules, perception, beliefs, scores and endings, all declared as data. Model proposes, engine decides.

**What earns its keep**
- **One call per NPC with its own view.** Each NPC sees only what it witnessed and holds. This is why
  secrets hold: the woodcutter never states the werewolf fact. It is the most valuable choice in the design,
  and it is cheap enough (prompts average 2.6k tokens).
- **The engine as the single source of truth for deeds.** Of 151 NPC calls, 25 were retried. Most were the
  dry run catching an impossible plan: handing over a rope he doesn't hold, walking into a room he isn't in.
  Only 4 fell to a default (2 timeouts, 2 defaults). Without the dry run those 25 would have been silent
  failures or corrupted state.
- **Data-driven worlds.** Two stories run on one engine, and the story rewrite (D40) and the ending ladder
  (D42) were mostly data changes. The goblin world still plays on the same command system.
- **Deterministic helpers instead of extra models.** The recap, the layout paragraph and the clue notices
  cost no call, cannot leak and are always true. Where a model was replaced by code, quality went up.

**Where it fails, and the common root**

The same pattern runs under most of the failures above: **the engine checks what characters do, but not
what anyone says.**
- The interpreter's reading is checked: deeds, facts, audience basis, reach.
- An NPC's deed is checked by the dry run.
- An NPC's words, the narrator's prose and the display order are not checked against state at all.

So when a deed is refused, the model routes the same intent into the one channel nobody checks: the
innkeeper's rope becomes words, and a refused kick becomes narration. The narrator's prompt already asks
for actions and mood only. The model follows it most of the time, but a prompt is a suggestion and the
engine is not enforcing it here.

The second root is the **hearing model**: lines go to conversation members, regardless of space and with no
way to speak quietly. That one rule is behind both the overheard whisper and the plea she didn't hear.

The third is **evaluation coverage**. The suite measures the designed path: scripted messages that rent the
room, then tell the hunter, then climb the stairs. It cannot find dead ends (the purse spent on supper),
invisible beats (the flinch) or refusals that leave nothing behind, because a scripted route never does
those things. A model-driven player, or a checklist run over a free-play log, would have found all three.

**On simplicity**

The project brief warns that more agents are not better. The evidence here points to removing model
responsibility, not adding it:
- **The narrator is the least grounded part, and the easiest to shrink.** Its job is to describe deeds and
  set the mood. Deeds already have engine text: each command has a `describe` field, and notices carry
  every transfer and refusal. The narrator's unique contribution is atmosphere. Every narrator failure seen
  here came from describing outcomes: refused acts told as done, the invented rope, the death told before
  the dialogue. A narrator limited to one or two sentences of mood, with deeds told by the engine in order,
  would remove those failures and about 3 s per round. This is a hypothesis to test, not a result.
- **Not every NPC needs to speak every round.** Three or four 40-word lines a round is a chorus, not a
  conversation. The queue already ranks addressed > reaction > aim. Letting an aim-only NPC act without a
  line, or capping lines to the people addressed plus one, would cut reading time and latency together.
- **No new agent is needed for any finding in this report.** The judicator idea (D35) is useful offline,
  but each failure above has a deterministic fix at the boundary where it happens.

## What I would do next, in order

1. **Make the flinch, and every revealed fact, visible.** A world rule that reveals a fact to the room
   should produce a notice for the player when she is in the room. Small, and it fixes the climax.
2. **Check words against the world.** Send back an NPC line or narration that names an item where it isn't
   ("the rope behind the counter") or describes a refused deed as done. The engine knows where every item
   is and which deeds were refused, so this is a check, not a model.
3. **Let hearing follow space.** Anyone in the room hears normal speech, and a line can be spoken quietly to
   people next to the speaker (the eight tiles around, D41). Conversation then becomes who is engaged, not
   who hears.
4. **Let time pass.** "I wait" or "I watch" should be a valid reading: a round where she only observes.
5. **Never drop a deed silently.** If the interpreter can't map the deed ("take the rope from the counter"
   with no rope there), it should clarify or decline with a reason, not walk.
6. **Don't let supper close the only path to the rope.** Either the purse buys both, the rope has a second
   source, or the innkeeper offers the room.
7. **Show mechanics only where they explain an outcome.** Drop the persuasion roll line, or show it only
   when it gated something the player can see.
8. **Add a free-play eval.** A model plays as a curious player with no script, and the run is checked for
   dead ends, invisible reveals and silent refusals.

Items 1, 4 and 5 are small. Items 2 and 3 are the structural ones, and the most valuable.
