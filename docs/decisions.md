# Decision log

The history of every design decision, in the order made: the question, the player scenarios weighed, the
choice and why. **Append-only**: an entry is never rewritten; when a later decision changes it, its **Status**
line says so (Accepted, Partly replaced by Dxx, Replaced by Dxx, Proposed).

**For what holds today, read [architecture-decisions.md](architecture-decisions.md)**, the current picture
organized by part of the system, with the foundations F1 to F12. Entries marked **Ask Qing** changed what the
player experiences and needed her yes. IDs never change: code cites them. File paths inside old entries may predate the 2026-12-19 docs move
(`docs/sample_run_inn` is now `docs/samples/inn`; `docs/history/` was archived outside the public repo).

The 2026-12-19 audit (rulings C1 to C10) set the Status lines below and added D55 to D62. Eval numbers quoted
in entries before D60 came from lenient scorers and are rough reference only.

---

## D1. How deep is the goblin world's re-expression as commands? (C1)

**Status:** Replaced by D55 (the goblin world is archived, not ported).

Scenarios
- A. Deep port: goblin move/attack/use_item/interact become requirement and effect primitives
  (`attack_roll`, `trade`, `equip`, `open_gate`). The player types "attack the goblin"; the new
  runner rolls; the message text and result data must match v5 byte for byte or 60 v5 tests and
  replays break. Two days of risk for no visible change.
- B. Data-declared commands that wrap v5 tools: `data/world.json` gains a `commands` list
  (`name`, `description`, typed `params`, `effects: [{"op": "v5_tool", "tool": "attack"}]`). The
  engine resolves an action name through that list and the generic runner, which hands the
  validated call to the v5 tool. The player sees exactly v5.
- C. Leave the goblin world alone; the runner exists only for the inn.

Choice: **B**. The command list comes from data in both worlds (no `if world_id`), the goblin world
plays exactly as before, and `v5_tool` is honestly labelled a compatibility primitive. Porting the
goblin rules into finer primitives is possible later without touching the player experience.

## D2. One world schema or two? (C1, Part 2)

**Status:** Partly replaced by D55: the inn's own schema stays; the goblin schema retires with the goblin world.

Scenarios
- A. Extend v5's `World` with characters, facts, rules: the goblin models (MonsterDef, GateDef, the
  merchant's `sells`) and the inn's handles collide in one union; every v5 validator grows branches.
- B. A second schema, `SocialWorld` (`format: "social"`), with its own state, loaded by format.
  `load_any_world` picks the model from the file. v5 files and saves are untouched.

Choice: **B**. Clean boundary; the v5 schema tests stay as they are, and `schemas/` gains
`social_world.schema.json` and `social_state.schema.json`.

## D3. How does the player run the silver test? (Rules: silver_test)

**Status:** Partly replaced by D47: `use` stays on every menu; silver proof is now a cut from a silver blade.

The brief's rule is `use(silver_cutlery, woodcutter)`, but the player's menu has no `use`.

Scenarios
- A. Player: "press a silver fork into the woodcutter's hand". With `use(item, target)` on everyone's
  menu the interpreter picks `use`; the rule reveals `f_flinches_from_silver` to the area.
- B. Player: "give the woodcutter a silver fork". Without a rule on `give`, the wolf just holds the
  silver and nothing happens: the player feels cheated, the world feels dumb.
- C. Player: "show the chef's silver to everyone and ask the hunter to hold it". `use(silver_cutlery,
  hunter)` fires `silver_proof`: "the hunter handles silver without flinching".

Choice: add a generic **`use(item, target)`** to every character's menu (menus still do not
overlap: `give` hands over, `use` applies without handing over). The silver rules match `use`
**and** `give` of an item tagged `silver`; when the werewolf is given silver he recoils and the item
stays with the giver (`transfer_item` back). Both phrasings play.

## D4. `exposed_by` with several facts: any one, or all? (C2 contradiction)

**Status:** Accepted.

Scenarios
- A. Any: the hunter knows `f_shot_left_arm` first-hand; the woodcutter says "I cut my hand on my axe"
  (`l_axe_cut`). With "any", the hunter instantly calls it a lie with no evidence that the
  woodcutter's hand is even hurt. Feels like the engine cheating.
- B. All: the lie is exposed only once the hunter also believes `f_left_hand_bleeds` (the
  innkeeper's secret, which the player must earn). The player connects the two and the trap snaps.

Choice: **all** (a conjunction). Single-fact lists behave the same either way.

## D5. Does an accusation's own speaker count as hearsay support? (C2 evidence strength)

**Status:** Accepted.

Scenarios
- A. Player to the hunter: "I think the woodcutter is the wolf." No supporting fact shared. If the
  hunter believes it and it counts as one hearsay support: +30. He gets colder toward the
  woodcutter but does not raise the rifle.
- B. The same words from the player and later from the chef: two speakers, hostile, standoff. The
  player has rallied the inn; the hunter acts.
- C. If the speaker did not count, accusations without a shared fact would do nothing at all, and
  the woodcutter's framing of the chef could never work.

Choice: **the speaker counts** as one hearsay support. The hunter's `wild_accusation` judgment
(+15 toward the accuser) is the counterweight for baseless shouting.

## D6. Listener judgments: separate batched call or inside each listener's turn? (C3, C4, C5)

**Status:** Partly replaced by D54: verdicts inside the NPC's own turn stay; the batched witness call is gone.

Scenarios
- A. Brief literally: player talks to the hunter and the woodcutter. One batched believe/doubt call,
  then a reply call each: 3 calls, ~3 sequential seconds more, and the reply can contradict the
  verdict it did not see.
- B. Each addressed listener's reply call also returns its believe/doubt and judgment categories:
  2 calls (in parallel), and the hunter's words match his verdict.
- C. Witnesses who will not take a turn this round (deferred by the budget, or watchful bystanders
  who saw a threat) still need judgments: those go in one batched call.

Choice: **B plus C**. Fewer calls, coherent replies, and the batched call stays for everyone who
does not get a turn.

## D7. Do schedules still run when the NPC was addressed that round? (C4)

**Status:** Accepted.

Scenarios
- A. Turn 7, the player talks to the hunter. If being addressed cancels his schedule, he never limps
  to the kitchen and the woodcutter's best window never opens whenever the player chats with him.
- B. He answers her and limps off in the same round ("Later, girl. This leg won't wait.") — the
  same move-plus-one-command shape the player has.
- C. She gives him the wine on turn 7: `unless received(blackberry_wine)` stops the schedule.

Choice: a scheduled **move** runs as the NPC's movement even when it also answers; a scheduled
non-move command takes its one action and is skipped if it already acted.

## D8. Interpreter: one call per message, or v5's multi-call planner loop? (C1, C5)

**Status:** Partly replaced by D61: one interpreter call stays; the 8 s target is replaced by the latency budget.

Scenarios
- A. v5 loop: up to 3 calls (plan, call, done) per message: 3 to 6 s before any NPC speaks.
- B. One call returns `{move, command, facts, persuade, manner}`; "walk to the hunter and tell
  him..." is move + talk in one reply. The engine checks both.

Choice: **B**, one interpreter call. It matches "one move plus one command" and the 8 s target.

## D9. What does an NPC reply look like? (C4, C7)

**Status:** Partly replaced by D53: no `talk` command for NPCs; every reply carries words, `to` and `volume`.

Choice (no player-visible alternative worth simulating): the same shape as the player's reading,
`{move?, command?, words?, facts[], persuade, manner, beliefs{claim: believe|doubt}, judgments[]}`,
every name from closed lists in its briefing. A `talk` without words is refused; words without a
command become `talk` to whoever addressed it.

## D10. Who gets a reaction turn when the woodcutter climbs? (C3, rules)

**Status:** Replaced by D40: no stairs to climb since story v3.

Scenarios
- A. The woodcutter starts climbing on turn 8 while the player and the hunter stand in the hall.
  The hunter gets a reaction turn (watchful, `go_upstairs` is alarming on his card) and decides:
  detain at gunpoint, question, or shoot if a standoff is up. The player has her next message.
- B. The hunter is in the kitchen (turn 7 schedule): nobody watchful sees it except the player; she
  has one message to shout or act.

Choice: as the brief, with `climbing` lasting until the end of the next round, so the player always
gets exactly one message to respond.

## D11. Persuasion roll display

**Status:** Accepted (2026-12-19, ruling C10): the player sees the label word, never the number.

Choice: a notice `Persuasion: d20 14 + 1 vs 15 (suspicious) — fails`. The player sees the label and
difficulty because it is her own roll (the brief's "show the roll"); NPC scores never appear.
**Ask Qing**: the difficulty number shows the listener's attitude band. Principle 2 is about models
seeing numbers, not the player, but it does reveal "suspicious" to the player. Alternative: show
only the roll and the word ("hard"). Current build shows the label word only, no number.

## D12. Does a fully refused message use up a round?

**Status:** Accepted, extended by D64: a message with *any* refused part changes nothing and passes no time, and a
violent attempt no rule allows no longer passes a round either.

Scenarios
- A. Player: "give the woodcutter the silver" while she does not hold it. Refused. If the round passes,
  the NPCs act, the moon climbs, and a typo costs her a tenth of the night.
- B. The refusal is shown ("Not done: Red Riding Hood is not holding the silver cutlery."), nothing
  else happens, and she types again. Same as v5.

Choice: **B**. A message whose every command was refused passes no time (state unchanged, notices kept).
A declined *violent* attempt does pass time: something happened in the room and witnesses react (C2).

## D13. Who gets a reply turn when someone speaks in a group conversation? (C3, C4)

**Status:** Replaced by D22 (the player's words) and D45 (no stored conversations).

Scenarios (smoke run, round 1)
- A. Brief literally: every participant is queued. The woodcutter murmurs in a four-person conversation;
  the hunter, innkeeper and player are all "addressed"; the hunter answers, which addresses the
  woodcutter and innkeeper again, both already acted, both carried to round 2. Every round starts with
  three carried replies to small talk, and the chef's and innkeeper's routines never get a call.
- B. The player's words call on every participant (she drives the game, and everyone in the circle may
  want to react). An NPC's words call on the people it **named** in `to`; other participants still hear
  them (claims, detectors, persuasion all apply) and react on their next turn.

Choice: **B**. Information still flows to everyone in the conversation; only reply turns are limited.
*Superseded for the player's words by D22 (2026-12-16).*

## D14. Does the hunter draw a conclusion from the silver test himself?

**Status:** Replaced by D47: certainty comes from fur under a silver cut, not a flinch.

Scenarios
- A. Rules as written: the player presses silver into the woodcutter's hand in the hall. Everyone sees
  `f_flinches_from_silver`. The hunter holds a strong supporting fact but no accusation, so nothing
  changes until someone says "he's the wolf". The player's best move lands flat.
- B. A data rule `silver_conclusion` (believes f_flinches_from_silver and f_silver_weakness -> believes
  a_woodcutter_is_werewolf), shaped like `clue_chain`. The hunter, who knows silver burns werewolves,
  raises the rifle at once (strong support: hostile, standoff). The chef and innkeeper saw the same
  flinch but do not know the silver lore, so the player still has to explain it to them.

Choice: **B**, a world-file rule only, no code.

## D15. What happens to an accusation when its only speaker is exposed as a liar?

**Status:** Accepted.

Scenarios
- A. The woodcutter tells the hunter "the chef stares up the stairs with bloody hands" and "the chef is
  the wolf"; the player brings the chef, who explains the beet juice (`f_chef_cooking_blood`). The lie
  is exposed and its +30 undone, but if the accusation stood on the woodcutter's word alone it would
  re-apply +30 at once: the hunter still eyes the chef after the frame-up collapsed.
- B. Accusations that rest only on the exposed liar's word (no other speaker, nothing first-hand) are
  doubted with the lie.

Choice: **B**. Exposing a liar pays off fully, which is the moment the player works for.

## D16. Does turning to someone new keep you in your old conversation?

**Status:** Replaced by D45: talking with someone is read from the chronicle, not stored.

Scenarios (found by the scripted climbing run)
- A. Round 1 the player pays the innkeeper and they talk. Round 2 she walks across the hall to whisper
  to the hunter about the bleeding hand. If her old conversation absorbs the new one, the innkeeper
  "hears" every word and is queued to reply to a conversation he is not in.
- B. Speaking only to people outside your current conversation walks you out of it first (the brief's
  "an NPC may walk away"); the old group carries on without you.

Choice: **B**. Addressing someone already in your conversation, or a shout, keeps everyone together.

## D17. May the hunter tell anyone what he knows? (found in the first real-model run)

**Status:** Partly replaced by D19, D36 and D45.

Scenarios (real model, round 1 and 2)
- A. Unguarded: asked "did you see anything strange?", the hunter tells the whole hall he shot the beast in
  the left arm. The innkeeper, who saw the bleeding hand, completes `clue_chain` on his own and turns
  hostile to the woodcutter in round 2. The player did nothing to solve it; the night is decided by NPC
  chatter.
- B. Guarded like the innkeeper's secret: the hunter shares `f_shot_left_arm`, `f_wine_frenzy` and
  `f_beast_too_fast` only with listeners he is trustful or cooperative toward (or when persuaded). The
  player earns it (the wine gift, a silver test, a logical clue) and becomes the one who connects the
  innkeeper's secret to the hunter's wound.

Choice: **B**, a world-file change. Matches his card ("deeply suspicious, few words") and keeps the player
at the centre of the deduction. `f_silver_weakness` stays open: it is common lore in the intro.

## D18. "Hand the innkeeper my purse" when she is not next to him (found by the interpreter eval)

**Status:** Partly replaced by D49: the walk-up fix uses the refusal's reach, for people and fixtures.

Scenarios
- A. The interpreter returns give without a move; the engine refuses `target_not_adjacent`; the round does
  not pass (D12) and the player retypes "walk to him and give it". Feels like the game is being pedantic.
- B. v5 had a mechanical "fix" for exactly this refusal: walk up to the target. With one interpreter call,
  the engine applies it itself when the reading has no move: move to the target, then the command. Still
  one move plus one command, and the log shows the fix.

Choice: **B**, only for `target_not_adjacent` with a single target.

## D19. A guarded fact the NPC cannot say yet is kept out of its words, not only out of its facts list

**Status:** Partly replaced by D45: a guard checks everyone who would hear, not only the people named.

**Question.** The engine dropped a guarded fact from the facts list (hunter: wine frenzy, with the suspicious
innkeeper listening), but the NPC's words still said it, and the narrator passed it on. The leak check caught
it in a real playthrough. Also: the hunter shot a woodcutter who was only held at gunpoint ("detained"),
reading it as "held".

**Scenarios.**
1. The hunter, in a conversation with the player and the innkeeper he distrusts, wants to warn about wine.
   Before: words say it, facts dropped, the player learns it anyway. After: the briefing lists it under
   "keep to yourself for now"; a reply that uses it is sent back once to rewrite.
2. The same hunter alone with the player, or after the player's persuasion lands: nothing is kept; he warns.
3. The woodcutter is held at gunpoint. Before: status "detained" read as held. After: the people view says
   "detained (cannot move away, but still quick enough to dodge)" and "held still (tied down: cannot dodge)".

4. The woodcutter's persuasion lands on the hunter (he believes the sprained ankle). Before: any persuasion
   opened every guard, so the hunter then told the whole room about wine. After: persuasion opens a guard only
   toward the persuader, and only when the persuader named him (a shout that lands makes its claims sound
   believable, but opens no one's secrets).
5. The innkeeper, paid and cooperative toward the girl, answers her in the crowded hall. D17 required the
   right attitude toward every listener, so he could never tell her about the bleeding hand while the hunter
   sat in the conversation. The brief says "only when cooperative toward the asker, or persuaded".

**Decision.** The guard looks at whom the speaker names (everyone, on a shout or when it names nobody): it
opens if the speaker feels right toward each of them, or one of them persuaded it this round. Others in the
conversation overhear, as in life. The NPC briefing shows each guarded fact with the people here it would tell,
and the ones it can tell nobody as "keep to yourself"; check_npc sends back, once, a reply whose words would
tell anyone else. Status words in the people view say what the status means for dodging. This replaces the
"every listener" reading in D17.

## D20. The message's manner applies to the command, not to walking over to do it (found re-recording the sample run)

**Status:** Accepted.

**Question.** "I go to the woodcutter and tie him down" was read with manner threatening. The engine applied
that manner to the move as well, so the hunter, cooperative toward the girl, saw a provocation (+30) during
the walk, turned trustful, and no longer counted as a helper for the tie-down that followed.

**Scenarios.**
1. She walks to the woodcutter and ties him down, hunter cooperative. Before: refused, "nobody here is willing
   to help". After: the tie-down is checked first, then witnesses appraise its manner.
2. "I storm over to the hunter" with no command: the move is the whole act, so it keeps the manner.
3. An NPC walks over and speaks threateningly: the words carry the manner, the walk is calm.

**Decision.** When a message (or an NPC reply) has a command or words, its move runs with manner calm; the
manner goes with the command. A move on its own keeps the manner. The D18 auto-walk is always calm.

## Review fixes (2026-12-16, after the engineering review)

- **Clue credit (T1).** The logical-clue bonus is paid when the listener believes the fact, once per
  (listener, speaker, fact), and stored under the fact so doubting it undoes the bonus. Before, it was paid on
  hearing, so a doubted clue could be repeated to farm trust. Credit goes to whoever was believed first (in
  the re-recorded sample run, the innkeeper, whom the hunter overheard).
- **Listeners fixed per call (T3).** Whoever addressed an NPC is fixed when its call is built, and the same
  value is used to apply its reply, so the reply check and the engine agree on who hears it.
- **Guarded words withheld (T2).** Words that state a guarded fact count as saying it, listed or not. If the
  speaker may not tell those listeners, the line is not heard ("starts to say something, then thinks better
  of it"): no facts, no persuasion. The reply check sends such replies back once, and the leak check now flags
  guarded words that reached anyone.

## Scenario 1 from play (2026-12-16): D21 to D26

Qing played round 2 in a four-person conversation in the hall. She said "Sorry mister, its for my grandma" to
the woodcutter, then asked the innkeeper "may i go up there to look for her, she should recognize my voice".
What went wrong: both lines went to the innkeeper; everyone in the conversation was "addressed", everyone
rolled persuasion and everyone answered; the narrator retold the dialogue in its own words; the engine log
showed five "dropped: verdict on unknown claim" lines and a claim from the hunter for an accusation and the
silver lore he never said; the player was logged as "believing" the hunter's accusation; and the innkeeper
turned hostile toward the hunter over two gruff lines. The woodcutter lost his turn because his reply had an
extra key ("attitudes").

## D21. One message may say different things to different people

**Status:** Accepted.

**Scenarios.**
1. Scenario 1: an apology to the woodcutter, then a question to the innkeeper. Before: one talk with
   `to: [innkeeper]` and both sentences as its words. The woodcutter never hears his apology as his.
2. "Hunter, stay where you are. Chef, bring the silver." Two orders, two people, two persuasions.
3. "Everyone listen: the woodcutter is the wolf!" One line to everyone; no split needed.

**Decision.** The interpreter returns `lines: [{to, words, facts, persuade}]`, one per person or group
addressed. The engine says each line in her order, each with its own audience, claims and persuasion; it is
still one round. The check refuses any `to` that is not a character or "everyone". (Generalised by D28:
lines are how she speaks at all, with or without a deed.)

## D22. Only the people addressed get a turn and a persuasion roll (replaces D13 for the player)

**Status:** Accepted.

**Scenarios.**
1. Scenario 1 again: she asks the innkeeper to let her upstairs. Before: hunter, chef and woodcutter also
   rolled persuasion against her and all three answered, burning the call budget. After: one roll, the
   innkeeper's; one addressed turn, his.
2. She switches target every message (a common play pattern): each message calls on only whom it names, so
   the person she has just turned away from does not keep answering.
3. She accuses the woodcutter to the hunter while the woodcutter is in the circle. He is not addressed, but
   he still hears it, remembers it and gets the accused-me appraisal; his reaction comes through the
   reaction queue as before.
4. She names nobody ("Please, someone help me"): everyone in the conversation is addressed, as a shout is.

**Decision.** For the player too, `addressed` goes only to the listeners she named (all of them on a shout or
when she names nobody), and persuasion rolls only for them. Everyone in the conversation still hears the
line, remembers it, takes its claims and judges them on a later turn.

## D23. A fact counts only with a quote from the words (revised the same day)

**Status:** Partly replaced by D39: opt-in `said_with` lists; an interpreter quote that misses them goes back once. Every eval number in this entry predates D60 and is rough reference only.

**Scenarios.**
1. Scenario 1: the hunter said "And you, woodcutter... that cloak hides too much" and listed
   `a_woodcutter_is_werewolf` and `f_silver_weakness`. Everyone got claims, and the player's notes said the
   hunter accused the woodcutter, though nobody heard him say it.
2. Real-model check: the interpreter listed `f_grandmother_room` for "may i go up there to look for her";
   everyone in the circle got a claim about which room.
3. A paraphrase ("quiet as a Sunday all night, not a scratch"), a stammer ("his left hand... d-dripping"),
   a pointing accusation ("He's the wolf", the name said earlier in the line).

**First answer, replaced.** Keyword groups per fact (`said_with`), plus a pronoun list and "you" for
accusations. It worked on the cases it was tuned to, but every re-recording found a new paraphrase it
missed, each fix was another word list, it needs authoring for every world and works only in English.

**Decision.** Model proposes, engine checks. Every fact in a reply (interpreter lines and NPC replies) is
`{"id", "quote"}`, the quote being the exact words of that line that state it. Where model replies enter the
engine (`grounded` in social_engine), a fact is kept only if its quote is a run of the line's word tokens
(case, punctuation and quote marks ignored); otherwise it is dropped and logged, never retried (an early
version sent replies back, and one cost the hunter his whole turn). The engine core still sees plain fact
ids. No word lists, any world, any language.

What it does not do: a model can quote words that are there but do not state the fact ("look for her" for
the room). The quote rules out facts listed with nothing behind them and invented quotes; whether chosen
quotes really state the fact is measured by the eval harness (facts precision and recall), not guessed at
runtime. After the prompt rewrite: interpreter 60/60, facts P 1.00 R 1.00 (2 runs each).

## D24. Less noise, fewer false alarms

**Status:** Accepted.

**Scenarios.**
1. The hunter gave verdicts on five accusation ids that were not claims to him. Five "dropped" lines. Now: one
   quiet "ignored" record, nothing changes.
2. The hunter spoke gruffly two rounds running; the innkeeper's threatens-inn appraisal fired each time
   (45, 75, 105: hostile). Tone repeated is not new information. Now the same manner appraisal (witness,
   person, category) from talk counts again only after `rules.manner_repeat_rounds` (3). Deeds still stack:
   two punches are two punches.
3. The player is logged as "believe" an accusation she was only told. Now her side is a journal: "The hunter
   told you: ...", logged as `journal`, so the log does not suggest the engine decided she agrees.
4. The woodcutter's reply had an extra key and fell back to a default. Replies now ignore unknown keys (world
   files stay strict).

**Decision.** All four, as above.

## D25. The game prints the dialogue; the narrator does not retell it

**Status:** Partly replaced by D44: dialogue is printed word for word in the narrator's slots, not after the prose.

**Scenarios.**
1. Scenario 1: the narrator summarised what the four said. The player cannot tell what was actually said,
   and the narrator can drop or soften a clue.
2. A withheld line (D19/T2): printed as "The hunter starts to say something, then thinks better of it."

**Decision.** After the narration, code prints every line the player heard, word for word:
`The innkeeper (to you): "..."`. Her own lines are not echoed. The narrator writes one to three sentences of
actions, gestures and mood, and never quotes, repeats or summarises speech.

## D26. Opening scene and /state from data

**Status:** Accepted.

**Scenarios.**
1. A new player reads the intro and does not know who is in the room or where. Now a scene paragraph follows:
   the room, the people in sight with their appearance and where they are ("by the fireplace", "right beside
   you"), and who is through the doorway.
2. /state mid-game: she wants to know what she carries, what her charisma does and what to do next.

**Decision.** The scene is built by code from state and the world file (room `description`, fixture `name`,
character appearance), never by a model, so it cannot invent or reveal anything. `/look` shows it again.
`/state` shows her description, round and moon, charisma and what it adds to, carried items with
descriptions, the current objective, attitudes and her last five notes. The objective comes from a new
`objectives` list in the world file: the last entry whose facts she holds wins (`sure` entries need
first-hand knowledge or her own deduction); with none, the world goal.

## D27. An NPC may act and speak in one reply

**Status:** Accepted; a deed refused when it applies now takes its words with it (D65).

**Scenario.** Re-recording, round 4: she asked the hunter where he shot the beast. He detained the woodcutter
and answered her in the same reply; the engine ran the detain and dropped the words, so her question went
unanswered on screen.

**Decision.** Words with another command are said right after it, to the default audience. Only speech reads
facts and persuasion, so nothing counts twice. The guard check (`told_by_reply`) follows the same rule.

## D28. Her words are lines, beside any deed

**Status:** Partly replaced by D30: each line has its own manner.

**Scenarios.**
1. "I tie him down. 'Hunter, help me hold him!'" Before: one command only, so either the deed or the words
   was lost (a re-recording read it as talk; the tie-down never happened).
2. "I give the innkeeper my purse. 'For my room.'" The give and the words both happen.
3. Two people, two things said (D21).

**Decision.** The interpreter returns everything she says as `lines` (to, words, quoted facts, persuade),
and at most one deed as `command`. Lines are said first (a request for help comes before the act it asks
help with), then the deed. With a deed, the message's manner goes to the deed and her lines are calm (D20).
*(Partly superseded by D30: each line now has its own manner; "calm" is only the default for a line with
none beside a deed.)*
The older shape (command talk with params.words) still reads as one line. Which command is speech is world
data (`rules.speech_command`), so the engine names no verb; the same setting marks speech as tone of voice
for `manner_repeat_rounds` (D24).

## Design review after scenario 1 (2026-12-16)

Asked to check the fixes for scalability and flexibility, not just the situations found:
- Keyword fact matching was replaced by quotes (D23).
- The engine no longer names the talk verb (D28), and scene distances are world rules (`near_tiles`).
- World-specific examples added to the generic interpreter, NPC and narrator prompts were made neutral.
  The scorer and fact-sentence evals now score what the engine keeps after the quote check.
- Kept as they were: dialogue printed by code (D25), addressing only the named (D22), last-addressed as the
  default listener, data-driven objectives and scene (D26), ignored extra reply keys and null-as-empty.

## D29. Four packages: core, models, tool_engine, social (2026-12-16)

**Status:** Replaced by D63 (the package layout after the goblin engine was deleted; D55 retired `gm/tool_engine`).

`gm/` was 37 flat modules, with the goblin engine (v5) and the inn engine (v6) mixed together and shared
code (dice, grid, model client, file writing) next to engine code. Now:
- `gm/core/` holds what both engines use and imports neither. The model client (`core/llm.py`) no longer
  holds the v5 prompts; they moved to `tool_engine/prompts.py`. Session files and atomic writes stay in
  `core/storage.py`; loading a world or a save is each engine's own (`tool_engine/storage.py`, whose
  `open_session` replaces `SessionFiles.open`, and `social/storage.py`). v5 save migrations moved to
  `tool_engine/`, since only goblin saves have older versions.
- `gm/tool_engine/` is the goblin engine, kept whole so it can retire in one step (TODOS.md).
- `gm/social/` is the inn engine. Its 622-line prompts module became `social/prompts/`, one module per model
  role plus `views.py` for what each actor knows, and the player's screens (scene, /state) moved out to
  `social/screens.py`, since they are not prompts.
- Function-level imports that hid no cycle were moved to the top. Two real cycles stay as commented late
  imports: a belief fires world rules whose effects add beliefs (round <-> primitives), and the speak effect
  starts a conversation (primitives <-> conversations). So does the world-file check in `models/social.py`,
  which needs the primitives' argument specs.
- `tests/test_layers.py` fails if core imports an engine or one engine imports the other.
The engines' behaviour is unchanged: same tests, same goblin demo output, the inn sample still replays.

## D30. Review fixes: one roll per pair, a tone per line, one way to walk (2026-12-16)

**Status:** Accepted.

From the eng review of 48f0f1f (simulated before deciding; each was reproduced):
1. **One persuasion roll per speaker and listener per round.** D21 let one message carry several lines, and
   each line to the same person rolled again: four lines bought four tries (repro: 2, 3, 4 then 19 landed).
   Later lines to the same person reuse the first result and log "already rolled". NPCs too. A landed roll
   reused by a line that names the listener still opens guarded facts (D19).
2. **Each spoken line has its own manner** (replaces D28's "calm beside a deed"). Scenarios: threatening the
   innkeeper while inspecting the fireplace changed nothing for him while the hunter grew angry at a
   "threatening" look at a fireplace; "thank you" to one person and a threat to another in one message. The
   message's manner is now the deed's (or the move's, or a declined attempt's). A line with no manner takes
   the message's manner only when there is no deed. Several threats in one message still count once per
   witness (`manner_repeat_rounds`).
3. **Walking with command "move" is the same as the move field**, for the player and NPCs, and happens before
   anything is said. Before, "walk to the chef and ask for bread" spoke from across the room and NPCs that
   said "I'll fetch it" with command move stayed put, unlogged. A second destination is dropped and logged.
4. **Addressing.** An empty `to` is her (or the NPC's) current conversation, else everyone. Naming only
   oneself addresses nobody: the room hears it, no one is persuaded or asked to answer (before, it fell back
   to the whole conversation). Both reply checks reject the speaker's own id. Naming someone in another room
   was already refused by the engine.
5. **Her own lines are shown back** in the dialogue, quoted like everyone's: `You (to the hunter): "..."`
   (design review 7B). Paraphrase stays allowed (5B), so the quote may not be her exact typing; seeing it lets
   her correct the game next round.
Also: one `people_in` helper replaces five copies of "living people in this room"; the remaining literal
"talk" and "everyone" in engine code read `rules.speech_command` and `EVERYONE`.

## D31. Player-facing text (design review, 2026-12-16)

**Status:** Partly replaced by D44: the default display is demo.

Simulated: a first-time player typing "/stat" (it went to the interpreter and could spend a round), the
interpreter failing ("Sorry, I didn't catch that" blamed her), and a player coming back to a save (only
"(resumed at round 4)"). Decisions:
- The live log stays on by default (useful for demos and grading); the round's story prints after it under
  a header `── Round 4 of 10 · <moon line> ──`, then dialogue with names in bold, then » notices.
- Any line starting with "/" is a command and never a round; `/help` exists; unknown commands list the
  four. Both games.
- Clarifying questions, declines and model failures are the game master, in yellow "(Game master)", and pass
  no time. The failure text says nothing happened and to try again.
- Resuming shows the moon, the last round's story and dialogue, and the current objective.
- One style per role for both games in `gm/core/terminal.py` (table in README): text wraps at word
  boundaries to the terminal (at most 88 columns) and NO_COLOR turns color off. Every role also has a text
  marker, so nothing depends on color.

## D32. Words go to someone; a shout is never a default; gestures keep secrets (2026-12-16)

**Status:** Partly replaced by D53: no `talk` command; the default listener is stated in the briefing.

Seen in play (scenario 2, round 1): the woodcutter walked up to the girl and begged for her wine without
naming anyone. Nobody had addressed him and he was in no conversation, so the engine's fallback made it a
shout. Everyone heard it and was rolled for persuasion, the ankle lie became a claim for the hunter and the
innkeeper, and the hunter's "alarming" list (a shout) gave him a turn he should never have had.
- **Who hears unaddressed words:** whoever addressed the speaker (an answer), else the person its deed is
  aimed at ("It's done running." as the hunter fires), else the person it just walked up to, else its
  conversation. Otherwise no one. `engine.default_audience`, `reply_audience`.
- **No one is not "everyone".** The NPC reply check sends a reply with no audience back once, naming the
  people present. A second miss keeps the turn: the move and deed happen and only the words go unsaid
  (logged `no_audience`). Simulated with the recording: when the chef walked into the hall saying "dearies",
  refusing outright cost his whole turn. A shout happens only when the model writes "everyone".
- **The player** keeps the old fallback: a line of hers with no one to address goes to the room, since the
  interpreter chose to say it aloud.
- **Gestures obey guarded facts.** A gesture is seen by the whole room, so the reply check refuses one that
  carries a guarded fact's leak words unless everyone present may hear it, and the leak check reads gestures.
  Leak words only catch explicit tells ("dripping blood"); glances and hints are the reaction judge's job
  (D35), and the NPC prompt now says kept things stay hidden "in your words AND your gesture".
- **Judgments rest on knowledge.** NPC and witness prompts: judge only when a category clearly applies, from
  what the NPC knows or perceived, never from a guess about what someone secretly is. (Scenario 2: the hunter
  filed `obstructs_investigation` against the woodcutter on the strength of a shouted plea for wine.)

## D33. What backs an accusation (2026-12-16)

**Status:** Accepted.

The interpreter can list only facts she holds plus the five accusations (anyone may voice a guess, C3), and
the engine keeps a fact only when its quote is in her words. But a listener saw every accusation the same
way, bare or backed. Simulated:

| She says | Before | Now |
| --- | --- | --- |
| "The chef is the wolf!" (nothing behind it) | judged on tone and trust | "evidence given: none"; the prompt says such a claim deserves doubt unless the listener trusts her |
| "The innkeeper saw his hand bleeding. It's the woodcutter." (she holds the fact) | two separate claims | the accusation lists the bleeding hand as evidence given |
| "I saw him eat raw meat. It's the woodcutter." (made up) | the invented detail swayed the model through the words | no fact is listed, so "evidence given: none": a bluff that works only on someone who trusts her |
| Repeating the woodcutter's line about the chef | her claim | hers, with no evidence unless she states one |

- `views.claim_row`: an accusation shows `evidence given` (the other facts the same speaker told this listener
  this round) and `you already know` (its `supported_by` facts the listener believes). Scores are unchanged.
- A claim from someone the listener is cooperative toward carries "You trust the one who said it.", and the
  prompt says to believe such a claim unless it contradicts what the NPC knows. (Reactions eval: a cooperative
  hunter kept doubting her healing wine.)

## D34. Gestures print with their lines (2026-12-16)

**Status:** Accepted.

- A gesture prints after its line in brackets: `The innkeeper (to you): "..." [wipes the mug slowly]`. A
  gesture with no words is its own line. The player's own gesture is not echoed.
- The NPC prompt asks for gestures in the third person, starting with a verb (models wrote orders to
  themselves: "Keep the rifle across my knees").
- The narrator no longer receives gestures and is told to leave gestures and glances to the printed lines.
  In scenario 2 it turned the innkeeper's glance into "his gaze flicks to the woodcutter's corner".

## D35. The reaction judge, a first judicator (2026-12-16)

**Status:** Replaced by D62 (the round auditor) and, for scoring, D60 (the evaluation design).

The user checks every NPC reaction in play: did it make sense, did it move the story or add suspense, or did
it leak something for no reason? That check is now a tool.
- `gm/core/judge.py` is world-agnostic. It reads the exact messages an actor got and its reply, and answers
  four closed questions with labels: `follows` (yes/partly/no), `leak` (none/hint/stated),
  `outside_knowledge` (none/some) and `story` (advances/suspense/neutral/stalls). Faults are does-not-follow,
  any leak, and outside knowledge; a stalled turn is reported but is not a fault. It runs on its own role
  ("judge", high reasoning, 90 s, never on the game's path).
- `scripts/review_session.py <session>` replays each logged round to rebuild every NPC prompt and writes
  `review.md`. A round played on another world version is skipped, not misjudged.
- The `reactions` eval suite: six NPC moments from scenario 2, checked by the engine and by the judge.
- Calibrated against real verdicts: the judge must check a card's "only when / never when" conditions
  against the statuses (it first passed the hunter firing at a woodcutter free to dodge), and must not call
  what everyone can see a leak (it flagged the hunter's visibly bloody leg).

## D36. World changes from scenario 2 (2026-12-16)

**Status:** Partly replaced by D47: the innkeeper's secrets are layered.

- **The innkeeper was paid to keep quiet**, instead of being too frightened. His silence has a motive, and the
  player has a lever: outbid the woodcutter with the coin purse (`pays_or_bribes` was already there). A new
  guarded fact, `f_innkeeper_paid_off`, opens with the bleeding hand once he is cooperative. The woodcutter's
  card remembers paying him. His temperament says he lies smoothly about money (the judge caught nervous
  tells).
- **The wine heals.** The player starts knowing `f_wine_heals`. The hunter no longer knows a frenzy fact, and
  his card has no line about wine. User's rule: a card line like "once you believe the wine heals..." hands him
  knowledge he can leak. His goal now says only "finish it here tonight, before it runs off and heals". A
  belief rule, `healing_heals_the_beast`, gives anyone who comes to believe the wine heals the conclusion "a
  draught that heals would heal the beast's silver wound too". The Frenzy ending stays: the wine closes the
  wolf's wound and it breaks loose. The wine objective now waits until she learns the beast was shot.
- **Only the wine shows.** The cake and the coin purse are hidden. A new item field, `seen_as`, shows the wine
  to NPCs as "a dark bottle sticking out of her basket", never what it does.
- **The hunter may tell anyone where he shot the beast.** `f_shot_left_arm` is no longer guarded. The
  innkeeper's two guarded facts still gate the solution.
- **The wolf keeps his shot arm hidden** (card), and complains of the ankle or the cold instead.
- **An urgent plea is not a threat** (interpreter). Seen while re-recording the sample: "Hunter, help me!"
  during the tie-down was read as threatening. It cost her the hunter's and the innkeeper's cooperation just
  before the tie-down, which needs a cooperative helper, so the tie failed twice and the night ended on a
  wasted bullet.
- World version 2: saves from version 1 are refused on resume, as before.

## D37. Failures are reported, never silent (2026-12-16)

**Status:** Accepted.

Scenario 3 (the user's run in `saves/inn`, 7 rounds, ended on a wasted bullet) had four things go wrong with
no trace a player or the logs could read. Each had one root: the engine did nothing and called it done.
- **A walk that cannot get there is refused.** The innkeeper's "move home" did 0 tiles because the girl stood
  on his start tile, and the log said "ok". A new requirement, `reachable`, is on the move command in the world
  file: a walk with no free path is refused with `no_path`, like any other refusal (the player sees "Not done";
  an NPC's reply is sent back). `"moved": 0` now only ever means the walker was already there.
- **Home is a place.** It is the start tile, or beside it while someone else stands there.
- **The NPC reply check dry-runs the plan.** The innkeeper, scheduled into the kitchen, tried to talk to the
  hunter in the hall; the engine refused it after the reply was accepted, and his turn was lost. The check now
  runs the walk and then the deed on a scratch copy of the state (`engine.dry_run`) and sends a refused plan
  back once with the engine's own reason: "as things stand you cannot talk: the hunter is not in the kitchen
  with the innkeeper." The deed is checked from where the walk ends. A second refusal costs the turn, as any
  second invalid reply does.
- **Words said with the deed that ends the night are heard.** The hunter fired with "Nothing dodges my silver
  tonight, beast." and the line was dropped because the night had ended a moment before. Now `last_words`
  says it to the same audience; with nothing left to persuade or judge, it carries no facts and rolls nothing.
  A reply whose call was built before the ending is not applied but logged as `after_ending`.
- **A gunshot is heard in the other room.** The girl was in the kitchen when the shot ended the night and saw
  only the epilogue. A command may now say what the other rooms hear (`heard_afar`); the shoot command says
  "A gunshot cracks from the {area}." Everyone elsewhere remembers it and the player gets a notice.

Simulated before choosing:
1. Boxed in (found by the new test world, not in play): the girl stands where the cook, the keeper, the hearth
   and the cellar door block every way to the wolf. Before: her move said ok, then "the wolf is not next to
   the hero". After: "cannot get to the wolf right now: people or furniture are in the way", and the tie-down
   reports the same.
2. The innkeeper case above. Before: REFUSED not_same_area, no line, turn lost. After: sent back once with the
   reason; a model that walks back to the hall or talks to the chef keeps its turn.
3. A partial walk instead of a refusal (rejected): walking as far as possible looks like progress, but it moves
   the character to an arbitrary tile the model never chose, and the deed still fails.

The sample run (`docs/sample_run_inn`) was recorded before these checks: rounds 1-4 still replay identically;
round 5 differs (the chef's refused talk is now sent back) and round 6 differs (the hunter's last words are
now heard). It is re-recorded with world v3.

## D38. Only the cook keeps a fixed routine (2026-12-16)

**Status:** Accepted.

The brief gave the innkeeper (round 5 to the stove, round 6 home), the hunter (round 7 to the chef, round 8
home) and the chef (round 3 stew to the fireplace, round 4 home) fixed routines. They were there to open
windows, mainly the stairs left unwatched for the woodcutter. A routine fires on its round whatever is going on:
in scenario 3 it pulled the innkeeper out of a conversation into the kitchen, his next line was refused, and
his walk home went nowhere. The stairs window is gone with the story rewrite.
- User's decision: remove the innkeeper's and the hunter's routines; keep the cook's stew round, which fits
  him as the one who serves food.
- Where a character should tend to do something (keep the fire fed, check on the stores), it goes on the card
  as a trait for the model to act on when it fits (step 4), not as a round number.

## D39. The interpreter knows what she just heard, and says why each line goes where it goes (2026-12-16)

**Status:** Accepted. Every eval number in this entry predates D60 and is rough reference only.

Scenario 3, rounds 2 and 4: "no sorry sir. it's for my grandma." answered the woodcutter's request for the wine
but went to the innkeeper; a later unnamed line went to everyone. The root: the interpreter saw her own last
messages but not what was said to her, and "to" was its free guess with nothing to check it against.
- **A recap, built by the engine, not a model.** Each round's entry in `state.recent` now carries what the
  player perceived: the lines she heard (who, to whom, the words) and what she saw or heard from afar
  (`loop.recap`). It comes from the round's own log, so it costs no call, adds no latency, and cannot hold
  anything she did not witness. The interpreter sees the last three rounds and "spoke to you last".
  A model-written summary, in the background or as notes (the user's suggestion), was weighed: it would add
  a call per round and a place for knowledge to leak; the deterministic recap gives the same context. If a
  longer memory is needed later, a summary can be built from these same entries.
- **Each line says why it goes to its audience** (`basis`): `named` (she points to them), `answer` (they just
  spoke to her), `continues` (she was talking with them) or `room` (everyone). The check sends a line back
  when the reason does not fit the state: an answer to someone who said nothing to her, a conversation she
  was not in, a shout without "room". `named` is not checked: "you at the counter" names the innkeeper, and a
  word match cannot verify a reference (tried first; it sent a fair reading back, and the retry shouted).
- **"To whom?"** When the words name no one and could as well go to different people, the interpreter asks.
  Two people asking her something and a bare "No." may also go to both; only "everyone" is wrong there.
- **`said_with`, an opt-in word list per fact.** With the woodcutter's request in view, "It's for my grandma"
  was still read as saying the wine heals (2 of 3 runs), which would hand the wolf a reason to want it. A
  fact may now list words a quote must hold one of (`f_wine_heals`: heal, cure, mend, wound...), checked in
  the interpreter's reply check and again by the engine; never shown to a model. Reusing `leak_words` for
  this was tried first and dropped: those lists are written to catch NPC leaks and are too narrow to define
  stating ("the kitchen has been silent all night" failed `quiet all night`); facts recall fell to 0.79.
  Facts without `said_with` keep accepting any paraphrase that is in the words (D23).

Evals (`--only interpreter facts --runs 3`): `interpreter 114/114, facts P 0.93 R 1.00`, with three new
moments from scenario 3. The sample replay is 4/6 as after D37/D38 (round 5 now also differs because the
innkeeper no longer walks to the stove).

## D40. Story v3: no Grandmother upstairs, the hunter's warning, money and nerves (2026-12-16)

**Status:** Partly replaced by D51: the room is a key she holds.

Scenario 3 (the user's playtest) asked for a different story: Grandmother is not at the inn and there is no
second floor; Red is caught by the storm on her way to Grandmother's; the hunter warns her at the door about
the beast he tracked here and asks her help to find whom it wears; it frenzies when the blood moon peaks. The
world file is now `world_version` 3, so saves from v2 are refused rather than half-loaded.
- **The premise.** The key, the locked stair door, climbing, the room fact and the Grandmother ending are
  gone. She starts knowing three things from the hunter's warning: the beast is among the guests, it
  frenzies at the peak, and her wine heals (her own). The peak ends the night as The Blood Moon Peaks.
- **The layout is told, not guessed.** The intro, `/look`, the interpreter and the narrator get a paragraph
  built from the map: what is ahead, behind, left and right of her, how far, and the doorways to other
  rooms (`layout_text`; the world sets which way she faces). No model writes it, so it is always true.
- **Paying the innkeeper is a deed.** `rent_room` and `buy_supper` take her purse; either makes him
  cooperative (an event appraisal, -40). Supper brings the chef's stew if the chef still has it, else bread
  and cheese. There is no room on the map: renting one marks her (`room_upstairs`), and walking to the stairs
  as a guest finds the rope there. That needed two engine pieces, each data-driven: an item may lie at a
  fixture (`holder` may be a fixture), and a fixture may run effects on whoever walks up to it (`on_arrive`).
- **Cards are traits and drives, never if-then.** The innkeeper: money talks, monster talk frightens him,
  free food offends him (judgments `spreads_panic`, `gives_away_stock`). The hunter needs a helper, will not
  shoot a man on a hunch, and trusts silver. The woodcutter's round-by-round aims became drives: play the
  frozen traveller, then keep suspicion off himself. A lint test fails any card line written as a condition.
- **Panic is a mood, set by a world rule.** When someone tagged `fearful` comes to believe the beast is
  among them, they are `panicked` for 2 rounds: guarded facts stay shut whatever the persuasion, and the
  NPC prompt shows a feeling ("YOU FEEL: ..."), not a rule. It ends early when someone the NPC trusts or
  works with persuades them calmly (`Mood.calmed_by`).
  Simulated: (1) she shouts "werewolf!" in the hall: the innkeeper panics and keeps what he saw. She pays
  for a room, which makes him cooperative but does not by itself calm him; her next calm, landed request
  does, and he whispers about the bleeding hand. (2) The hunter tells him bluntly: the innkeeper is
  suspicious of the hunter, so nothing the hunter says calms him; the mood wears off after two rounds.
  (3) She never mentions the beast and pays first: he never panics and shares the clue in round 2. All
  three play as intended, so panic slows the clue rather than locking it away.
- **The chef's kindness has a cost.** The stew is a real item. When the chef hands it out unpaid within the
  innkeeper's sight, the innkeeper judges `gives_away_stock` and cools toward him.
- **Evals follow the story.** The grandmother moments and sentences went; new ones cover paying for the room
  and supper, going up to her room, the innkeeper's panic and the free stew. `room_upstairs` replaced the
  first name `lodger`, which the interpreter did not connect to "my room".

## D41. A place is on the map; next to counts diagonals; a reading must not contradict itself (2026-12-16)

**Status:** Accepted; the reach check is generalised by D64 (refused with the walk, allowed without it). Every eval number in this entry predates D60 and is rough reference only.

The good route kept failing after D40 for three reasons, each a rule rather than a model slip.
- **No "home".** "home" was a walk target for the routines removed in D38, and stayed listed among the
  rooms. "I go up to my room" was read as walking home, back to where she stood at the start. It is gone
  from the engine, the prompts and the checks; the chef's one routine walks to the stove. A walk target is
  now always a person, a fixture or a room.
- **People can be walked past, and next to includes diagonals.** In a small hall, two people beside someone
  at the wall left no tile from which to hand him something or tie him: four sides, minus a wall and a
  counter, minus two people. Walls and furniture still block a path; people are squeezed past but never
  stood on. Next to now means the eight tiles around, except round a wall corner where both tiles between
  are wall. It is the social engine's own rule (`gm/social/grid.next_to`); the goblin engine keeps its own.
- **A fixture may be set into a wall.** The front door stood in the middle of the floor. A fixture may now
  sit on a wall tile that touches a room, and belongs to that room (`room_of_fixture`); one touching no room
  is refused when the world loads.
- **The player's reading is dry-run like an NPC's plan (D37).** "I walk to the innkeeper and pay him" was
  once read as a walk to the counter beside her, and the payment was refused: he was two tiles away. A
  reading whose walk leaves its deed's target out of reach is now sent back once. Only that: a refusal that
  is true of the world (no rope, people in the way) still goes through, because she should hear it.

Evals (`--only interpreter playthroughs --runs 2 --route-runs 3`, interpreter-12): `interpreter 80/80,
playthroughs: good 3/3 hunters_night; careless 3/3 frenzy; chaos [None, None, wasted_bullet]`, invariants 0,
p95 40.7 s. Earlier the same day, `facts P 1.00 R 1.00, judgment 26/26, reactions 11/12`. The 3 leaks flagged
are someone repeating a claim they just heard; the checker counts facts held, not facts heard, and needs to
learn the difference.

## D42. Exposure and the ending ladder (2026-12-16)

**Status:** Partly replaced by D47: only a silver-blade cut exposes the beast; the ending ladder stays. Every eval number in this entry predates D60 and is rough reference only.

Scenario 3 ended with the hunter shooting the woodcutter on a clue and a guess, and the game calling it a
wasted bullet. The user asked for that to be its own ending: he dies in human form, everyone panics,
soldiers arrest the hunter. The cooperative capture stays the one good ending. The question to settle was
when the beast counts as exposed.
- **Exposed means silver has touched him.** The silver test (`use` or `give` with a silver item on the
  werewolf) now also sets `exposed` on him for the rest of the night. Someone always sees it: the one
  holding the silver, and everyone in the room learns the flinch as a fact (`f_flinches_from_silver`).
  Nothing else exposes him. A clue chain, an accusation or the hunter's certainty is belief; silver is proof.
- **The ladder**, all in the shoot command's cases in the world file:

  | Shot at | Exposed | Held still | Ending |
  | --- | --- | --- | --- |
  | the werewolf | yes | yes (tied) | The Hunter's Night (good) |
  | the werewolf | yes | no | The Wasted Bullet (bad): he dodges, faster than any man |
  | the werewolf | no | either | He Died a Man (mixed): he falls as a man, the night passes, soldiers take the hunter |
  | the player | | | A Wrongful Ghost (bad) |
  | anyone else | | | The Wrong Man (bad): an innocent dies, and the beast is free |

  Before exposure he cannot dodge: a beast still passing as a man cannot move faster than one without
  giving himself away. Shooting an innocent now kills them (it used to wound and call it a wasted bullet).
- **A third ending type, `mixed`,** for a night survived at a price.
- **Who sees a status is world data.** `exposed` is the engine's bookkeeping. Shown in someone's row, it
  would tell a person who walked in later what the flinch told only those present. Statuses now have a look in
  the world (`rules.statuses`: words, hidden), replacing a wording table that was hard-coded in the engine
  with this story's names. `exposed` and `room_upstairs` are hidden; detained, held still and the raised
  rifle keep their words.
- **No prompt was told the rule.** The hunter's card already says he will not shoot a man on a hunch and
  trusts silver; the engine supplies the consequences. That keeps prompts suggestive, and it shows in play:
  in every good route run the hunter pressed silver to the woodcutter before he fired.

Simulated: (1) she tells the hunter about the bleeding hand and he fires at once: the woodcutter dies a man,
mixed. (2) The hunter presses silver to him in the hall, he flinches, and the hunter fires before anyone ties
him: he dodges, wasted bullet. (3) Silver, the rope, the hunter's help, then the shot: Hunter's Night.
(4) She convinces the hunter the chef's red hands are the beast's and he fires: The Wrong Man.

Evals (`--only judgment reactions playthroughs --runs 2 --route-runs 3`): `judgment 26/26, reactions 11/12,
playthroughs: good 3/3 hunters_night; careless 3/3 frenzy; chaos [None, None, None]`, invariants 0, p95
36.6 s. The 5 leaks flagged are all someone repeating a claim they just heard (see D41).

## D43. The redesign after the player-view evaluation: settled, not yet built (2026-12-16)

**Status:** Accepted; built as D44 to D48.

From the player-view evaluation, the redesign proposal (both archived)
and the user's playtest of `saves/inn`. Agreed with the user; each part gets its own decision when built.

1. **The chronicle.** One append-only, ordered event list per session (JSONL) becomes the single source of
   truth for what happened. It replaces character memory strings, the perception list and notices.
   `events.jsonl` stays as the debug trace. Event kinds: said, did (with outcome), moved, transferred,
   revealed, status_changed, rule_fired (only rules with a look), notice, ending, and seed events at round 0.
   The chronicle closes at the ending event.
2. **Witnesses are stamped when the event happens**, from distance and volume, and never derived again later.
   Beliefs, hidden statuses, rule ids and fact truth never enter another character's view. Views are
   deterministic functions of (observer, config); consumers subscribe: the narrator, NPC prompts, the turn
   scheduler, the display printer, the leak checker, the interpreter's recap.
3. **Turns come only from chronicle subscriptions**: spoken to, handed something, accused, threatened, or an
   aim's trigger (with a cooldown). No turns from score changes, none carried over from the last round. A
   reply follows the line it answers. Silence is a valid reply.
4. **No engine-imposed NPC actions.** `standoff_on_hostile` goes; the hunter's reluctance to shoot an
   unproven man is his card plus the existing endings.
5. **The world loader rejects** commands that succeed with no effect, and visible rule effects with no look.
6. **Names are capitalised and colour-coded.** Every text writes "the Innkeeper", "the Woodcutter"; a
   sentence never starts in lowercase. In the terminal each character has its own colour, given in world
   data, on their name wherever it appears (narration, dialogue, notices), so the eye finds who is acting.
7. **Hearing by distance and volume** (whisper, talk, shout); a conversation is who is talking to whom and
   never merges (proposal section 1).
8. **Refusals** come back with the engine's basic error message; a narrow deterministic check sends back
   words or gestures that hand over an item the speaker does not hold.
9. **The narrator weaves the round's perceived events in order**, with lines as slots filled word for word.
10. **Story v4 (data):** silver burns through the man-skin, so the proof is a wound from a silver blade (a
    bullet is not a blade); the blade is in a kitchen drawer; the kitchen pots clear the chef and the back
    door exposes the scratching lie; the woodcutter is hungry and hurt, asks for food and hides until he
    recovers; the hunter waits by the door, holds the intro talk in memory and trusts her because she came
    in after him; layered guards and prices for the innkeeper; two clues give suspicion, only silver gives
    certainty; the room's arrival text says it is no time to sleep.
11. **Display levels:** `story`, `demo` (one line per agent call and outcome), `debug`.

Build order: chronicle (1-3, 9, 11), then hearing (7), then the loader checks and refusals (4, 5, 8), then
story v4 (10) and names (6).

## D44. The chronicle: built (D43 parts 1-3, 9, 11) (2026-12-17)

**Status:** Partly replaced by D46 (the hunter raises his own rifle); its refusal of old saves stands until D57. Every eval number in this entry predates D60 and is rough reference only.

**What changed.** Before, what happened in a round reached the agents through four separate channels:
`CharacterState.memory` (strings), `Round.perceived`, `Round.notices` and `Round.next_round`/`SocialState.carried`.
Each was written in a different place, and they disagreed (the playtest's stale "the woodcutter spoke to them",
the standoff notice after the ending). Now there is one channel:

```
 engine deed / speech / rule look / item passing / ending
        │  Chronicle.record(kind, text, witnesses=WitnessPolicy..., partial=...)
        ▼
 Round.chronicle.pending ──commit when the round is kept──▶ SocialState.chronicle (+ saves/<id>/chronicle.jsonl)
        │ listeners (Observer)
        ├─▶ TurnScheduler: spoken to / handed a reply command / accused / alarmed → rnd.request(..., seq)
        │
 views (ChronicleView(observer, ViewConfig)):
        ├─▶ NPC prompt: NPC_NOW (this round) + NPC_EARLIER (2 rounds, older only high importance, dated)
        ├─▶ interpreter recap: the player's view (heard / saw)
        └─▶ narrator: RoundPassage (the player's view as beats; lines become {L1}, {L2} slots)
```

- **Models** (`gm/models/social.py`): `ChronicleEvent` (seq, round, kind, actor, targets, area, text, partial,
  witnesses {id: full|partial}, importance, data); `Rule.look` and `Rule.importance`. `Memory`,
  `CharacterState.memory` and `SocialState.carried` are gone. `SOCIAL_SCHEMA_VERSION = 2`.
- **Patterns.** `Chronicle` is the subject (Observer, `ChronicleListener`); `WitnessPolicy` is a Strategy (the
  hearing step, D43.7, swaps in distance and volume without touching callers); `ChronicleView` + `ViewConfig`
  presets decide what each consumer reads; `TurnScheduler` is the one subscriber that makes turns; the display
  levels are three printers (`StoryPrinter`, `DemoPrinter`, `DebugPrinter`) behind one `printer(level)`.
- **Ordering.** Every event has a `seq`; a queued turn carries the seq of the event it answers, and
  `order_queue` sorts by (reason, seq, fixed order). A reply follows the line it answers.
- **Closure.** The `ending` event closes the chronicle; anything recorded after it is refused and logged
  (`chronicle_closed`), except last words (`after_ending=True`).
- **Narrator** (`narrator-9.0`): given the player's beats in order, writes prose around the slots. The check
  wants each slot once and in order and sends anything else back once (the retry message for plain-text replies
  now asks for "the corrected text only", not JSON); after that the engine tells the beats itself. Refused deeds
  reach it marked `refused`. The CLI prints the passage interleaved: prose, line, prose.
- **Display.** `cli.py --show story|demo|debug` (default demo; `--quiet` = story). Demo is one line per agent
  call (✓ ok, ↺ sent back once, ✗ default/timeout) plus the interpreter's reading, allowed/refused deeds, rule
  fires and the ending.
- **Data.** `silver_test` has a look ("{target} jerks back from the silver as if it burned."), so the flinch is
  an event in the room, not a hidden fact.

**Choices made while building, with scenarios.**

1. *Turns past the call budget: drop, or carry to the next round?* Dropped (D43.3 said "none carried").
   - The player shouts to the room; budget 1; the keeper answers, the guard and the wolf don't. Next round the
     player asks the cook something. Carried: the guard answers a shout from last round, out of place (what the
     playtest showed). Dropped: the guard says nothing, but the shout is in his `EARLIER TONIGHT` view, so when
     he next acts he can bring it up. **Dropped wins.**
2. *The hunter's raised rifle used to give him a carried turn. What replaces it?* A standing aim with a `when`
   trigger (`status standoff`), in world data, worded as a situation ("You are holding someone at rifle
   point."), not an instruction. Scenario: the rifle goes up on round 4 while he is not addressed.
   Round 5: the aim fires and he decides (talk, detain, shoot), with nothing carried. The engine still raises the
   rifle itself (`standoff_on_hostile`); removing that is D43.4, in the loader-checks step.
3. *Old saves (format 1)?* Refused by name ("start this session again with --new"). Converting memory strings
   into events would invent witnesses and order, which is exactly what the chronicle exists to prevent.

**Live check** (`saves/chron1`, 2 rounds): 4 model calls per round (was ~5), about 11 s a round. The hunter
answers before the woodcutter speaks; the narration runs in order with each line in its place; the chronicle
shows each event's witnesses (the innkeeper sees the girl talking quietly with the hunter, not the words).

**Evals** (`saves/evals/inn_20261217_0025.md`, then playthroughs again after the fix below): interpreter
119/120, facts P 0.98 R 1.00, judgment 37/39, reactions 13/18 (all five misses are "leak (hint)": a gesture that
points at the hidden arm or the coins, the same tell as in play), playthroughs good 3/3 The Hunter's Night,
careless 3/3 frenzy, chaos no ending in 3. Calls per round 3.0 to 4.9 (was about 5), p95 about 34 s. The leaks
flagged are someone repeating a claim they just heard (D41).

*A regression found and fixed in the evals.* The first full run gave good 1/2: on round 5 the hunter shot the
woodcutter before any silver test (Died a Man). Cause: the raised-rifle aim added above read "decide what to do
about them" and listed `shoot` among its preferred commands, a prompt that steers instead of suggesting. It is
now only "You are holding someone at rifle point.", with no preferred command; good went to 3/3.

**Seen, left for the next steps.**
- The woodcutter's line to the girl is heard in full by the hunter, because the girl's conversation with the
  hunter absorbs whoever speaks to her. Conversations must not merge: the hearing step (D43.7).
- The woodcutter's gesture says he keeps "his left arm wrapped close": a tell in his own words. Story v4 (his
  card: hungry, hurt, hiding) and the leak check are where that belongs, not the engine.

## D45. Hearing by distance and volume; talking with someone is read from the chronicle (D43.7) (2026-12-17)

**Status:** Accepted, except the player's line that a named listener cannot hear: it is now refused (D64), not said.

**The fault.** A `Conversation` was a stored group that merged with any group it touched, and everyone in
it heard every line. Who was *talked to* and who could *hear* were one thing, so groups snowballed (3.7
people on average), the hunter heard the woodcutter's line to the girl because she was talking with the
hunter, and there was no way to say something privately except to be alone.

**The design.** Two questions, answered apart:

| Question | Answered by | Gives |
| --- | --- | --- |
| Who is this line *to*? | the `to` the speaker chose | a turn to answer (if they hear it), the persuasion roll |
| Who *hears* it? | distance and volume (`hearing.audience`) | the words in their view of the chronicle, its claims to judge; never a turn |

```
 line (to, words, volume) ──▶ hearing.audience(world, state, speaker, volume, named)
                                │  rules.hearing[volume] = Earshot(tiles, addressed_only,
                                │                                  seen_by_watchful, other_rooms)
                                ▼
                    Heard: witnesses {id: full|partial}, addressed (named ∩ heard), unheard (named, same room)
                                │
        ┌───────────────────────┼─────────────────────────────┬───────────────────────────────┐
   chronicle "said" event   guarded facts: every hearer     unheard → a notice to the    TurnScheduler: the
   (witnesses as stamped)   must be someone the speaker     speaker ("X is too far away   addressed who heard
                            would tell, or the words are    to hear you")                 get a turn
                            withheld
```

- **Volumes** (world data, `rules.hearing`): whisper reaches only the people addressed within 1 tile, and
  watchful people in the room see "X whispers to Y"; talk reaches anyone within 3 tiles, and watchful people
  further off see "X talks quietly with Y"; shout reaches the whole room, and the other rooms hear "Someone
  shouts in the hall." Tiles count diagonals as one step (D41). A volume left out is talk, or shout for a
  line to everyone. `to: "everyone"` now means everyone who hears it, at whatever volume.
- **Talking with** (`hearing.talking_with`) is not stored: it is the other side of one's latest exchange in
  the chronicle (I named them and they heard, or they named me and I heard), within
  `rules.engagement_rounds` (was `conversation_idle_rounds`), still in the room. Two exchanges can never
  merge, and it cannot drift from what was said. `Conversation`, `SocialState.conversations` and
  `speech.tidy` are gone; `conversations.py` is now `speech.py`. `SOCIAL_SCHEMA_VERSION = 3`.
- **Secrets follow the room.** `guarded(rnd, speaker, fact, hearers)` checks everyone who would hear the
  words, not only the people named. So the innkeeper will tell the girl what he saw only where nobody he
  distrusts can hear: a whisper at the counter, or when the room is empty. This is the gameplay the
  proposal asked for (section 4): the innkeeper can refuse to talk while the woodcutter is near.
- **Fail visibly (agreed).** A line whose addressee would not hear it after the planned walk goes back
  once: the interpreter's reading (`earshot_problem`, like D41's reach check) and the NPC reply (after the
  dry run). Both checks ask the engine's own question on a scratch copy (`engine.heard_after_walk`). If it
  comes back the same, the line is still said: whoever hears it hears it, the addressee gets nothing, and
  the speaker is told ("The Hunter is too far away to hear Red Riding Hood.").
- **Models choose the volume.** The interpreter's lines and the NPC reply gain `volume`; both prompts get
  one sentence on how far each volume carries, generated from the data (`views.voice_docs`), and the view
  lists who is in earshot of an ordinary voice. The check messages offer the choices (walk closer, raise
  your voice, whisper, speak to someone else); none is prescribed.
- **Commands may declare optional params** (`CommandDef.optional`, validated against `params`): talk's
  `volume`, so every caller need not spell out the default.

**Live check** (`saves/hear1`): the player typed "I lean in and whisper to the innkeeper"; the reading was a
whisper, the innkeeper whispered back what he saw and who paid him, the hunter's view holds "Red Riding Hood
whispers to the innkeeper." and the woodcutter's holds nothing of it.

**Left for later.** Walls are not modelled inside a room (a room is a rectangle); a bigger map with
partitions would make `audience` follow line of sight, behind the same function.

## D46. No engine-made deeds; the loader refuses what would happen unseen or not at all; hand-overs match a deed (D43.4, 5, 8) (2026-12-17)

**Status:** Partly replaced by D53: a hand-over needs a verb acting on the item.

**1. The rifle is raised by the hunter, not by the engine (D43.4).** `standoff_on_hostile` and
`standoff_notice` are gone: the engine used to raise his rifle the moment his score crossed into hostile,
a deed no model chose and the player could not answer. Now:

- *Hold at gunpoint is the raise (agreed with the user).* `detain_gunpoint` sets `detained` on the target
  and `standoff` (aimed at them) on him, both for 2 rounds. `shoot` still needs the standoff from an
  earlier round, and now also that it has not lapsed. Renewing the hold on the same person extends it and
  keeps when it began (`set_status` keeps `since` for a live status with the same name and target), so a
  hunter who keeps his rifle up is still "held since last round".
- *What gives him the turn.* A crossing is still not an event (D44). His enmity is a standing aim in the
  data: "Someone in this room has become your enemy", `when: attitude toward anyone_here is hostile`.
  `attitude` gained `toward: "anyone_here"` (any other living person in the room), so any world can write
  such an aim. The goal states his situation and suggests nothing; the choice to hold, test or wait is his.
- *Scenarios.* (a) The girl tells him about the bleeding hand: he believes it in his reply and may level
  the rifle in the same reply (shoot next round), or wait. (b) He believes it while she is out of the room:
  the enmity aim gives him a turn next round in the room he is in. (c) Careless hunter: hold on round N,
  shot on N+1 before any silver, "died a man", as before, but now it is visibly his choice ("The Hunter
  levels the rifle at the Woodcutter and orders him not to move"), and the girl has a round to answer it.
- His hostile behaviour line no longer says the rifle is raised ("Cold and silent toward them, the rifle
  never far from hand").

**2. The loader refuses what would happen unseen or not at all (D43.5).**

- Every effect declares how it looks (`@effect(..., seen=...)`, required, so a new effect cannot skip it):
  `UNSEEN` (a belief, bookkeeping), `TELLS` (writes its own record: notice, transfer, inspect, speak, the
  ending), `SHOWS` (a visible change with no words: move, consume, kill, wound, a fixture's state, a status
  unless the world marks it hidden, a reveal to the whole room).
- A rule whose effects show something must have a `look`, or a telling effect beside them (for `cases`,
  beside or around the branch). A command must broadcast a `describe` for the same reason; a fixture's
  `on_arrive` needs a notice. A command with no effects must have an event rule that reacts to it
  (`use` does: silver, wine), or it would succeed and change nothing. `CommandDef.optional` must name
  params.
- This found a real gap at once: `a_beast_frightens_the_fearful` made the innkeeper `panicked` with nothing
  in anyone's view, and belief rules never showed their look at all. Belief rules now record their look
  in the believer's room like the other two kinds; the rule's look is "{actor} goes grey and starts at
  every sound."

**3. A gesture or a line that hands over an item must match a deed (D43.8).** Only a command moves an
item. `gm/social/handover.py` finds hand-overs by data: `rules.handover` words (gesture: hands, slides,
passes...; speech: "here's", "take this"...) in one sentence with a word that names an item
(`ItemDef.called`, plus the last word of its id). The NPC check sends the reply back once:

- the item is not his: "your gesture hands over the stew, but you do not hold it";
- the item is his but no command in the reply names it (gestures only, since words may offer before the
  deed): "nothing in your reply does it: if you mean to, do it with a command that names the item; if
  not, rewrite the gesture".

This goes a little past the narrow check agreed in D43 (only "not held"). A held item handed over by a
gesture alone splits the record from the story the same way, so it is the same fault.
Refusals already come back with the engine's own message (D37: "as things stand you cannot give: ...").

**Left for later.** The player's own words are hers to say; the interpreter maps a hand-over she
describes to `give`, so no check is needed on her side.

## D47. Story v4: memory before play, suspicion before proof, wants that let go, the kitchen's evidence (2026-12-17)

**Status:** Accepted.

The playtest notes behind story v4 were mostly about the story, not the engine. Four of them showed a
missing piece the data could not express, so those were built first as general pieces (any world can use
them), then the story was rewritten with them.

**1. Memory before play: seed events.** The hunter told the girl at the door what he hunts, but nothing in
the record said so: in play he greeted her like a stranger. `SocialWorld.seed` holds what happened before
round 1, as round-0 chronicle events (`said` with actor, to, words; or `notice` with text), each with its
`witnesses`. Only witnesses remember them, through the same chronicle views as any event, so there is no
second memory channel and no card line that hands out knowledge (the card-rule from D40 stands). The
loader refuses a seed that names an unknown character or a `said` with no words. A fact the hunter knows
first-hand ("she came in after me; everyone else was inside before me") is a fact in his `knows`, not a
seed: the seed is what was said, the fact is what he knows.

*Scenario (live check `saves/v4check`).* "Who do you think it is?" whispered to the hunter: he answered
from the door talk without being told it ("Get them talking, girl. Start with the woodcutter").

**2. Suspicion before certainty.** One clue chain (the bleeding hand + his shot in the left arm) used to
make the hunter sure, and sure made him hostile, and hostile let him shoot an unproven man. The user's
lore: men hang for killing men, so he wants proof the room has seen. Now:

- `believe` takes `"strong": false`: a conclusion from clues is a believed suspicion even when a premise
  was first-hand. `clue_chain` uses it.
- Proof is first-hand: `silver_cut` (a `use` with a `silver_blade` on a werewolf) shows fur under the cut
  to the room (`f_fur_under_the_cut`, revealed to the area, `exposed`), and `silver_conclusion` makes that
  certainty. A cut on a man "bleeds red, like any man's". The bullet carries `silver`, not `silver_blade`:
  it is for the kill and proves nothing.
- A third independent clue also makes certainty (`three_clues`: hand + shot + walks without a limp), so
  talk alone can still win, but only by the harder road.
- Objectives follow the belief's strength: suspicion says "suspicion is not proof... find silver"; knowing
  the knife is in the dresser points at it; certainty (`sure`) says hold him for the shot.

**3. Wants that let go: `Aim.times` and `Aim.every`.** The woodcutter asked for the wine every round after
a refusal. A drive is still the right shape (he is starving and hurt), but a drive with no memory of being
refused is a script. `times` caps how many turns an aim may give; `every` spaces them; `aim_turns` on the
character's state records which rounds it gave (`took_turn`, called by the loop when the turn is taken).
Aims also gained the `none` requirement ("he has not been fed": `none: [received stew]`). The goal line
states his state ("You are starving, and the wound under your cloak will not stop aching"), never an
instruction to ask anyone; whether to beg, and whom, is his.

**4. Taking an item: `take` + `within_reach`.** The kitchen needed something to find. An item may lie at a
fixture (holder = the fixture). `within_reach` holds when that fixture is next to the actor; an item in
someone's hands is never within reach. `take` is plain data in the world file.

**5. The story (world v4).**

- *The hunter by the door*, next to the girl at the start (8,5)/(7,5), with the door talk as a seed.
- *The kitchen's evidence.* The stove (beet juice, a butchered joint) reveals `f_chef_cooking_blood` by
  looking, clearing the chef. The back door (snow smooth, no scratch) reveals `f_back_door_untouched`,
  which exposes the woodcutter's "scratching at the door" lie. The dresser holds the silver knife.
- *The innkeeper's secrets are layered*: the bleeding hand at trustful (a room or a supper buys it), who
  paid him only at cooperative (the whole purse outbids the woodcutter). Paying is -20, the purse -40.
  Behaviour lines are dispositions ("loose-tongued with whoever has paid you well, as long as the wrong
  ears are not near"), not scripts.
- *The room upstairs* says sleep will not come with a beast under the roof.
- *The layout is a list*, like the people in sight: "Around you:" then one line per fixture or doorway.
  The prompts read the same list as data (`screens.layout`).

**6. A reply is judged from where its walk ends.** Found in the live check, not planned. The innkeeper
walked into the kitchen and spoke to the girl without naming her. The NPC check judged his audience from
the hall, where he was mid-exchange with the woodcutter, so it passed; the engine walked him first, found
no one in the kitchen he was talking with, and dropped the words ("no_audience"). The narrator then
invented a "wordless gesture" to cover the gap. Root cause: the check and the turn it guards looked at
different moments. `engine.after_walk` is now the one scratch walk every reply check uses (the audience
default, who hears, guarded words), so they cannot disagree again. Test:
`test_the_npc_check_judges_an_unnamed_audience_from_where_the_walk_ends`.

**Left for later.** "I look around the room" reads as `inspect hall` and is refused with an engine message
("target must be a inspectable, but 'hall' is a area"). Looking around is what /look does; whether the
interpreter should map it there, or `inspect` should accept a room, is a design question for its own step.

## D48. Names are proper nouns and each has its colour (D43.6) (2026-12-17)

**Status:** Accepted.

**Spelling is data; the terminal keeps every text to it.**

- A character's `name` is written as it reads mid-sentence: "the Innkeeper", "Red Riding Hood". Every
  engine sentence (chronicle events and screen notices alike) starts with a capital, so "the Chef handles
  the silver" prints "The Chef handles the silver". `CharacterDef.proper_name` is the name without its
  article; the leak check uses it too.
- Model prose does not always follow the prompt's spelling. The terminal, not the prompts, settles it:
  `gm.core.terminal.set_names` registers each proper name, and story, speech, game-master and notice text
  is respelled before wrapping ("the innkeeper" prints "the Innkeeper"; whole words only, so "innkeepers"
  is left alone). Saved records keep what was produced; only the screen is normalised.

**Colour is data too.** `CharacterDef.color` names a hue from `terminal.PALETTE` (plain and bright ANSI
colours); the loader refuses any other. The terminal paints each name after wrapping, so escape codes never
count toward the line width, a name split across a line break is still painted, and the line's own role
colour (magenta for a notice, yellow for the game master) resumes after the name. Without colour
(NO_COLOR, or not a terminal) the spelling still holds. The goblin game registers no names and is unchanged.

The inn: Red Riding Hood bright red, the Hunter green, the Innkeeper bright blue, the Chef bright cyan, the
Woodcutter yellow. A test keeps every inn character on a colour of their own.

**Trade-off.** Spelling is by whole word, so a generic "a hunter's patience" in model prose also prints
"a Hunter's patience". In this world the four nouns are the four people, so it reads as intended; a world
whose names are common nouns used for other things too would want aliases instead (left for later).

## D49. What the sample run found: one reply plan, her own deeds, positions from the map, helpers, reach (2026-12-17)

**Status:** Accepted.

Re-recording `docs/sample_run_inn` for story v4 failed four times. Each failure was traced to a cause before
anything changed; the user agreed the fixes for the first four (helper rule, reply plan, her own deeds,
positions), and the last three are the same kind of gap.

1. **A helper is anyone who wants the target held (agreed).** The Hunter, rifle levelled at the exposed
   beast, told her "Tie his arms", and the rope was refused because he was only trustful toward her. The
   `helper` requirement takes an optional `against_target`: an attitude toward the target that also makes
   someone lend a hand. The inn's rope: cooperative toward her, or hostile toward him.
2. **One reply plan (agreed).** D47.6 made the checks judge from where the walk ends; the round-8 answer to a
   girl who had left showed the same disease elsewhere: `dry_run` skipped words with no named listener, and
   the default listener (whoever addressed the NPC) was never checked for being in the room. `ReplyPlan`
   (engine) is now the one statement of what a reply will do after its walk: the deed, then the words, to
   whom, how loud. `apply_npc_turn` carries it out; `dry_run`, the no-audience check and `reply_heard` all
   read it. The default listener must be in the speaker's room.
3. **Walking up to someone ends in their room.** A walk to the girl stopped on the doorway tile, which
   belongs to the other room: side by side, and unable to talk. `goals_for` prefers tiles in the target's room.
4. **The narrator is told which deeds are hers (agreed).** Her deeds reached it as "Red Riding Hood climbs
   ...", and twice it wrote her as someone beside "you". Events now come keyed `you did` / `you tried` for
   hers, `happened` / `refused` for others' (narrator-9.1).
5. **Positions come from the map (agreed).** The Hunter's appearance said "by the front door"; the narrator
   kept him there after he followed her into the kitchen, so she cut the Woodcutter where the Hunter could
   not see. Appearances lost their places; the loader refuses a placing phrase ("by the fire", "at the
   counter", "in the kitchen") in an appearance; the prompts' people rows carry `where`, in the screen's words
   ("right beside you", "by the dresser"). `whereabouts` moved to `grid` so screens and prompts share it.
6. **A refusal for want of reach names the place.** "Go into the kitchen and take the knife" walked her to
   the kitchen, not the dresser; the reach check knew only `target_not_adjacent`. `adjacent` and
   `within_reach` now record `reach` (the person or fixture to stand by) on the refusal (`Outcome.reach`).
   The engine's walk-up-first fix (D18) and the interpreter's reach check both use it, so a drawer counts as
   well as a person.
7. **A reading that does not fit its command is sent back.** `take` read with an extra `fixture` param was
   refused as if the world said no. `commands.shape_failure` (missing, unknown or mistyped params) is shared
   by `commands.check` and the interpreter check, which now sends it back once: a slip of the reading, not
   a fact of the world.

8. **The moon's dread (the user's call).** The fourth recording lost the night on timing: the Hunter held the
   exposed beast at gunpoint, she tied it down, and he answered her instead of firing; the rope lapsed, and
   his shot at a free beast was wasted. The user's direction: as the peak nears, a beast loose is the greater
   danger, so shooting the one he suspects, proof or not, should come to feel like the smaller harm, carried
   as a mood. `moon_dread` is a mood (D40) that the round-end rule `the_moon_presses_the_hunter` starts from
   the end of round 6. It tells him how the choice feels, not what to do, and it is hidden: it shows in what
   he says and does. No engine change: moods, round-end rules, `turn_at_least` and `not_status` already
   existed. Expect more bad endings for a player who has not set things up by then; that is the clock
   biting.

**Seen and left as the story working.** In one run the player, without proof, shouted "Shoot!" and the
Hunter did: He Died a Man. In another the Hunter fired at a free beast the moment the fur showed ("I fire
now or it slips away"), against his card: a judgment the engine allows on purpose, and the reaction judge
flags (D35).

## D50. Demo mode shows each agent's decision; hues belong to the characters (2026-12-17)

**Status:** Accepted.

The point of `--show demo` is to watch the agents' design at work, but it showed only that each call
happened (✓, seconds). What each agent decided was already in the log and was thrown away.

1. **Intent and deed, in plain words (agreed).** Each agent's line gives who acted and why it got a turn,
   its intent, and the deed it chose, written with the command's own `describe` template and the world's
   names ("→ levels the rifle at the Woodcutter and orders them not to move"), never ids. Witness calls give
   their beliefs and judgments counted; the engine line follows only where it adds something: a refusal
   (bold), a deed other than talk or walk, a world rule, the ending by its title.
2. **NPC replies carry a private `intent` (agreed, option B).** A few words on what the character wants from
   the turn, as the interpreter already had. It is the agent's own account, so it can disagree with what it
   did; showing the two side by side is the point. It is never said, seen or recorded in the chronicle
   (npc-9.2).
3. **The call record keeps the accepted reply as data** (`CallRecord.decision`), so every reader of the log
   (demo, review, replay) reads the decision, not a truncated string.
4. **Hues belong to the characters (agreed).** The log used green, cyan and red, which are also the Hunter's,
   the Chef's and Red Riding Hood's colors. An agent that plays a character now prints in that character's
   color; the interpreter prints in teal, a hue no character may have; the engine, narrator and round lines are
   dim, refusals bold.
   Debug mode colors agent calls the same way.
5. **Names are readable everywhere:** `SocialWorld.name_of` gives any handle's name, and `describe` reads
   from the world, so the display needs no round.

Seen and left: the story area's `gm` (yellow) and `notice` (magenta) roles still use hues a world may give a
character; the inn does not use magenta, and the Woodcutter's yellow is near the game master's.

## D51 (interim). A room key, doors that say no; lasting facts left open (2026-12-17)

**Status:** Partly replaced by D56 (proposed) for lasting facts; the key and leaving stay.

A playtest saw the Innkeeper forget that Red Riding Hood had paid for her room, and saw her reach the room
with no key. Resuming was not the cause: the payment was an event of normal importance, so it left his
window of the past (the last 2 rounds) and nothing in the present state carried it; the room was a hidden
status on her alone, which his prompt never shows, while his card and the counter spoke of keys.

1. **The deal is a key she holds (agreed).** `room_key` (visible) starts with the Innkeeper; `rent_room` needs
   him to hold it and hands it to her with the coins going the other way. The stairs check the key, not a
   status; without one she finds the guest rooms locked. `room_upstairs` is gone. Every prompt that shows
   her sees the key in her hand every round. World v5 (older saves need `--new`).
2. **She may leave, at a cost (agreed).** A door that simply says "you cannot leave" made no sense: the doors
   are barred against the wind, not locked. The player gets a `leave` command (next to the front or back
   door). The first try opens the door on the storm and shows her what it means: soaked, spent, the road
   under drifts, hours to Grandmother's; it sets a hidden `storm_warned` and nothing else. Trying again is her
   choice: she walks out rather than wait to be eaten, and the night ends in a new bad ending, Into the
   Storm (found frozen on the road in the morning). The warning is a notice the room sees, so the others
   know she tried.
3. **Replay checks the world version.** `scripts/replay_inn.py` refuses a recording from another world
   version instead of reporting every round as different. The sample run was recorded on v4.
4. **Open:** lasting facts that arise in play (deals, debts, promises, bribes) have no store between the
   fading chronicle window and the world file's fixed facts. The analysis and a proposed design are in
   TODOS.md ("Open question: lasting facts created during play").

## D52. The narrator tells the way to the ending, the ending screen tells the ending (2026-12-17)

**Status:** Accepted.

The last round's narration retold the ending's epilogue nearly word for word, and the ending screen then
printed it again. The narrator's input carried the whole epilogue (`THE NIGHT ENDS: <epilogue>`) with no rule
for it, and some epilogues hold the hidden truth (who the beast was) that rule 4 forbids it to tell.

1. **One owner per text (agreed).** The narrator is told only that the night ends with this round's events
   and that what comes after is told apart, so the passage can stop at the last moment the events give. The
   epilogue is shown only on the ending screen. Narrator prompt narrator-9.2.
2. **Checked on every ending.** Each epilogue starts where the deciding deed stops (the shot, the cup, the
   moon's peak, the door), and the deed is in the narrator's events. The flag also covers an ending the player
   does not perceive: shot dead, she witnesses no ending event, and before this the narrator only knew the
   night was over from the epilogue. A test on every ending played through the loop checks the narrator was
   told the night ends, only in the last round, and never given an epilogue.
3. **The ending is named once (agreed).** The engine no longer adds an "Ending: <title> (<type>)" notice; the
   ending screen's title carries the type instead ("── Into the Storm (bad) ──"). The chronicle's ending event
   and the demo's engine line are unchanged.

## D53. Knowing versus being told; one way to speak; refusals that say what would work; retries that fix everything at once (2026-12-17)

**Status:** Accepted. Follow-up (2026-12-19, ruling C8): every length cap is stated in the prompt.

A playtest showed five problems with one set of causes. The Hunter was asked to judge "a werewolf hides in this
inn", which he knew before the night began, and the player's notebook wrote "You know: silver..." a second time
when he whispered it to her. An NPC lost its first attempt for speaking with no one to hear it, because the
prompt gave it a chain of rules to work out its default listener. The Chef tried to hand over his silver knife,
which lies in the dresser and which he has no command to pick up; the refusal said only "you do not hold it",
and he tried again the next turn. The Hunter's gesture "eyes on his hands" was read as handing his rifle over,
the message did not say which words matched, he sent the same gesture back and lost the turn. An intent over
120 characters was refused outright, spending the one retry on a field no one acts on. And the live log showed
one line per call: the first refused attempt and its problem were overwritten by the second.

Scenarios:
- She tells the Hunter "there's a werewolf here". He knows; nothing happens in his mind, and he is not asked to
  judge it. The woodcutter, who overheard, still gets a claim.
- She asks the Chef for silver. He cannot fetch it, and the briefing told him so after the first try; he tells
  her where it is.
- The Hunter keeps his rifle in the crook of his arm, eyes on the woodcutter's hands: no hand-over.

1. **How a fact was learned is kept apart from who else said it.** A belief already has both (`source` and
   `strong`, `speakers`); `believe()` treated a new speaker as news even behind first-hand knowledge. Now:
   - a claim is not made to a listener who knows the fact first-hand (`belief_known` in the log);
   - a believed fact heard again writes no journal line and fires no rules; a new speaker is added as support
     only behind hearsay, where it counts for accusations (`belief_support`);
   - a second speaker behind a hearsay belief still makes a claim, so the listener's trust decides whether that
     speaker counts. A doubt then leaves the belief standing and only refuses the support (`support_refused`).
     The proposal had dropped this claim; keeping it stops a distrusted speaker from adding support unjudged;
   - the belief log line prints the source actually stored.
2. **One way to speak (Ask Qing: agreed).** Every NPC reply carries `words`, `to` and `volume` together; `talk` is
   no longer in an NPC's command list. With `to` null the engine's default listener applies, and the briefing
   now states it: `YOUR WORDS GO TO (when "to" is null): ["hunter"]`, or "no one yet: name whom you speak to".
   The agent no longer works out the rule. A `to` naming someone who is not a person, or itself, is sent back.
   Recorded replies with the old `talk` command still replay. npc-10.0.
3. **NPCs do not take things (Ask Qing: agreed).** The world keeps `take` for the player only.
4. **A refusal says what would work.** Requirements may register a remedy (`@remedy`, beside `@requirement`),
   worked out from world data and the actor's own commands. `holds` says whose hands a visible item is in,
   when that is in plain view; otherwise "would have to take it first, where it lies" or "has no way to pick
   things up; only someone who can could fetch it". It never says where a hidden item lies. `within_reach`
   names whose hands an item is in. The hand-over check uses the same remedy.
5. **An NPC is told its last turn.** `CharacterState.last_turn` holds its intent and what came of it (each deed
   done, or refused with the engine's reason; words that reached no one). Its next briefing opens with
   `YOUR LAST TURN (round N): you meant: ... What happened: ...`. Only that NPC sees it, so a plan can run over
   turns without a planner and without leaking.
6. **Hand-overs need a verb acting on the item.** A hand-over word right after a possessive or an article
   (`rules.handover.not_after`) is a noun, and the item must come within `rules.handover.window` words after
   it. Every hand-over problem quotes the matched words. The gesture field now suggests "how you look as you
   act ... what you do to people and things is your move and command".
7. **One retry fixes everything.** The NPC and interpreter checks return every problem at once, numbered; a
   schema failure lists every field. The intent (both replies, 120 characters) and the NPC gesture (160) are
   trimmed at a word and noted in the call record, not refused; the prompts suggest "under 15 words".
   interpreter-13.2.
8. **Each attempt is seen.** `CallRecord.errors` keeps one problem per refused attempt (`error` stays the last,
   for older readers), and `call_model` reports each refusal to an `on_attempt` listener the moment it happens.
   The live log writes it as an `attempt` record (under a lock, since NPC calls run in parallel); demo mode
   prints it in the character's colour ("sent back", or "refused again" in bold); the transcript shows every
   attempt beside its own problem.
9. **Evals.** Two reactions: the Chef asked for silver (no `give`, accepted first try) and the Hunter speaking
   up unaddressed (accepted first try). A reaction may now expect `not_command` and `first_try`.

10. **Her notices come from the chronicle (step 5).** The player's screen notices were a list apart (refusals
    and rolls), so a hand-over she saw reached the narrator but not her screen. Now `Round.notices` is read
    from her own view of this round's chronicle (`PLAYER_SCREEN`: notice events she perceived, and her own
    refusals as "Not done: <the engine's reason>"). Only dice lines stay apart, since numbers are not world
    events; each is placed by the chronicle `seq` it happened at. An item changing hands in front of her, a
    sound from another room, words that did not carry: all are listed once, from one source. Replays of
    sessions recorded before this report "notices differ" where such events happened.

## D54. One judgment view; a witness call per character; the one-werewolf choice made while judging (2026-12-17)

**Status:** Accepted. Every eval number in this entry predates D60 and is rough reference only.

D6 judged in three places with three different briefings. Inside its turn an NPC saw what it knew with its
sources, its claims with the speaker's trust, and its whole chronicle view. Everyone who perceived something
but got no turn was judged in one batched call: all of them in one context, each shown only a name, a
temperament, its judgment table, its attitudes, four lines of memory and its claims, and told to judge "from
your knowledge" without being given any. Then, if a belief left a character with two accusations against
different people, a third call (the "choice") asked which to keep, after the contradiction was already in the
state. Reading the rendered prompts showed the costs:

- **A leak channel.** The batch put the Woodcutter's temperament ("quick to turn suspicion onto someone else")
  in the same context as the Innkeeper's verdicts. One character's secrets could shape another's judgment, and
  no check could see it.
- **The same claim, judged on different information.** A bystander doubted what it would have believed in its
  own turn, because the witness prompt left out what it knew and everything before the last four lines.
- **The accused judged a claim about itself.** `believe` already refused the belief ("about themselves"), but
  `add_claim` still made the claim, so the Woodcutter was asked for a verdict on "the Woodcutter is the beast".
- **A repair after the fact.** The choice call saw two accusations and none of the knowledge behind either.
- **Duplicate memory.** A deed aimed at a witness reached it twice: once from `rnd.witnesses`, once from the
  chronicle. And the manner ("violent") existed only in the first, so the NPC turn never saw it.
- **A label that contradicted the words.** "Evidence given: none: just the accusation" sat next to a line in
  which the player named the bleeding hand: she does not hold that fact, so it was rightly not credited, but
  the label read as if nothing was said.

Scenarios:
- She tells the Hunter "the Woodcutter is the beast". The Innkeeper overhears and takes no turn. In her own
  witness call she sees what she knows, her attitude to the girl, her memory of the night, and this claim. She
  never sees the Woodcutter's card. The Woodcutter, the one accused, gets no claim to judge; his reaction turn
  answers it.
- The Hunter already believes the Chef is the beast, on the girl's word. The Innkeeper tells him it is the
  Woodcutter. His claim row says "conflicts with: you believe the Chef is the werewolf, because Red Riding
  Hood said it (you are cooperative toward them)". If he believes it, the Chef accusation is dropped. If he
  had found the fur himself, the hearsay would be doubted instead.
- Five people perceive a fight and none acts: four witness calls run at once, apart from the four NPC turns.
  The fifth character's claims wait for its next call, and the log says so.

Choice:
1. **One judgment view** (`gm/social/prompts/judgment.py`, `JudgmentView`). Attitudes, feelings, what it knows
   with how it learned it, doubts, claims to judge, and this round's and earlier memory from its own chronicle
   view: one builder, used by `npc_user` and `witness_user`. The judging rules (`JUDGING_RULES`), the judgment
   table and the reply check (`problems`) are shared too, so a verdict rests on the same knowledge wherever it
   is made. A test keeps the two briefings' judgment lines identical.
2. **A witness call per character** (`r{n}:witness:{npc}`), in its own context, run in parallel like a wave of
   NPC turns. `witnesses_due` picks every living NPC that took no turn and has claims to judge or saw a deed
   aimed at it or done in anger; claims first, then the world's order. The calls have their own budget
   (`witness_calls_per_round`, default 4), apart from `npc_calls_per_round`, because a witness call is short
   and never acts; past the budget, claims stay pending for the character's next turn or call. The reply is
   checked and sent back once like a turn (`check_witness`). Witness v8.0, NPC v10.1.
3. **The one-werewolf choice is made while judging.** A claim that would replace a believed accusation carries
   "conflicts with" and why the old one is held; the shared rules say there is one werewolf. Believing the new
   one is the choice: `_one_werewolf` doubts the older belief, with one exception from D53's knowing versus
   being told: an accusation backed by the character's own evidence is not replaced by one that is not (the
   new one is doubted). The choice call, `ChoiceReply`, `choice_user`, `rnd.choices` and `resolve_choice` are
   gone, and the invariant no longer needs to allow a pending choice.
4. **No claim about the listener itself.** `add_claim` skips an accusation whose subject is the listener, logged
   as `claim_skipped` ("about themselves"). Everyone knows what they are; the accused answers in a reaction
   turn, not with a verdict.
5. **What was seen is read from the chronicle only.** `rnd.witnesses` is now a set saying who gets a witness
   call. A deed done in any manner but calmly says so in its chronicle line ("The Hunter grabs the Woodcutter
   (violent)."), so the turn, the witness call and the narrator all see it, from one source.
6. **An unbacked accusation reads "none you can check: only their word"**, which stays true next to the words
   the listener heard.
7. **A new eval, `agreement`** (`scripts/eval_inn.py --only agreement`): each judgment situation with claims is
   judged in a turn and in a witness call, and the verdicts are compared by fact. The turn is given the reason
   play gives ("Red Riding Hood spoke to them"), not the case's description.

First run (3 runs each): turn and witness agree on 23 of 27. Three of the four differences are one case
(`unsupported_accusation`: the Hunter on a bare accusation) where each path itself flips between runs, so the
gap is mostly sampling on a borderline case, not a difference in what the two paths know.

8. **The judgment eval gives the reason play would give.** The agreement run showed that `run_situation` passed
   each case's own description as the NPC's reason for acting ("the girl accuses the chef with nothing behind
   it"), which can carry the expected answer. `play_reason` now picks the reason from the same three sources
   as play: someone spoke to the NPC ("Red Riding Hood spoke to them"), it saw a deed ("saw: ..."), or an aim
   from the world's data came due (`aims_due`). The description stays for the report only, and a test keeps
   it out of the reason. Judgment still passes 13/13 (one run, `saves/evals/inn_20261217_1921.md`), so the
   earlier result did not depend on the leaked answer.

Replays of sessions recorded before D54 have `witness:batch` and `choice` keys that no longer exist; those
rounds replay with the witness default (no verdicts) and report the difference.

## D55. Product direction; the goblin world is archived (2026-12-18, CEO review; ruling C1 2026-12-19)

**Status:** Accepted. The archive landed in roadmap M1 (2026-12-19): the goblin engine is deleted; its graded code stays on `main`.

**Scenarios.**
1. Port the goblin world onto the inn's primitives (TODOS, D1's follow-up): a day of work so a world no one
   plays keeps running, while the inn's engine keeps changing under it.
2. Keep both engines: every shared change is checked twice, and "one engine, two worlds" stays half true.
3. Tag the code as `course-final-v5` and delete `gm/tool_engine/`: graders still find the hand-in, ~3k lines
   and the cross-engine confusion go, and the claim "one engine, many worlds" is proven later by a second
   inn-style world written only in data.

**Decision.** 3. The goal is a portfolio-grade system, then a thin playable web slice, and long term one engine
that hosts many worlds with authoring that is not cumbersome. Until the archive, the two worlds run on two
engines; core pieces in `gm/core` may still be updated for both. Replaces D1, and the goblin halves of D2 and
D29. The roadmap is kept with the project's working notes.

## D56. Lasting facts created in play (2026-12-18, roadmap M2 item 5)

**Status:** Proposed.

Closes D51's open question. To be decided in full, with scenarios, before it is built. The analysis so far,
moved here from TODOS.md:

- **What:** The state has three stores: physical state (positions, holders, fixture states, statuses), each
  character's mind (beliefs about the world file's fixed facts, claims, attitudes) and history (the chronicle,
  which an NPC sees only as a window: the last 2 rounds, older events only if "high", at most 12). Nothing
  holds a lasting fact *between* people that arises in play: a deal, a debt, a promise, a bribe. Such things
  live only in history and fade from an NPC's prompt after two rounds (seen: the Innkeeper forgetting that
  Red Riding Hood paid for her room). The world file's facts are fixed sentences, so play cannot create one.
- **A good design must:** keep lasting things out of a fading log; know who knows each fact from the event's
  witness stamps; hold each truth once, read by every view; let the world file declare them (no story code);
  keep prompts bounded; and point each fact back to the event that made it.
- **Proposed:** facts with slots in the world file (`"{actor} has paid {target} for the first room"`) and an
  `establish` effect that creates an instance in play, known to the deed's witnesses and shown in their WHAT
  YOU KNOW every round, reusing the belief machinery (stance, hearsay, guarded facts, leak checks). Statuses
  and items stay the physical truth the rules check; facts are what people know. Importance in world data
  then only tunes history. Needs a state format bump (old saves need `--new`); about the size of D45.
- **Rejected:** a longer window or "high" importance alone (postpones forgetting, grows prompts, no single
  answer); a model-written memory summary (unverifiable text in other agents' prompts, a leak path).
- **Meanwhile:** the room is a key she holds (D51 interim), so the deal is visible in the present state.


**Update (2026-12-19, Qing's direction).** Designed together with D57 in roadmap M2. Memory of events is
rebuilt from the chronicle, whose events already carry who witnessed them; knowledge of facts lives in each
character's data. The Innkeeper forgot the payment because of his view (the last 2 rounds plus "high" events),
not because storage lacked it, so no new store is needed. Proposed with it: lasting event kinds declared in
world data stay in every witness's view for the session; each belief points to the chronicle event that
taught it.
## D57. Saves and history (2026-12-18 eng review; direction 2026-12-19)

**Status:** Proposed. Roadmap M2, the foundation for the evals (see the update at the end).

**The problem.** A round writes `state.json` first and appends history second, without fsync: a crash in
between leaves the save ahead of its history, and replay then reports tampering that never happened. Every
event stores the whole state twice (~60 KB a round). And a save from an older format is refused, so every
engine change costs players their games.

**Decision so far.** History is written first (with fsync), then state; on open, a state one round behind its
history is restored from the last event, anything else is refused loudly (eng review 1A). Events store the
state after plus a hash of the state before (6A). Direction: the durable record becomes what happened (world
version, seed, inputs, model replies, dice); snapshots are checkpoints rebuilt by replay; old checkpoints are
upgraded by conversion functions instead of refused. One mechanism for saves, replays, bug reproduction and
eval replay cases. To be written in full, with scenarios, before it is built. Until then D44's refusal stands.

**Update (2026-12-19, replan).** This is now the foundation the eval system is built on, so it comes first
(roadmap M2, before the evals in M3). A moment is this world, this record, up to round N, rebuilt by today's
engine. Exact replay feeds the recorded replies back; a re-run rebuilds the moment and asks the model fresh; a
recorded reply today's engine refuses marks the moment stale. Every moment enters through one door: real play,
a scenario compiled into setup events (like D47's seed events), or a round cut from a session. How state is
stored is its own design discussion at the start of M2.

## D58. Model calls under load (2026-12-18, eng review 2A)

**Status:** Proposed.

Each NPC wave opens its own thread pool on top of the harness's global pool of 8, so two or three concurrent
web sessions starve it: calls wait past the timeout and NPCs fall silent with no error. Decision: wave jobs
run in one pool sized from config; the server admits a set number of rounds at once and tells the others
"busy"; timeouts and defaults are counted in traces and eval reports. An async harness waits in TODOS.md.

## D59. The public slice (2026-12-18, eng review 3A and issue 4; CEO review)

**Status:** Proposed.

One Docker container on Fly.io or Render with a persistent disk; a file lock per session folder; sessions
expire after 7 days; session ids are made by the server and must match `^[A-Za-z0-9_-]{16,}$`, so no id can
name a path. Model calls use server-held keys with a free daily allowance counted in rounds (one player
message costs several model calls), as competing products meter free play. Shared storage (DynamoDB first,
Postgres as the alternative) waits in TODOS.md.

## D60. The evaluation design (2026-12-19)

**Status:** Proposed. Built in roadmap M3, on D57's moments (see the update at the end).

Five parts kept apart: case (a situation in world words, the input, a rubric, tags), subject (role, prompt or
context strategy, model, settings), trial (one subject on one case, stored with everything), graders (infra,
code checks, a model judge, human review) and report (per aspect, with intervals and a run manifest). A
scenario builder turns world words into a state through the engine's own effects, and the prompt is built by
the same code play uses, so cases survive redesigns and test what agents are really fed. The judge comes from
another model family and counts only once calibrated against blind human labels. Replaces D35 for scoring.

**Update (2026-12-19, replan).** The storage half moves to D57: a case is a moment plus an input and a rubric,
and a trial is a re-run of the moment. The scenario builder above no longer edits state: a scenario in world
words compiles into setup events in the record, so scenarios, saves and replays share one mechanism. The n=5
baseline is taken in M3, on the new foundation; numbers from today's eval would be thrown away.

## D61. Latency budget (2026-12-18, eng review 7A)

**Status:** Proposed.

Measured on the sample run: 24.9 s per round at the median, 38.5 s at worst. Budget: first visible text within
3 s, full round under 12 s at the median. Roadmap M1 measures each phase; M2 is judged against the budget.
Replaces D8's 8 s target.

## D62. The round auditor: the judicator's first job (2026-12-19, ruling C5)

**Status:** Proposed.

D35's reaction judge was a test version of a later rule-enforcing or safety agent. As built it went unused:
`review_session.py` was never run, and its verdicts were not trusted.

**Scenarios.**
1. Qing plays in debug mode. After each round, the auditor reads that round's record and writes a short audit
   beside it; the next round does not wait for it. At the end she reads one summary of how the session went
   instead of digging through the live log.
2. An NPC leaks a guarded fact in a gesture in round 4. The audit flags the leak with the line, the round
   becomes a candidate replay case for the evals, and nothing in the game changed.
3. The interpreter needed a retry three rounds running. The summary says so, with the problem each time.

**Decision.** In debug or audit mode, one auditor call per round reviews the round from outside: whether each
agent did its job accurately, its use of commands and JSON (retries, defaults), leaks, and whether the story
still makes sense; a session summary at the end. Not every criterion is required at first. It never changes
state or what the player sees, and runs off the game's path. Its criteria are defined once and shared with
D60's graders; its model comes from D60's judge pool, never the model it audits. Later it may grow into an
on-path rule enforcer or safety guard: that will be its own decision. Replaces D35.

## D63. One engine, split by concern: core, agents, engine, front ends (2026-12-19, roadmap M1)

**Status:** Accepted.

With the goblin engine gone (D55), `gm/social` held five concerns in one flat folder (rules, prompts, the session
loop, terminal output, eval tooling), the world schema imported the terminal's palette, and two prompts imported
the terminal's screens. The long-term aim is one engine that hosts many games, played in a terminal today and a
browser later.

**Scenarios.**
1. A web front end arrives (M6). With output code inside the engine, the browser would get text formatted for a
   terminal, or the engine would grow a second display path. With a front-end layer, the web is a second front
   end on the same session and events, and the engine never knows which one is listening.
2. A second model, or a per-role model, is tried (F11, M3). With model choice spread over config, the client and
   role names, each experiment edits three places; with an agents layer, a role's model is one setting, and
   token use is counted in one place.
3. A second game arrives (M7). One engine per game (`engines/social`, `engines/x`) would duplicate every
   mechanic; one engine composed from mechanic modules, each with strategies a world chooses, makes the game
   data.

**Decision.** Four packages, dependencies pointing inward, enforced by `tests/test_layers.py`:

    gm/frontends  how the player sees and types (cli/ today, web/ later); imports anything
    gm/engine     the one engine: models/ (world file, state, replies), rules/ (pure), prompts/, session/, evals/
    gm/agents     the model gateway: client and harness; knows no game
    gm/core       dice, geometry, schema base, config, live log, storage; knows no game and no model

Inside the engine, session and evals may import prompts, prompts may import rules, and rules import only models.
A modular monolith, not services: a round's order is a rule (exact replay depends on it), model time dominates
latency, and sessions, not rounds, are what scale out. The boundaries above are where a service could split later
(the model gateway first). Replaces D29.

**Direction (designed in M2 with the state, D57).** The engine becomes a composition of mechanic modules (space,
perception, speech, minds, items, scheduling), each owning its slice of the state and offering strategies a
world selects by name and version; the record stores the composition, so an old session replays with the
strategies it was played with.

## D64. All of a message happens, or none of it (2026-12-27, roadmap M1b)

**Status:** Accepted.

**Scenarios** (the playtest of 2026-12-27).
1. She types "fetch the knife, go out, stab the innkeeper". No rule allows the stabbing. Before, the attempt still
   counted: a round passed, people reacted, and nothing she asked for was done.
2. She walks to the hall and speaks to three people who are in the kitchen with her. The walk happened, the words
   did not, and the round was gone.
3. A plea and a deed: "Help me!" and she ties him down. The words must be said before the deed is judged, because
   they may change who will help.

**Decision.** `refusal(rnd, reading)` carries the whole message out with the turn's own `player_action`, on a scratch
copy. The first refused part refuses it all: no state change, nothing in the chronicle, no round, no character or
narrator call. A line that one of its named listeners cannot hear counts as refused. An accepted message then runs
once for real. The engine names no world, command or person, so every world gets the rule.

- **A second checker was rejected**: it would drift from what the turn does. **Rolling back was rejected**: the live
  log prints as the turn runs, so she would read events that never happened.
- **Dice.** Persuasion is left out of the rehearsal; any other roll there raises. A roll that fails in the turn is
  "possible, but it did not work": time passes and it is rolled once. Limit: a world where a landed persuasion makes
  a later deed in the same message legal would see that deed refused, and one where it makes the deed illegal would
  play the words and then refuse the deed. None does either today; M2's requests must settle it.
- **The reason is in her terms.** The verdict in the log is exact. A failed requirement says which people and things it
  is a fact about (`about`), and she is told it only if she can see them all from where she really stands; otherwise,
  that she cannot see them. A reason about herself is always told. A place the engine chose to walk her to is not
  named. `within_reach` now follows D53 as well: where a thing lies is said only when it is in plain view.
- **A line to no one in particular** goes to whoever she is talking with; it is refused only when none of them can hear.
- **Contradictions go back once.** A reading refused with its walk and allowed without it contradicts itself
  (generalises D41's reach check).
- **Refused messages are kept apart.** Only the latest is kept, in `state.last_refused`: the interpreter reads a
  rephrasing against it, and an accepted message clears it. `state.recent` holds what really happened. A question
  back ("to whom?") waits in the same slot. A replay now compares `recent` too.

**What it costs.** Threats must be spoken to count, so the Wrongful Ghost ending comes in round 7 at the earliest seen,
not round 4. In the inn (world version 6) the rope lies in plain sight by the stairs and is taken there, with no key:
handing it over on arrival made "go up and take the rope" impossible as one message.

## D65. An NPC's reply is checked again just before it applies (2026-12-27, roadmap M1b)

**Status:** Accepted.

Replies of one wave are written in parallel and applied one by one, so a reply can be stale by the time it applies.
Two of the 16 NPC turns in the playtest of 2026-12-27 were.

**Scenarios.**
1. The Woodcutter answers the Hunter and the Innkeeper; the Innkeeper has just walked out. The whole line was
   refused, so the Hunter, standing there, heard nothing.
2. Someone hands over an item and says "Here, take it"; she has stepped away. The deed was refused and the words were
   still heard, so she thought she had it.

**Decision.** In `apply_npc_turn`, words go to the named people still in the room; with no one left they go unsaid. A
refused deed takes its words and its gesture with it. Verdicts on what the character heard stand, since it did hear it.
What came of the turn is in its next briefing (LAST TURN).

- **All or nothing, as for the player (D64), was rejected**: she can type again, a character has lost its turn.
- **A second model call was rejected** for now: it runs after the others, so the round gets longer. Reconsider when
  evals show the need.
