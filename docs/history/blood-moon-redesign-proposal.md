# Blood Moon Inn: conversations, truth, narration and pacing (proposal)

> **Historical record:** the proposal that became D43 to D45 (the chronicle and hearing). Kept as written. The current documents are in
> [docs/README.md](../README.md), and every decision since is in [decisions.md](../decisions.md).

2026-12-16. Follows [blood-moon-evaluation.md](blood-moon-evaluation.md). Nothing here is built yet. Numbers come
from the same 10 sessions (50 rounds, 151 NPC turns, 135 NPC lines).

## 1. Conversations: too many people, everyone talks

### What the code does now

`conversations.join` merges groups. Talking to anyone in a conversation pulls the speaker, and everyone
the speaker names, into one group, and every member hears every line. A group breaks up only after
`conversation_idle_rounds` with no talk. So groups snowball. The average group has 3.7 people, and 21 of
47 groups seen held four.

Who gets a turn is a separate question, and three things fill the queue:

| Source | Turns | Why it fires so often |
| --- | --- | --- |
| addressed | 90 | NPCs name several people (58 of 135 lines name two or more), and every person named gets a turn to answer |
| aim | 30 | The woodcutter's aims cover rounds 1 to 10 with no condition, so he is due every round |
| reaction | 23 | Attitude changes and accusations |

The budget of 4 calls a round is a ceiling, but nothing makes a turn optional. Every NPC that gets a turn
speaks, because the reply format expects words. That is why 3 or 4 people speak in 32 of 50 rounds.

### Is "every conversation private, groups only by shouting" sound?

Half of it is. The sound half is that the people addressed get a turn and nobody else does. The unsound half
is that nobody else hears. The hall is a 14 by 8 room. If normal speech can't be overheard, three things go:
- the hunter's warning that "frightened people make noise",
- panic spreading through the room,
- the player's chance to eavesdrop.

All three are core to the story. The real fault is that two different things are tied together: **who is
being talked to** (and owes a reply) and **who can hear** (and remembers it).

### Proposal: separate engagement from hearing

**Hearing follows space and volume.** Each line has a volume, chosen by the speaker:

| Volume | Heard word for word by | Others in the room |
| --- | --- | --- |
| whisper | the people addressed, who must be next to the speaker | watchful people see that a whisper happens |
| talk (default) | the people addressed, and anyone within a few tiles | see that the two are talking |
| shout | everyone in the room and the next rooms | hear it |

Overhearing gives a memory and a claim to judge, but no turn. Volume is a fact of the line, so the engine
decides who hears; the model only chooses how loudly to speak.

**A conversation is an engagement, not a hearing group.** It is the set of people who addressed each
other recently, and it does not merge with groups nearby. Talking to someone forms one, and turning away
ends it. This is the user's "NPCs can start a separate conversation": an NPC with an aim walks to someone
and whispers. The player sees "the woodcutter leans close and murmurs to the chef". That is a clue, and it
is the kind of side plot the inn is missing.

**A turn is a reason, and silence is an answer.**
- An addressed NPC answers the speaker who addressed it, once a round, not every person named.
- Aims get a trigger (`when`) and a cooldown instead of a window, so an aim fires when the situation calls
  for it, not every round.
- A reply may have no words: a look, a move, or nothing. The prompt says so as an option, not an order.
- Turns past the budget are dropped by priority, and the drop is logged as now.

**Why this is better in the long run.**
- One rule (distance + volume) replaces the merge logic and the "speaks quietly" special case.
- Privacy becomes a gameplay choice for both sides: the innkeeper can refuse to talk while the woodcutter
  is near (see section 4).
- It scales to bigger maps and more characters, because hearing is local.

## 2. The screen and the engine disagree

### Causes

1. **A refused NPC deed comes back as a retry message, and the model keeps the intent.** The innkeeper's
   `give rope` was refused with "you cannot give: the innkeeper is not holding the rope". His second reply
   made the same handover in words and gesture: "hauls the coil of hay-rope out where the girl can reach
   it". The message says what failed, but not what is true: the rope is by the stairs. And nothing checks
   the gesture.
2. **Gestures and words are unchecked deeds.** The engine checks `command`, but "presses the rope into her
   hands" in a gesture is an action too.
3. **The narrator is never told what failed.** It gets `PLAYER SAID` (her raw words) and what she perceived.
   A refused or declined deed leaves no entry. Given "I kick the rifle away" and nothing else, the model
   assumes the kick happened.
4. **The interpreter can quietly drop a deed.** "I grab the rope off the counter and tie the woodcutter" was
   read as a walk to the counter with no command. The tie was never tried, so nothing was refused and the
   player was told nothing.

### Proposal: one rule — intent is kept, the engine judges, everyone is told

- **The interpreter keeps the intended deed**, even when it looks impossible, and the engine refuses it.
  A refusal is information the player should get. It is not the interpreter's job to pre-filter.
- **A refusal is answered in the fiction.** When an NPC's deed is refused, its retry says what is true from
  its own view: "You reach under the counter: no rope. The only rope you know of hangs by the stairs."
  The NPC then picks a new plan: fetch it, say so honestly, or do something else. The user asked that the
  agent be told so it can reply; this is that, framed as what the character finds, not a rule.
- **Words and gestures are checked against the state** by the same check that guards the deeds. The first
  version is narrow and deterministic: an item named as being handed over, taken out or held by someone who
  doesn't hold it, or by a fixture that doesn't hold it, sends the reply back once. No model is needed.
- **The narrator gets outcomes, not wishes** (section 3).

## 3. The flinch never reached the screen

### Is it missing context, or messy logs?

Missing context, specifically. The narrator never reads the logs. It reads a curated list:
`rnd.perceived` (the `describe` texts of deeds) plus engine notices. The silver test is a world rule. Its
effects (`reveal`, `set_status exposed`) produce beliefs, and no perceivable text. So in round 6 the narrator
was given her walk, her use of the fork, and three lines. The flinch was not in its input at all. Everyone
in the room came to believe he flinched; nobody saw it.

Three more things keep the narrator from chaining the round:
- **Order is lost.** Perceptions, lines and notices arrive as three separate lists, and the dialogue is
  printed after the narration. So the woodcutter pleaded after he was shot.
- **It was shrunk on purpose.** D25 and D34 limit it to one to three sentences, forbid it to retell lines or
  gestures, and print dialogue apart. That stopped leaks and paraphrase, and also left it nothing to weave.
- **Rule outcomes have no look.** Commands have `describe`; rules don't. A world author can add a rule that
  changes the world invisibly, and nothing warns them.

### Proposal: the engine writes the round's beats; the narrator weaves them

- **Beats.** The engine records the round, in order, as seen by one viewer: each deed with its outcome (done
  or refused, with a reason in plain words), each move, transfer, reveal and status change she could see, and
  each line as a slot (`{L3}`).
- **Rules say how they look.** A rule effect that a witness would see carries its text, in data. For example,
  `silver_test` would say "{target} jerks his hand from the silver as if it burned". This is the same idea as
  `rules.statuses` (D42). The world loader fails loudly on a `reveal` to witnesses with no look.
- **The narrator weaves beats and slots into one passage**, in order. The engine fills each `{L…}` with the
  line word for word, so dialogue keeps its place in time and can't be paraphrased. The narrator writes the
  joins: movement, mood, what she sees. Refused beats are told as attempts that fail.
- **The check**: every beat appears, every slot appears once, and nothing refused is told as done. A failing
  narration goes back once, then falls to an engine rendering of the beats.

This brings back what the user expects of a narrator, chaining the round into one story, while the engine
keeps owning every outcome.

## 4. Why the mystery is solved by round 3

It is not a leak. The engine did what the data says, and the data makes the solution cheap.

1. **One purchase crosses two attitude bands.** The innkeeper starts at 40 toward her, on the edge of
   suspicious. `pays_for_lodging` is -40, so supper alone takes him to 0: cooperative, skipping trustful.
2. **Both secrets sit behind the same gate.** `f_left_hand_bleeds` and `f_innkeeper_paid_off` both need
   cooperative. One step opens both.
3. **The card directs the confession.** His cooperative behaviour reads "You whisper what you saw tonight and
   who paid you to forget it." That is an instruction, not a disposition, and it goes against the
   suggestive-not-directing rule.
4. **Supper counts as outbidding the bribe.** His secret says he keeps the bargain "for as long as nobody
   pays you better". Buying stew is not paying him better, but the score treats it the same.
5. **His "whisper" is heard by the whole group,** including the hunter and the woodcutter (section 1).
6. **Two facts make everyone certain.** `clue_chain` turns the bleeding hand plus the hunter's shot into
   `a_woodcutter_is_werewolf`, and the player's objective switches to "You are sure the woodcutter is the
   beast." The engine draws the conclusion for her, and for the hunter, who raised his rifle in round 3.
7. **The red herrings clear themselves.** The chef explains his red hands in his own next line ("butchering
   meat for tonight's stew"). Nobody has to check.

### Proposal: make each clue cost something (all data, plus section 1)

- **Layer the guards.** The bleeding hand at trustful; the bribe only at cooperative, and only when the
  woodcutter can't hear (a condition on the guard, possible once hearing is spatial).
- **Price the moves.** Supper is business (-15 or -20). Outbidding the bribe is an explicit act: giving him
  the purse as a bribe, as his secret describes.
- **Rewrite the behaviour lines as dispositions**, for example "loose-tongued with people who've paid him
  well, as long as the wrong ears aren't near".
- **Suspicion before certainty.** `clue_chain` gives "suspects", a weaker belief. Only the silver test, or a
  third independent clue, makes anyone sure. The objective text follows the belief strength.
- **Herrings need checking.** The chef's red hands are cleared by looking (the beet juice in the kitchen),
  not by his word. His word is a claim like any other.

## Order of work

| Step | What | Depends on | Size |
| --- | --- | --- | --- |
| A | Beats + rule looks + the narrator weaves with line slots (sections 2 and 3) | none | medium |
| B | Refusals answered in fiction; words and gestures checked; interpreter keeps intent | A's beats | medium |
| C | Hearing by space and volume; engagement; turns as reasons, silence allowed | none | large |
| D | Pacing in data: layered guards, prices, dispositions, suspicion vs certainty, herrings | C for the guard condition | small to medium |

A and B fix what the player sees and are the most certain gains. C is the structural change, and D tunes
the mystery on top of it. After each step: the free-play run (evaluation item 8) and the existing evals, with
decisions logged in blood-moon-decisions.md.
