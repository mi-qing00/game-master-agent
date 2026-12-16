# Blood Moon Inn: decisions the brief does not settle

Each entry: the question, two or three short player scenarios, the choice and why. Entries marked
**Ask Qing** change what the player experiences and need her yes before the docs pass.

---

## D1. How deep is the goblin world's re-expression as commands? (C1)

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

Scenarios
- A. Extend v5's `World` with characters, facts, rules: the goblin models (MonsterDef, GateDef, the
  merchant's `sells`) and the inn's handles collide in one union; every v5 validator grows branches.
- B. A second schema, `SocialWorld` (`format: "social"`), with its own state, loaded by format.
  `load_any_world` picks the model from the file. v5 files and saves are untouched.

Choice: **B**. Clean boundary; the v5 schema tests stay as they are, and `schemas/` gains
`social_world.schema.json` and `social_state.schema.json`.

## D3. How does the player run the silver test? (Rules: silver_test)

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

Scenarios
- A. Any: the hunter knows `f_shot_left_arm` first-hand; the woodcutter says "I cut my hand on my axe"
  (`l_axe_cut`). With "any", the hunter instantly calls it a lie with no evidence that the
  woodcutter's hand is even hurt. Feels like the engine cheating.
- B. All: the lie is exposed only once the hunter also believes `f_left_hand_bleeds` (the
  innkeeper's secret, which the player must earn). The player connects the two and the trap snaps.

Choice: **all** (a conjunction). Single-fact lists behave the same either way.

## D5. Does an accusation's own speaker count as hearsay support? (C2 evidence strength)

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

Scenarios
- A. Turn 7, the player talks to the hunter. If being addressed cancels his schedule, he never limps
  to the kitchen and the woodcutter's best window never opens whenever the player chats with him.
- B. He answers her and limps off in the same round ("Later, girl. This leg won't wait.") — the
  same move-plus-one-command shape the player has.
- C. She gives him the wine on turn 7: `unless received(blackberry_wine)` stops the schedule.

Choice: a scheduled **move** runs as the NPC's movement even when it also answers; a scheduled
non-move command takes its one action and is skipped if it already acted.

## D8. Interpreter: one call per message, or v5's multi-call planner loop? (C1, C5)

Scenarios
- A. v5 loop: up to 3 calls (plan, call, done) per message: 3 to 6 s before any NPC speaks.
- B. One call returns `{move, command, facts, persuade, manner}`; "walk to the hunter and tell
  him..." is move + talk in one reply. The engine checks both.

Choice: **B**, one interpreter call. It matches "one move plus one command" and the 8 s target.

## D9. What does an NPC reply look like? (C4, C7)

Choice (no player-visible alternative worth simulating): the same shape as the player's reading,
`{move?, command?, words?, facts[], persuade, manner, beliefs{claim: believe|doubt}, judgments[]}`,
every name from closed lists in its briefing. A `talk` without words is refused; words without a
command become `talk` to whoever addressed it.

## D10. Who gets a reaction turn when the woodcutter climbs? (C3, rules)

Scenarios
- A. The woodcutter starts climbing on turn 8 while the player and the hunter stand in the hall.
  The hunter gets a reaction turn (watchful, `go_upstairs` is alarming on his card) and decides:
  detain at gunpoint, question, or shoot if a standoff is up. The player has her next message.
- B. The hunter is in the kitchen (turn 7 schedule): nobody watchful sees it except the player; she
  has one message to shout or act.

Choice: as the brief, with `climbing` lasting until the end of the next round, so the player always
gets exactly one message to respond.

## D11. Persuasion roll display

Choice: a notice `Persuasion: d20 14 + 1 vs 15 (suspicious) — fails`. The player sees the label and
difficulty because it is her own roll (the brief's "show the roll"); NPC scores never appear.
**Ask Qing**: the difficulty number shows the listener's attitude band. Principle 2 is about models
seeing numbers, not the player, but it does reveal "suspicious" to the player. Alternative: show
only the roll and the word ("hard"). Current build shows the label word only, no number.

## D12. Does a fully refused message use up a round?

Scenarios
- A. Player: "give the woodcutter the silver" while she does not hold it. Refused. If the round passes,
  the NPCs act, the moon climbs, and a typo costs her a tenth of the night.
- B. The refusal is shown ("Not done: Red Riding Hood is not holding the silver cutlery."), nothing
  else happens, and she types again. Same as v5.

Choice: **B**. A message whose every command was refused passes no time (state unchanged, notices kept).
A declined *violent* attempt does pass time: something happened in the room and witnesses react (C2).

## D13. Who gets a reply turn when someone speaks in a group conversation? (C3, C4)

Scenarios (smoke run, round 1)
- A. Brief literally: every participant is queued. The woodcutter murmurs in a four-person conversation;
  the hunter, innkeeper and player are all "addressed"; the hunter answers, which addresses the
  woodcutter and innkeeper again, both already acted, both carried to round 2. Every round starts with
  three carried replies to small talk, and the chef's and innkeeper's routines never get a call.
- B. The player's words call on every participant (she drives the game, and everyone in the circle may
  want to react). An NPC's words call on the people it **named** in `to`; other participants still hear
  them (claims, detectors, persuasion all apply) and react on their next turn.

Choice: **B**. Information still flows to everyone in the conversation; only reply turns are limited.

## D14. Does the hunter draw a conclusion from the silver test himself?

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

Scenarios
- A. The woodcutter tells the hunter "the chef stares up the stairs with bloody hands" and "the chef is
  the wolf"; the player brings the chef, who explains the beet juice (`f_chef_cooking_blood`). The lie
  is exposed and its +30 undone, but if the accusation stood on the woodcutter's word alone it would
  re-apply +30 at once: the hunter still eyes the chef after the frame-up collapsed.
- B. Accusations that rest only on the exposed liar's word (no other speaker, nothing first-hand) are
  doubted with the lie.

Choice: **B**. Exposing a liar pays off fully, which is the moment the player works for.

## D16. Does turning to someone new keep you in your old conversation?

Scenarios (found by the scripted climbing run)
- A. Round 1 the player pays the innkeeper and they talk. Round 2 she walks across the hall to whisper
  to the hunter about the bleeding hand. If her old conversation absorbs the new one, the innkeeper
  "hears" every word and is queued to reply to a conversation he is not in.
- B. Speaking only to people outside your current conversation walks you out of it first (the brief's
  "an NPC may walk away"); the old group carries on without you.

Choice: **B**. Addressing someone already in your conversation, or a shout, keeps everyone together.

## D17. May the hunter tell anyone what he knows? (found in the first real-model run)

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

Scenarios
- A. The interpreter returns give without a move; the engine refuses `target_not_adjacent`; the round does
  not pass (D12) and the player retypes "walk to him and give it". Feels like the game is being pedantic.
- B. v5 had a mechanical "fix" for exactly this refusal: walk up to the target. With one interpreter call,
  the engine applies it itself when the reading has no move: move to the target, then the command. Still
  one move plus one command, and the log shows the fix.

Choice: **B**, only for `target_not_adjacent` with a single target.

## D19. A guarded fact the NPC cannot say yet is kept out of its words, not only out of its facts list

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
