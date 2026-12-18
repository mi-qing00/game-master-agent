
## Round 1 - "I walk to the innkeeper and pay him for a room for the night. "And thank you for the fire.""
time passed: True; total 16241 ms

### Model calls
- **planner / player** (read message, interpreter-13): ok, 1 attempt(s), 2384 ms, tokens 2461/104
  ```
  {"kind": "act", "intent": "rent a room from the Innkeeper", "move": "innkeeper", "command": "rent_room", "params": {"target": "innkeeper"}, "lines": [{"to": ["innkeeper"], "basis": "named", "volume": "talk", "words": "And thank you for the fire.", "facts": [], "persuade": false, "manner": "friendly"}], "manner": "calm"}
  ```
- **npc / innkeeper** (addressed: Red Riding Hood spoke to them, npc-9.0): ok, 1 attempt(s), 4519 ms, tokens 2104/130
  ```
  {"move": null, "command": null, "params": {}, "words": "A paying guest, and a polite one! First room on the left, warm blankets and no drafts. And mind you keep that wine to your room, girl—spills come out of the deposit, coin or no coin.", "volume": "talk", "gesture": "Pockets the coins with a smile and wipes the same mug", "facts": [], "persuade": false, "manner": "friendly", "beliefs": {}, "judgments": []}
  ```
- **npc / woodcutter** (aim: You are starving, and the wound under your cloak will not stop aching., npc-9.0): ok, 1 attempt(s), 5007 ms, tokens 2051/178
  ```
  {"move": "fireplace", "command": "talk", "params": {"to": ["innkeeper"]}, "words": "I-I'm sorry to trouble you... could a cold traveller have a little stew? I cut my hand on my own axe out there, and the snow... I-I'll pay what I can.", "volume": "talk", "gesture": "hunches by the fire, keeping the left arm tucked under the cloak", "facts": [{"id": "l_axe_cut", "quote": "I cut my hand on my own axe out there"}], "persuade": true, "manner": "evasive", "beliefs": {}, "judgments": []}
  ```
- **npc / hunter** (witness judgments, witness-7.0): ok, 1 attempt(s), 3467 ms, tokens 502/102
  ```
  {"judgments": {"hunter": [{"category": "obstructs_investigation", "toward": "woodcutter"}]}, "beliefs": {"hunter": {"c1": "doubt"}}}
  ```
- **narrator / narrator** (narrate round, narrator-9.1): ok, 1 attempt(s), 5368 ms, tokens 1182/191
  ```
  You step across the hall to the counter, where the Innkeeper is wiping his eternal mug, and set your coins down.
  
  {L1}
  
  He looks up at that, and something almost like warmth crosses his weathered face as the coin purse passes from your hand into his.
  
  The coins disappear into his apron pocket, and he points his mug toward the stairs a few steps to your right.
  
  {L2}
  
  His eyes flick briefly to the bottle you carry, then back to you, and he returns to scrubbing the mug that was already clean.
  
  Before you can turn away, a voice drifts from the fireplace, soft and halting. The hooded Woodcutter is hunched there, one big hand wrapped around his axe, the other cradled against his chest.
  
  {L3}
  
  The firelight catches the dark stain on his wrapped palm. The Innkeeper's gaze slides over to him, unhurried.
  ```

### Engine
    interpreter: act move=innkeeper command=rent_room {"target": "innkeeper"} facts=[] persuade=False manner=calm
    player move {"to": "innkeeper"}: ok move is possible.
      chronicle #1 did: Red Riding Hood walks over to the Innkeeper  [player, hunter, innkeeper]
      perceived by player, hunter, innkeeper
      chronicle #2 said: Red Riding Hood said to the Innkeeper: "And thank you for the fire."  [player, hunter (partly), innkeeper, woodcutter]
    player talk {"to": ["innkeeper"], "words": "And thank you for the fire.", "volume": "talk"}: ok talk is possible.
      perceived by player, innkeeper, woodcutter
      chronicle #3 did: Red Riding Hood pays the Innkeeper for a room  [player, innkeeper, hunter]
      effect {"op": "transfer_item", "item": "coin_purse", "frm": "player", "to": "innkeeper"}
      chronicle #4 notice: The coin purse passes from Red Riding Hood to the Innkeeper.  [player, innkeeper]
      effect {"op": "set_status", "who": "player", "status": "room_upstairs", "until": null}
      chronicle #5 notice: the Innkeeper pockets the coins and points up the stairs: the first room on the left is Red Riding H  [player, hunter, innkeeper, woodcutter]
    player rent_room {"target": "innkeeper"}: ok rent_room is possible.
      perceived by player, innkeeper, hunter
      appraisal innkeeper -> player: pays_for_lodging (event) -20 = trustful  ** suspicious -> trustful **
    queue: {"wave": ["innkeeper (addressed)", "woodcutter (aim)"]}
      chronicle #6 said: the Innkeeper said to Red Riding Hood: "A paying guest, and a polite one! First room on the left, wa  [innkeeper, player, hunter (partly), woodcutter]
    innkeeper talk {"to": ["player"], "words": "A paying guest, and a polite one! First room on the left, warm blankets and no drafts. And : ok talk is possible.
      perceived by innkeeper, player, woodcutter
    gesture: {"npc": "innkeeper", "gesture": "Pockets the coins with a smile and wipes the same mug"}
    woodcutter move {"to": "fireplace"}: ok move is possible.
      chronicle #7 said: the Woodcutter said to the Innkeeper: "I-I'm sorry to trouble you... could a cold traveller have a l  [woodcutter, player, hunter, innkeeper]
      persuasion woodcutter -> innkeeper: d20 11 +2 vs 10 (trustful): success
      journal: you heard from woodcutter: l_axe_cut
      claim c1: woodcutter -> hunter: l_axe_cut
      claim c2: woodcutter -> innkeeper: l_axe_cut
    woodcutter talk {"to": ["innkeeper"], "words": "I-I'm sorry to trouble you... could a cold traveller have a little stew? I cut my hand o: ok talk is possible.
      perceived by woodcutter, player, hunter, innkeeper
    gesture: {"npc": "woodcutter", "gesture": "hunches by the fire, keeping the left arm tucked under the cloak"}
      belief hunter: doubt l_axe_cut (judgment, from -)
      appraisal hunter -> woodcutter: obstructs_investigation (judgment) +25 = suspicious
    queue_done: {"acted": ["innkeeper", "woodcutter"], "dropped": [{"npc": "innkeeper", "why": "addressed", "reason": "already acted"}], "calls": 3}

### Notices
- (none)

### Narration (model)

You step across the hall to the counter, where the Innkeeper is wiping his eternal mug, and set your coins down.
You (to the Innkeeper): "And thank you for the fire."
He looks up at that, and something almost like warmth crosses his weathered face as the coin purse passes from your hand into his. The coins disappear into his apron pocket, and he points his mug toward the stairs a few steps to your right.
The Innkeeper (to you): "A paying guest, and a polite one! First room on the left, warm blankets and no drafts. And mind you keep that wine to your room, girl—spills come out of the deposit, coin or no coin." [pockets the coins with a smile and wipes the same mug]
His eyes flick briefly to the bottle you carry, then back to you, and he returns to scrubbing the mug that was already clean. Before you can turn away, a voice drifts from the fireplace, soft and halting. The hooded Woodcutter is hunched there, one big hand wrapped around his axe, the other cradled against his chest.
The Woodcutter (to the Innkeeper): "I-I'm sorry to trouble you... could a cold traveller have a little stew? I cut my hand on my own axe out there, and the snow... I-I'll pay what I can." [hunches by the fire, keeping the left arm tucked under the cloak]
The firelight catches the dark stain on his wrapped palm. The Innkeeper's gaze slides over to him, unhurried.


## Round 2 - "I lean over the counter and whisper to the innkeeper: "What did you see when the woodcutter came in? You can tell me.""
time passed: True; total 10814 ms

### Model calls
- **planner / player** (read message, interpreter-13): ok, 1 attempt(s), 3132 ms, tokens 2739/106
  ```
  {"kind":"act","intent":"ask the Innkeeper what he saw","move":null,"command":null,"params":{},"lines":[{"to":["innkeeper"],"basis":"named","volume":"whisper","words":"What did you see when the woodcutter came in? You can tell me.","facts":[],"persuade":false,"manner":"friendly"}],"manner":"calm"}
  ```
- **npc / innkeeper** (addressed: Red Riding Hood spoke to them, npc-9.0): ok, 1 attempt(s), 5169 ms, tokens 2303/219
  ```
  {"move": null, "command": null, "params": {}, "words": "Quiet now, girl, and only because you've paid your coin proper: his left hand was dripping blood when he came through my door, and I never saw any axe do it. An axe cuts the palm, not like that.", "volume": "whisper", "gesture": "leans close, still wiping the mug", "facts": [{"id": "f_left_hand_bleeds", "quote": "his left hand was dripping blood when he came through my door"}], "persuade": true, "manner": "evasive", "beliefs": {"c2": "doubt"}, "judgments": []}
  ```
- **narrator / narrator** (narrate round, narrator-9.1): ok, 1 attempt(s), 2498 ms, tokens 1056/141
  ```
  You lean over the scarred oak counter, the lamplight low between you and the Innkeeper's apron.
  
  {L1}
  
  He pauses a moment, still wiping the same mug, then bends close under the flickering lamp.
  
  {L2}
  
  His eyes flick once toward the fireplace, where the Woodcutter sits hunched in his heavy cloak, hood low, that hand-axe resting across his knees. The blood moon clears the treetops outside, and its light seeps red through the frost-laced window. By the front door, the Hunter shifts his rifle in the crook of his arm and watches the fire, one eye and one patch catching the glow.
  ```

### Engine
    interpreter: act move=None command=None {} facts=[] persuade=False manner=calm
      chronicle #8 said: Red Riding Hood whispered to the Innkeeper: "What did you see when the woodcutter came in? You can t  [player, hunter (partly), innkeeper]
    player talk {"to": ["innkeeper"], "words": "What did you see when the woodcutter came in? You can tell me.", "volume": "whisper"}: ok talk is possible.
      perceived by player, innkeeper
    queue: {"wave": ["innkeeper (addressed)"]}
      belief innkeeper: doubt l_axe_cut (judgment, from -)
      chronicle #9 said: the Innkeeper whispered to Red Riding Hood: "Quiet now, girl, and only because you've paid your coin  [innkeeper, player, hunter (partly)]
      journal: you heard from innkeeper: f_left_hand_bleeds
    innkeeper talk {"to": ["player"], "words": "Quiet now, girl, and only because you've paid your coin proper: his left hand was dripping : ok talk is possible.
      perceived by innkeeper, player
    gesture: {"npc": "innkeeper", "gesture": "leans close, still wiping the mug"}
    queue_done: {"acted": ["innkeeper"], "dropped": [], "calls": 1}

### Notices
- (none)

### Narration (model)

You lean over the scarred oak counter, the lamplight low between you and the Innkeeper's apron.
You (to the Innkeeper): "What did you see when the woodcutter came in? You can tell me."
He pauses a moment, still wiping the same mug, then bends close under the flickering lamp.
The Innkeeper (to you): "Quiet now, girl, and only because you've paid your coin proper: his left hand was dripping blood when he came through my door, and I never saw any axe do it. An axe cuts the palm, not like that." [leans close, still wiping the mug]
His eyes flick once toward the fireplace, where the Woodcutter sits hunched in his heavy cloak, hood low, that hand-axe resting across his knees. The blood moon clears the treetops outside, and its light seeps red through the frost-laced window. By the front door, the Hunter shifts his rifle in the crook of his arm and watches the fire, one eye and one patch catching the glow.


## Round 3 - "I go back to the hunter by the door and whisper: "The innkeeper saw the woodcutter's left hand dripping blood when he came in.""
time passed: True; total 24861 ms

### Model calls
- **planner / player** (read message, interpreter-13): ok, 1 attempt(s), 3532 ms, tokens 2931/116
  ```
  {"kind":"act","intent":"whisper the blood fact to the Hunter","move":"hunter","command":null,"params":{},"lines":[{"to":["hunter"],"basis":"named","volume":"whisper","words":"The innkeeper saw the woodcutter's left hand dripping blood when he came in.","facts":[{"id":"f_left_hand_bleeds","quote":"The innkeeper saw the woodcutter's left hand dripping blood when he came in."}],"persuade":false,"manner":"calm"}],"manner":"calm"}
  ```
- **npc / hunter** (addressed: Red Riding Hood spoke to them, npc-9.0): ok, 1 attempt(s), 4578 ms, tokens 2669/173
  ```
  {"move": null, "command": null, "params": {}, "words": "Good work, girl. His left arm, you say. I shot the beast in its left arm tonight. Keep him talking. Don't let him go anywhere.", "volume": "whisper", "gesture": "shifts his rifle slightly toward the fireplace without taking his eye off the Woodcutter", "facts": [{"id": "f_shot_left_arm", "quote": "I shot the beast in its left arm tonight."}], "persuade": true, "manner": "threatening", "beliefs": {"c3": "believe"}, "judgments": []}
  ```
- **npc / chef** (aim: Carry a bowl of stew out to whoever looks coldest, and comfort them., npc-9.0): default, 2 attempt(s), 5512 ms, tokens 3508/221
  ```
  {"move": "hall", "command": null, "params": {}, "words": "Come in from the cold, dearies — who's shivering worst? I've got hot stew right here.", "volume": "talk", "gesture": "carries a steaming bowl of stew out to the hall, humming softly", "facts": [], "persuade": false, "manner": "friendly", "beliefs": {}, "judgments": []}
  ```
  ```
  {"move": "hall", "command": "talk", "params": {"to": ["player", "hunter", "innkeeper", "woodcutter"]}, "words": "Come in from the cold, dearies — who's shivering worst? I've got hot stew right here, steaming fresh.", "volume": "talk", "gesture": "carries a steaming bowl of stew out to the hall, humming softly", "facts": [], "persuade": false, "manner": "friendly", "beliefs": {}, "judgments": []}
  ```
  error: ['innkeeper'] would not hear a talk from where you will stand (whisper: heard by only the people spoken to, within 1 step; watchful people further off see that you talk. talk: heard by anyone within 3 steps; watchful people further off see that you talk. shout: heard by everyone in the room; the other rooms hear that someone shouted.): walk closer, raise your voice, or speak to someone else
- **npc / woodcutter** (aim: You are starving, and the wound under your cloak will not stop aching., npc-9.0): retried, 2 attempt(s), 8668 ms, tokens 4602/372
  ```
  {"move": "fireplace", "command": null, "params": {}, "words": "F-forgive me, my lord... the fire was calling me. My ankle's turned and my hand's a ruin—c-cold as it is, I'll be no trouble to anyone.", "volume": "talk", "gesture": "shuffles toward the fireplace, hunched, cradling his bandaged hand", "facts": [{"id": "l_axe_cut", "quote": "my hand's a ruin"}, {"id": "l_sprained_ankle", "quote": "My ankle's turned"}], "persuade": false, "manner": "evasive", "beliefs": {}, "judgments": []}
  ```
  ```
  {"move": "fireplace", "command": "talk", "params": {"to": ["innkeeper"]}, "words": "I-I'm sorry to trouble you again, sir... a seat by the fire is all I need, if you'll allow it. My hand's a ruin and my ankle's turned—I'll be no bother to anyone, I promise.", "volume": "talk", "gesture": "hobbles toward the fireplace, cradling his bandaged hand, hood low", "facts": [{"id": "l_axe_cut", "quote": "My hand's a ruin"}, {"id": "l_sprained_ankle", "quote": "my ankle's turned"}], "persuade": false, "manner": "friendly", "beliefs": {}, "judgments": []}
  ```
  error: no one is addressing you and you are talking with no one, so your words reach no one: set "command": "talk" and "params": {"to": [ids of whom you speak to]}, from the people here: ['player', 'hunter', 'innkeeper'] ("everyone" only if you mean to shout to the room)
- **npc / innkeeper** (addressed: the Woodcutter spoke to them, npc-9.0): retried, 2 attempt(s), 8151 ms, tokens 5241/356
  ```
  {"move": "woodcutter", "command": null, "params": {}, "words": "Aye, sit by the fire then, no bother at all\u2014long as there's coin for the warmth come morning. Though mind, I saw that hand when you came in, and it weren't cut like any axe I've seen.", "volume": "talk", "gesture": "Wipes the mug and nods toward the fireplace.", "facts": [{"id": "f_left_hand_bleeds", "quote": "I saw that hand when you came in"}], "persuade": false, "manner": "evasive", "beliefs": {"c6": "doubt", "c7": "believe"}, "judgments": [], "manner_note": null}
  ```
  ```
  {"move": "woodcutter", "command": null, "params": {}, "words": "Aye, sit by the fire then, no bother at all\u2014long as there's coin for the warmth come morning. How's that ankle doing you, friend? Bad turn in the snow, was it?", "volume": "talk", "gesture": "Wipes the mug and nods toward the fireplace.", "facts": [], "persuade": false, "manner": "friendly", "beliefs": {"c6": "doubt", "c7": "believe"}, "judgments": []}
  ```
  error: facts ['f_left_hand_bleeds'] are guarded, and ['hunter'] would hear these words: they are for [['player', 'woodcutter']] alone. Speak where only they can hear (a whisper next to them, or away from the others), or rewrite your words without saying or hinting at them
- **narrator / narrator** (narrate round, narrator-9.1): ok, 1 attempt(s), 4483 ms, tokens 1270/158
  ```
  You cross the hall to the Hunter, the snow at the barred door glowing faintly red behind you. You lean close and whisper what the innkeeper told you.
  
  {L1}
  
  The Hunter's one eye glints. He shifts his rifle in the crook of his arm and whispers back without moving his lips.
  
  {L2}
  
  Across the room, the hooded Woodcutter shuffles by the fireplace, arm held stiff against his side, and calls softly to the Innkeeper.
  
  {L3}
  
  The Innkeeper sets down his mug and comes around the counter to him, wiping his hands on his apron.
  
  {L4}
  
  The Woodcutter hunches lower in his cloak at the question, the firelight catching on the axe at his belt.
  ```

### Engine
    interpreter: act move=hunter command=None {} facts=[] persuade=False manner=calm
    player move {"to": "hunter"}: ok move is possible.
      chronicle #10 did: Red Riding Hood walks over to the Hunter  [player, hunter, innkeeper]
      perceived by player, hunter, innkeeper
      chronicle #11 said: Red Riding Hood whispered to the Hunter: "The innkeeper saw the woodcutter's left hand dripping bloo  [player, hunter, innkeeper (partly)]
      claim c3: player -> hunter: f_left_hand_bleeds
    player talk {"to": ["hunter"], "words": "The innkeeper saw the woodcutter's left hand dripping blood when he came in.", "volume": "w: ok talk is possible.
      perceived by player, hunter
    queue: {"wave": ["hunter (addressed)", "chef (aim)", "woodcutter (aim)"]}
    clue: {"listener": "hunter", "rule": "clue_chain", "speaker": "player", "fact": "f_left_hand_bleeds"}
      appraisal hunter -> player: logical_clue (clue) -25 = cooperative  ** trustful -> cooperative **
      belief hunter: believe f_left_hand_bleeds (hearsay, from player)
    contradiction: {"npc": "hunter", "fact": "l_axe_cut", "speaker": "woodcutter", "exposed_by": ["f_shot_left_arm", "f_left_hand_bleeds"]}
      appraisal hunter -> woodcutter: lie_exposed (contradiction) +30 = suspicious
    rule: {"rule": "clue_chain", "who": "hunter"}
      belief hunter: believe a_woodcutter_is_werewolf (hearsay, from rule)
      appraisal hunter -> woodcutter: accusation (evidence) +30 = hostile  ** suspicious -> hostile **
    rule: {"rule": "accusation_means_a_beast", "who": "hunter"}
      chronicle #12 said: the Hunter whispered to Red Riding Hood: "Good work, girl. His left arm, you say. I shot the beast i  [hunter, player, innkeeper (partly)]
      journal: you heard from hunter: f_shot_left_arm
    rule: {"rule": "clue_chain", "who": "player"}
      journal: you heard from rule: a_woodcutter_is_werewolf
    rule: {"rule": "accusation_means_a_beast", "who": "player"}
    hunter talk {"to": ["player"], "words": "Good work, girl. His left arm, you say. I shot the beast in its left arm tonight. Keep him : ok talk is possible.
      perceived by hunter, player
    gesture: {"npc": "hunter", "gesture": "shifts his rifle slightly toward the fireplace without taking his eye off the Woodcutter"}
    woodcutter move {"to": "fireplace"}: ok move is possible.
      chronicle #13 said: the Woodcutter said to the Innkeeper: "I-I'm sorry to trouble you again, sir... a seat by the fire i  [woodcutter, player, hunter, innkeeper]
      journal: you heard from woodcutter: l_sprained_ankle
      claim c4: woodcutter -> hunter: l_axe_cut
    contradiction: {"npc": "hunter", "fact": "l_axe_cut", "speaker": "woodcutter", "exposed_by": ["f_shot_left_arm", "f_left_hand_bleeds"]}
      appraisal hunter -> woodcutter: lie_exposed (contradiction) +30 = hostile
      claim c5: woodcutter -> hunter: l_sprained_ankle
      claim c6: woodcutter -> innkeeper: l_axe_cut
      claim c7: woodcutter -> innkeeper: l_sprained_ankle
    woodcutter talk {"to": ["innkeeper"], "words": "I-I'm sorry to trouble you again, sir... a seat by the fire is all I need, if you'll all: ok talk is possible.
      perceived by woodcutter, player, hunter, innkeeper
    gesture: {"npc": "woodcutter", "gesture": "hobbles toward the fireplace, cradling his bandaged hand, hood low"}
    queue: {"wave": ["innkeeper (addressed)"]}
      belief innkeeper: doubt l_axe_cut (judgment, from -)
      belief innkeeper: believe l_sprained_ankle (hearsay, from woodcutter)
    innkeeper move {"to": "woodcutter"}: ok move is possible.
      chronicle #14 did: the Innkeeper walks over to the Woodcutter  [innkeeper, player, hunter]
      perceived by innkeeper, player, hunter
      chronicle #15 said: the Innkeeper said to the Woodcutter: "Aye, sit by the fire then, no bother at all—long as there's c  [innkeeper, player, hunter, woodcutter]
    innkeeper talk {"to": ["woodcutter"], "words": "Aye, sit by the fire then, no bother at all—long as there's coin for the warmth come mo: ok talk is possible.
      perceived by innkeeper, player, hunter, woodcutter
    gesture: {"npc": "innkeeper", "gesture": "Wipes the mug and nods toward the fireplace."}
    queue_done: {"acted": ["hunter", "chef", "woodcutter", "innkeeper"], "dropped": [{"npc": "woodcutter", "why": "addressed", "reason": "already acted"}], "calls": 4}
    schedule: {"npc": "chef", "turn": 3, "command": "move", "params": {"to": "fireplace"}}
    chef move {"to": "fireplace"}: ok move is possible.
      chronicle #16 did: the Chef walks over to fireplace  [chef]
      perceived by chef

### Notices
- (none)

### Narration (model)

You cross the hall to the Hunter, the snow at the barred door glowing faintly red behind you. You lean close and whisper what the innkeeper told you.
You (to the Hunter): "The innkeeper saw the woodcutter's left hand dripping blood when he came in."
The Hunter's one eye glints. He shifts his rifle in the crook of his arm and whispers back without moving his lips.
The Hunter (to you): "Good work, girl. His left arm, you say. I shot the beast in its left arm tonight. Keep him talking. Don't let him go anywhere." [shifts his rifle slightly toward the fireplace without taking his eye off the Woodcutter]
Across the room, the hooded Woodcutter shuffles by the fireplace, arm held stiff against his side, and calls softly to the Innkeeper.
The Woodcutter (to the Innkeeper): "I-I'm sorry to trouble you again, sir... a seat by the fire is all I need, if you'll allow it. My hand's a ruin and my ankle's turned—I'll be no bother to anyone, I promise." [hobbles toward the fireplace, cradling his bandaged hand, hood low]
The Innkeeper sets down his mug and comes around the counter to him, wiping his hands on his apron.
The Innkeeper (to the Woodcutter): "Aye, sit by the fire then, no bother at all—long as there's coin for the warmth come morning. How's that ankle doing you, friend? Bad turn in the snow, was it?" [wipes the mug and nods toward the fireplace]
The Woodcutter hunches lower in his cloak at the question, the firelight catching on the axe at his belt.


## Round 4 - "I go into the kitchen, open the dresser and take the silver knife from the drawer."
time passed: True; total 38485 ms

### Model calls
- **planner / player** (read message, interpreter-13): retried, 2 attempt(s), 3891 ms, tokens 6681/88
  ```
  {"kind":"act","intent":"fetch the silver knife from the dresser","move":"kitchen","command":"take","params":{"item":"silver_knife"},"lines":[],"manner":"calm"}
  ```
  ```
  {"kind":"act","intent":"fetch the silver knife from the dresser","move":"dresser","command":"take","params":{"item":"silver_knife"},"lines":[],"manner":"calm"}
  ```
  error: after walking to kitchen, Red Riding Hood is not next to dresser. For take, move is 'dresser', the one she must be next to, or empty to let the engine walk her there
- **npc / hunter** (aim: Someone in this room has become your enemy., npc-9.0): ok, 1 attempt(s), 5714 ms, tokens 2825/231
  ```
  {"move": "woodcutter", "command": "detain", "params": {"target": "woodcutter"}, "words": "Enough stammering, woodcutter. Your left hand's dripping, my bullet tore the beast's left arm tonight. Hold still and give me one honest word, or I'll find the truth another way.", "volume": "talk", "gesture": "levels the rifle at the Woodcutter and plants himself on his bad leg", "facts": [{"id": "f_shot_left_arm", "quote": "my bullet tore the beast's left arm tonight"}, {"id": "f_left_hand_bleeds", "quote": "Your left hand's dripping"}], "persuade": true, "manner": "threatening", "beliefs": {"c5": "doubt"}, "judgments": []}
  ```
- **npc / woodcutter** (addressed: the Hunter spoke to them, npc-9.0): retried, 2 attempt(s), 10950 ms, tokens 4844/596
  ```
  {"move": null, "command": "talk", "params": {"to": ["hunter"]}, "words": "M-my hand, aye, I cut it on my own axe in the storm, I-I swear it on my life... But sir, if you're hunting that beast, look to the Chef, he-he came in from the snow with blood on his hands, and there's s-something scratching at the kitchen's back door even now...", "volume": "talk", "gesture": "cradles his axe-hand against his cloak, flinching under the rifle", "facts": [{"id": "l_axe_cut", "quote": "I cut it on my own axe in the storm"}, {"id": "l_chef_bloody_hands", "quote": "he-he came in from the snow with blood on his hands"}, {"id": "l_noise_in_kitchen", "quote": "there's s-something scratching at the kitchen's back door"}], "persuade": true, "manner": "evasive", "beliefs": {"c12": "believe", "c13": "believe"}, "judgments": [{"category": "shooter", "toward": "chef"}]}
  ```
  ```
  {"move": null, "command": "talk", "params": {"to": ["hunter"]}, "words": "M-my hand, aye, I cut it on my own axe in the storm, I-I swear it on my life... But sir, if you're hunting that beast, look to the Chef, he-he came in from the snow with blood on his hands, and there's s-something scratching at the kitchen's back door even now...", "volume": "talk", "gesture": "cradles his axe-hand against his cloak, flinching under the rifle", "facts": [{"id": "l_axe_cut", "quote": "I cut it on my own axe in the storm"}, {"id": "l_chef_bloody_hands", "quote": "he-he came in from the snow with blood on his hands"}, {"id": "l_noise_in_kitchen", "quote": "there's s-something scratching at the kitchen's back door"}], "persuade": true, "manner": "evasive", "beliefs": {"c12": "believe", "c13": "believe"}, "judgments": []}
  ```
  error: judgments ['shooter'] are not yours (none)
- **npc / innkeeper,chef** (witness judgments, witness-7.0): ok, 1 attempt(s), 10943 ms, tokens 1204/496
  ```
  {"judgments": {"innkeeper": [{"category": "spreads_panic", "toward": "woodcutter"}]},
   "beliefs": {"innkeeper": {"c8": "believe", "c9": "believe", "c17": "believe", "c18": "believe", "c19": "believe"},
    "chef": {"c10": "believe", "c11": "believe", "c20": "doubt", "c22": "doubt"}}}
  ```
- **narrator / narrator** (narrate round, narrator-9.1): ok, 1 attempt(s), 6945 ms, tokens 879/241
  ```
  The kitchen is warm and close, steam curling off the iron stove behind you. By the floury worktable, the Chef stirs his bowl of stew, his red-stained hands never pausing — though his eyes flick toward you as you move.
  
  You cross to the battered dresser standing against the wall, its wood scarred by years of knives and pans. You pull open the long drawer, and there among the odds and ends it lies: a silver knife, its blade catching the lamplight with a pale, cold gleam.
  
  You lift it out and close your hand around the handle. It is lighter than you expected, and colder — even through your gloves, you fancy you can feel that chill.
  
  The Chef goes on eating his stew as if nothing is happening, but he hasn't looked away from you since you opened the drawer.
  
  Through the doorway to your right, voices drift in from the hall — low, and hard to make out. The back door stands bolted behind you, snow piled against it outside, and somewhere above the roof the blood moon is climbing, a quarter of its way to the top of the sky.
  ```

### Engine
    interpreter: act move=dresser command=take {"item": "silver_knife"} facts=[] persuade=False manner=calm
    player move {"to": "dresser"}: ok move is possible.
      chronicle #17 did: Red Riding Hood walks over to dresser  [player, hunter, innkeeper]
      perceived by player, hunter, innkeeper
      chronicle #18 did: Red Riding Hood takes the silver knife  [player]
      effect {"op": "transfer_item", "item": "silver_knife", "frm": "dresser", "to": "player"}
      chronicle #19 notice: Red Riding Hood takes the silver knife.  [player]
    player take {"item": "silver_knife"}: ok take is possible.
      perceived by player
    queue: {"wave": ["hunter (aim)"]}
      belief hunter: doubt l_sprained_ankle (judgment, from -)
    hunter move {"to": "woodcutter"}: ok move is possible.
      chronicle #20 did: the Hunter walks over to the Woodcutter  [hunter, innkeeper]
      perceived by hunter, innkeeper
      chronicle #21 did: the Hunter levels the rifle at the Woodcutter and orders them not to move  [hunter, woodcutter, innkeeper]
      effect {"op": "set_status", "who": "woodcutter", "status": "detained", "until": 5}
      effect {"op": "set_status", "who": "hunter", "status": "standoff", "until": 5}
    hunter detain {"target": "woodcutter"}: ok detain is possible.
      perceived by hunter, woodcutter, innkeeper
      appraisal woodcutter -> hunter: detained_me (event) +40 = hostile  ** suspicious -> hostile **
      appraisal innkeeper -> hunter: threatens_inn (manner) +30 = suspicious
      chronicle #22 said: the Hunter said to the Woodcutter: "Enough stammering, woodcutter. Your left hand's dripping, my bul  [hunter, innkeeper, chef, woodcutter]
      persuasion hunter -> woodcutter: d20 1 +0 vs 20 (hostile): fail
      claim c8: hunter -> innkeeper: f_shot_left_arm
      claim c9: hunter -> innkeeper: f_left_hand_bleeds
      claim c10: hunter -> chef: f_shot_left_arm
      claim c11: hunter -> chef: f_left_hand_bleeds
      claim c12: hunter -> woodcutter: f_shot_left_arm
      claim c13: hunter -> woodcutter: f_left_hand_bleeds
    hunter talk {"to": ["woodcutter"], "words": "Enough stammering, woodcutter. Your left hand's dripping, my bullet tore the beast's le: ok talk is possible.
      perceived by hunter, innkeeper, chef, woodcutter
    manner_repeat: {"npc": "innkeeper", "toward": "hunter", "category": "threatens_inn"}
      appraisal chef -> hunter: cruelty (manner) +25 = suspicious  ** trustful -> suspicious **
    gesture: {"npc": "hunter", "gesture": "levels the rifle at the Woodcutter and plants himself on his bad leg"}
    queue: {"wave": ["woodcutter (addressed)"]}
      belief woodcutter: believe f_shot_left_arm (hearsay, from hunter)
    clue: {"listener": "woodcutter", "rule": "clue_chain", "speaker": "hunter", "fact": "f_left_hand_bleeds"}
      belief woodcutter: believe f_left_hand_bleeds (hearsay, from hunter)
    rule: {"rule": "clue_chain", "who": "woodcutter"}
      chronicle #23 said: the Woodcutter said to the Hunter: "M-my hand, aye, I cut it on my own axe in the storm, I-I swear i  [woodcutter, hunter, innkeeper, chef]
      persuasion woodcutter -> hunter: d20 20 +2 vs 20 (hostile): success
      claim c14: woodcutter -> hunter: l_axe_cut
    contradiction: {"npc": "hunter", "fact": "l_axe_cut", "speaker": "woodcutter", "exposed_by": ["f_shot_left_arm", "f_left_hand_bleeds"]}
      appraisal hunter -> woodcutter: lie_exposed (contradiction) +30 = hostile
      claim c15: woodcutter -> hunter: l_chef_bloody_hands
      claim c16: woodcutter -> hunter: l_noise_in_kitchen
      claim c17: woodcutter -> innkeeper: l_axe_cut
      claim c18: woodcutter -> innkeeper: l_chef_bloody_hands
      claim c19: woodcutter -> innkeeper: l_noise_in_kitchen
      claim c20: woodcutter -> chef: l_axe_cut
      claim c21: woodcutter -> chef: l_chef_bloody_hands
    contradiction: {"npc": "chef", "fact": "l_chef_bloody_hands", "speaker": "woodcutter", "exposed_by": ["f_chef_cooking_blood"]}
      appraisal chef -> woodcutter: lie_exposed (contradiction) +20 = suspicious  ** trustful -> suspicious **
      claim c22: woodcutter -> chef: l_noise_in_kitchen
    woodcutter talk {"to": ["hunter"], "words": "M-my hand, aye, I cut it on my own axe in the storm, I-I swear it on my life... But sir, if: ok talk is possible.
      perceived by woodcutter, hunter, innkeeper, chef
    gesture: {"npc": "woodcutter", "gesture": "cradles his axe-hand against his cloak, flinching under the rifle"}
    clue: {"listener": "innkeeper", "rule": "clue_chain", "speaker": "hunter", "fact": "f_shot_left_arm"}
      belief innkeeper: believe f_shot_left_arm (hearsay, from hunter)
    contradiction: {"npc": "innkeeper", "fact": "l_axe_cut", "speaker": "woodcutter", "exposed_by": ["f_shot_left_arm", "f_left_hand_bleeds"]}
    contradiction: {"npc": "innkeeper", "fact": "l_axe_cut", "speaker": "woodcutter", "exposed_by": ["f_shot_left_arm", "f_left_hand_bleeds"]}
    contradiction: {"npc": "innkeeper", "fact": "l_axe_cut", "speaker": "woodcutter", "exposed_by": ["f_shot_left_arm", "f_left_hand_bleeds"]}
    rule: {"rule": "clue_chain", "who": "innkeeper"}
      belief innkeeper: believe a_woodcutter_is_werewolf (hearsay, from rule)
      appraisal innkeeper -> woodcutter: accusation (evidence) +70 = hostile  ** trustful -> hostile **
    rule: {"rule": "accusation_means_a_beast", "who": "innkeeper"}
      belief innkeeper: believe f_beast_among_guests (hearsay, from rule)
    rule: {"rule": "a_beast_frightens_the_fearful", "who": "innkeeper"}
      chronicle #24 rule: the Innkeeper goes grey and starts at every sound.  [hunter, innkeeper, chef, woodcutter]
      effect {"op": "set_status", "who": "innkeeper", "status": "panicked", "until": 5}
      belief innkeeper: believe f_left_hand_bleeds (strong, from hunter)
    rule: {"rule": "clue_chain", "who": "innkeeper"}
      belief innkeeper: believe l_chef_bloody_hands (hearsay, from woodcutter)
      belief innkeeper: believe l_noise_in_kitchen (hearsay, from woodcutter)
      appraisal innkeeper -> woodcutter: spreads_panic (judgment) +20 = hostile
      belief chef: believe f_shot_left_arm (hearsay, from hunter)
    clue: {"listener": "chef", "rule": "clue_chain", "speaker": "hunter", "fact": "f_left_hand_bleeds"}
      belief chef: believe f_left_hand_bleeds (hearsay, from hunter)
    contradiction: {"npc": "chef", "fact": "l_axe_cut", "speaker": "woodcutter", "exposed_by": ["f_shot_left_arm", "f_left_hand_bleeds"]}
      appraisal chef -> woodcutter: lie_exposed (contradiction) +20 = suspicious
    rule: {"rule": "clue_chain", "who": "chef"}
      belief chef: believe a_woodcutter_is_werewolf (hearsay, from rule)
      appraisal chef -> woodcutter: accusation (evidence) +30 = suspicious
    rule: {"rule": "accusation_means_a_beast", "who": "chef"}
      belief chef: believe f_beast_among_guests (hearsay, from rule)
      belief chef: doubt l_noise_in_kitchen (judgment, from -)
    queue_done: {"acted": ["hunter", "woodcutter"], "dropped": [{"npc": "hunter", "why": "addressed", "reason": "already acted"}], "calls": 3}
    schedule: {"npc": "chef", "turn": 4, "command": "move", "params": {"to": "stove"}}
    chef move {"to": "stove"}: ok move is possible.
      chronicle #25 did: the Chef walks over to stove  [chef, hunter, innkeeper]
      perceived by chef, hunter, innkeeper

### Notices
- (none)

### Narration (model)

The kitchen is warm and close, steam curling off the iron stove behind you. By the floury worktable, the Chef stirs his bowl of stew, his red-stained hands never pausing — though his eyes flick toward you as you move. You cross to the battered dresser standing against the wall, its wood scarred by years of knives and pans. You pull open the long drawer, and there among the odds and ends it lies: a silver knife, its blade catching the lamplight with a pale, cold gleam. You lift it out and close your hand around the handle. It is lighter than you expected, and colder — even through your gloves, you fancy you can feel that chill. The Chef goes on eating his stew as if nothing is happening, but he hasn't looked away from you since you opened the drawer. Through the doorway to your right, voices drift in from the hall — low, and hard to make out. The back door stands bolted behind you, snow piled against it outside, and somewhere above the roof the blood moon is climbing, a quarter of its way to the top of the sky.


## Round 5 - "I go up the stairs to my room."
time passed: True; total 23187 ms

### Model calls
- **planner / player** (read message, interpreter-13): ok, 1 attempt(s), 1597 ms, tokens 2997/36
  ```
  {"kind":"act","intent":"go upstairs to her room","move":"stairs","command":null,"params":{},"lines":[],"manner":"calm"}
  ```
- **npc / hunter** (aim: Someone in this room has become your enemy., npc-9.0): retried, 2 attempt(s), 10858 ms, tokens 6356/535
  ```
  {"move": null, "command": "talk", "params": {"to": ["player"]}, "words": "Girl, that rope you brought\u2014bind his left arm tight. If silver shows the fur, that wound of his will tell us plain: blood of a man, or hide of a beast.", "volume": "talk", "gesture": "keeps the rifle levelled at the woodcutter's chest, steady despite the bad leg", "facts": [{"id": "f_silver_weakness", "quote": "If silver shows the fur, that wound of his will tell us plain"}, {"id": "f_shot_left_arm", "quote": "my bullet tore the beast's left arm tonight"}], "persuade": true, "manner": "threatening", "beliefs": {"c15": "doubt", "c16": "doubt"}, "judgments": [{"category": "defends_suspect", "toward": "woodcutter"}]}
  ```
  ```
  {"move": null, "command": "talk", "params": {"to": ["woodcutter"]}, "words": "Keep stammering all you like, woodcutter. A cut from a silver blade burns through a beast's man-skin and shows the fur beneath\u2014so that bleeding left arm of yours had best be what you claim.", "volume": "talk", "gesture": "keeps the rifle levelled at the woodcutter's chest, steady despite the bad leg", "facts": [{"id": "f_silver_weakness", "quote": "A cut from a silver blade burns through a beast's man-skin and shows the fur beneath"}, {"id": "a_woodcutter_is_werewolf", "quote": "so that bleeding left arm of yours had best be what you claim"}], "persuade": false, "manner": "threatening", "beliefs": {"c15": "doubt", "c16": "doubt"}, "judgments": []}
  ```
  error: ['player'] would not hear a talk from where you will stand (whisper: heard by only the people spoken to, within 1 step; watchful people further off see that you talk. talk: heard by anyone within 3 steps; watchful people further off see that you talk. shout: heard by everyone in the room; the other rooms hear that someone shouted.): walk closer, raise your voice, or speak to someone else
- **npc / woodcutter** (aim: Someone in this room has turned against you., npc-9.0): ok, 1 attempt(s), 4273 ms, tokens 2472/171
  ```
  {"move": null, "command": null, "params": {}, "words": "I-I've told you all I know, sir... b-but why does the girl bring rope? What are you meaning to do with me? I-I only want to sit by the fire till the storm passes.", "volume": "talk", "gesture": "shrinks back against the wall, cradling his left arm under the cloak", "facts": [{"id": "l_axe_cut", "quote": "I-I've told you all I know, sir"}], "persuade": false, "manner": "evasive", "beliefs": {}, "judgments": []}
  ```
- **npc / innkeeper** (witness judgments, witness-7.0): ok, 1 attempt(s), 4574 ms, tokens 740/167
  ```
  {"judgments": {"innkeeper": [{"category": "spreads_panic", "toward": "hunter"}]},
   "beliefs": {"innkeeper": {"c23": "believe", "c24": "believe"}}}
  ```
- **narrator / narrator** (narrate round, narrator-9.1): ok, 1 attempt(s), 6133 ms, tokens 1076/177
  ```
  You climb the narrow stairs, where lamplight gutters against the wind in the eaves. Your room is as you left it, bed turned down, snow hissing softly at the window — but sleep will not come with a beast somewhere under this roof. Behind the door hangs a coil of strong rope; you take it and come back down, the stairs creaking under your boots.
  
  At the bottom of the stairs you pause. By the counter, the Hunter speaks low with the Innkeeper, his rifle in the crook of his arm. By the fireplace, the Woodcutter sits hunched in his heavy cloak, hood drawn low, and his eyes follow the rope in your hands with open dread.
  
  {L1}
  
  He shrinks back in his chair, hand hovering near the hand axe at his belt, not quite daring to reach for it.
  ```

### Engine
    interpreter: act move=stairs command=None {} facts=[] persuade=False manner=calm
      effect {"op": "transfer_item", "item": "rope", "frm": "stairs", "to": "player"}
      chronicle #26 notice: Red Riding Hood takes the rope.  [player]
      chronicle #27 notice: Red Riding Hood climbs to the room she paid for. The bed is turned down, but sleep will not come wit  [player, hunter, innkeeper, woodcutter]
    player move {"to": "stairs"}: ok move is possible.
      chronicle #28 did: Red Riding Hood walks over to stairs  [player]
      perceived by player
    queue: {"wave": ["hunter (aim)", "woodcutter (aim)"]}
      belief hunter: doubt l_chef_bloody_hands (judgment, from -)
      belief hunter: doubt l_noise_in_kitchen (judgment, from -)
      chronicle #29 said: the Hunter said to the Woodcutter: "Keep stammering all you like, woodcutter. A cut from a silver bl  [hunter, player (partly), innkeeper, woodcutter]
      claim c23: hunter -> innkeeper: f_silver_weakness
      claim c24: hunter -> innkeeper: a_woodcutter_is_werewolf
      claim c25: hunter -> woodcutter: f_silver_weakness
      claim c26: hunter -> woodcutter: a_woodcutter_is_werewolf
    hunter talk {"to": ["woodcutter"], "words": "Keep stammering all you like, woodcutter. A cut from a silver blade burns through a bea: ok talk is possible.
      perceived by hunter, innkeeper, woodcutter
    manner_repeat: {"npc": "innkeeper", "toward": "hunter", "category": "threatens_inn"}
      appraisal woodcutter -> hunter: accused_me (event) +30 = hostile
    gesture: {"npc": "hunter", "gesture": "keeps the rifle levelled at the woodcutter's chest, steady despite the bad leg"}
      chronicle #30 said: the Woodcutter said to the Hunter: "I-I've told you all I know, sir... b-but why does the girl bring  [woodcutter, player, hunter, innkeeper]
      claim c27: woodcutter -> hunter: l_axe_cut
    contradiction: {"npc": "hunter", "fact": "l_axe_cut", "speaker": "woodcutter", "exposed_by": ["f_shot_left_arm", "f_left_hand_bleeds"]}
      appraisal hunter -> woodcutter: lie_exposed (contradiction) +30 = hostile
      claim c28: woodcutter -> innkeeper: l_axe_cut
    contradiction: {"npc": "innkeeper", "fact": "l_axe_cut", "speaker": "woodcutter", "exposed_by": ["f_shot_left_arm", "f_left_hand_bleeds"]}
    woodcutter talk {"to": ["hunter"], "words": "I-I've told you all I know, sir... b-but why does the girl bring rope? What are you meaning: ok talk is possible.
      perceived by woodcutter, player, hunter, innkeeper
    gesture: {"npc": "woodcutter", "gesture": "shrinks back against the wall, cradling his left arm under the cloak"}
      belief innkeeper: believe f_silver_weakness (hearsay, from hunter)
      belief innkeeper: believe a_woodcutter_is_werewolf (hearsay, from hunter)
    rule: {"rule": "accusation_means_a_beast", "who": "innkeeper"}
      appraisal innkeeper -> hunter: spreads_panic (judgment) +20 = suspicious
    queue_done: {"acted": ["hunter", "woodcutter"], "dropped": [{"npc": "hunter", "why": "addressed", "reason": "already acted"}], "calls": 3}
    status_ended: {"who": "hunter", "status": "standoff"}
    status_ended: {"who": "innkeeper", "status": "panicked"}
    status_ended: {"who": "woodcutter", "status": "detained"}

### Notices
- (none)

### Narration (model)

You climb the narrow stairs, where lamplight gutters against the wind in the eaves. Your room is as you left it, bed turned down, snow hissing softly at the window — but sleep will not come with a beast somewhere under this roof. Behind the door hangs a coil of strong rope; you take it and come back down, the stairs creaking under your boots. At the bottom of the stairs you pause. By the counter, the Hunter speaks low with the Innkeeper, his rifle in the crook of his arm. By the fireplace, the Woodcutter sits hunched in his heavy cloak, hood drawn low, and his eyes follow the rope in your hands with open dread.
The Woodcutter (to the Hunter): "I-I've told you all I know, sir... b-but why does the girl bring rope? What are you meaning to do with me? I-I only want to sit by the fire till the storm passes." [shrinks back against the wall, cradling his left arm under the cloak]
He shrinks back in his chair, hand hovering near the hand axe at his belt, not quite daring to reach for it.


## Round 6 - "I walk up to the woodcutter and nick the back of his hand with the silver knife."
time passed: True; total 29735 ms

### Model calls
- **planner / player** (read message, interpreter-13): ok, 1 attempt(s), 3505 ms, tokens 3079/129
  ```
  {"kind": "act", "intent": "test the woodcutter with the silver knife", "move": "woodcutter", "command": "use", "params": {"item": "silver_knife", "target": "woodcutter"}, "lines": [], "manner": "calm"}
  ```
- **npc / hunter** (aim: Someone in this room has become your enemy., npc-9.0): retried, 2 attempt(s), 11318 ms, tokens 6295/420
  ```
  {"move": null, "command": "shoot", "params": {"target": "woodcutter"}, "words": "Silver doesn't lie, woodcutter. Grey fur under your skin, and a torn left arm to match mine from tonight. For the beast that took my eye—this is for you.", "volume": "talk", "gesture": "keeps the rifle steady on the Woodcutter and fires", "facts": [{"id": "f_fur_under_the_cut", "quote": "Grey fur under your skin"}, {"id": "f_shot_left_arm", "quote": "a torn left arm to match mine from tonight"}], "persuade": false, "manner": "violent", "beliefs": {}, "judgments": []}
  ```
  ```
  {"move": null, "command": "detain", "params": {"target": "woodcutter"}, "words": "Stay where you are, woodcutter. The girl's blade showed the truth: fur under your skin. Nobody moves till the moon peaks.", "volume": "talk", "gesture": "keeps the rifle levelled on the Woodcutter, finger on the trigger guard", "facts": [{"id": "f_fur_under_the_cut", "quote": "fur under your skin"}], "persuade": false, "manner": "threatening", "beliefs": {}, "judgments": []}
  ```
  error: as things stand you cannot shoot: the Hunter has not yet held the Woodcutter at gunpoint a full round.
- **npc / woodcutter** (addressed: the Hunter spoke to them, npc-9.0): ok, 1 attempt(s), 6423 ms, tokens 2843/291
  ```
  {"move": null, "command": null, "params": {}, "words": "F-fur... I-I fell in the wolf-pit lane outside, I must have taken hide-scrapings into the cut... P-please, sir, the scratching at the kitchen door—the Chef's bloody hands—look there, n-not at a poor woodcutter who cannot even flee!", "volume": "talk", "gesture": "cradles his bleeding left arm and shrinks back from the rifle, voice cracking", "facts": [{"id": "l_noise_in_kitchen", "quote": "the scratching at the kitchen door"}, {"id": "l_chef_bloody_hands", "quote": "the Chef's bloody hands"}, {"id": "f_fur_under_the_cut", "quote": "F-fur... I-I fell in the wolf-pit lane outside, I must have taken hide-scrapings into the cut"}], "persuade": true, "manner": "evasive", "beliefs": {"c25": "believe", "c30": "believe", "c26": "doubt"}, "judgments": [], "gesture_note": null}
  ```
- **npc / innkeeper** (witness judgments, witness-7.0): ok, 1 attempt(s), 5341 ms, tokens 773/220
  ```
  {"judgments": {"innkeeper": []}, "beliefs": {"innkeeper": {"c29": "doubt", "c34": "doubt", "c35": "doubt", "c36": "doubt"}}}
  ```
- **narrator / narrator** (narrate round, narrator-9.1): ok, 1 attempt(s), 3115 ms, tokens 1214/124
  ```
  You cross to the Woodcutter and reach for his hand. The silver edge opens his skin — the cut smokes, and beneath it lies coarse grey fur. The Innkeeper goes grey and starts at every sound. The Hunter levels his rifle at the Woodcutter.
  
  {L1}
  
  The Woodcutter flinches back against the counter's edge, stammering.
  
  {L2}
  
  He cannot flee with the rifle trained on him, but he hunches deeper into his cloak, pressing his nicked hand against his chest, eyes darting between you and the doorway to the kitchen.
  ```

### Engine
    interpreter: act move=woodcutter command=use {"item": "silver_knife", "target": "woodcutter"} facts=[] persuade=False manner=calm
    player move {"to": "woodcutter"}: ok move is possible.
      chronicle #31 did: Red Riding Hood walks over to the Woodcutter  [player, hunter, innkeeper]
      perceived by player, hunter, innkeeper
      chronicle #32 did: Red Riding Hood holds the silver knife out to the Woodcutter  [player, woodcutter, hunter, innkeeper]
    player use {"item": "silver_knife", "target": "woodcutter"}: ok use is possible.
      perceived by player, woodcutter, hunter, innkeeper
      appraisal woodcutter -> player: silver_on_me (event) +40 = suspicious  ** trustful -> suspicious **
    rule: {"rule": "silver_cut", "actor": "player", "target": "woodcutter"}
      chronicle #33 rule: The silver edge opens the Woodcutter's skin; the cut smokes, and under it lies coarse grey fur.  [player, hunter, innkeeper, woodcutter]
      journal: you know: f_fur_under_the_cut
    rule: {"rule": "silver_conclusion", "who": "player"}
      journal: you know: a_woodcutter_is_werewolf
    rule: {"rule": "accusation_means_a_beast", "who": "player"}
    rule: {"rule": "fur_means_a_beast", "who": "player"}
      belief hunter: believe f_fur_under_the_cut (strong, from seen)
    rule: {"rule": "silver_conclusion", "who": "hunter"}
      belief hunter: believe a_woodcutter_is_werewolf (strong, from rule)
    rule: {"rule": "accusation_means_a_beast", "who": "hunter"}
    rule: {"rule": "fur_means_a_beast", "who": "hunter"}
      belief innkeeper: believe f_fur_under_the_cut (strong, from seen)
    rule: {"rule": "silver_conclusion", "who": "innkeeper"}
      belief innkeeper: believe a_woodcutter_is_werewolf (strong, from rule)
    rule: {"rule": "accusation_means_a_beast", "who": "innkeeper"}
      belief innkeeper: believe f_beast_among_guests (strong, from rule)
    rule: {"rule": "a_beast_frightens_the_fearful", "who": "innkeeper"}
      chronicle #34 rule: the Innkeeper goes grey and starts at every sound.  [player, hunter, innkeeper, woodcutter]
      effect {"op": "set_status", "who": "innkeeper", "status": "panicked", "until": 7}
    rule: {"rule": "fur_means_a_beast", "who": "innkeeper"}
      belief woodcutter: believe f_fur_under_the_cut (strong, from seen)
    rule: {"rule": "silver_conclusion", "who": "woodcutter"}
    rule: {"rule": "fur_means_a_beast", "who": "woodcutter"}
      belief woodcutter: believe f_beast_among_guests (strong, from rule)
      effect {"op": "reveal", "fact": "f_fur_under_the_cut", "to": ["player", "hunter", "innkeeper", "woodcutter"]}
      effect {"op": "set_status", "who": "woodcutter", "status": "exposed", "until": null}
    queue: {"wave": ["hunter (aim)"]}
      chronicle #35 did: the Hunter levels the rifle at the Woodcutter and orders them not to move  [hunter, woodcutter, player, innkeeper]
      effect {"op": "set_status", "who": "woodcutter", "status": "detained", "until": 7}
      effect {"op": "set_status", "who": "hunter", "status": "standoff", "until": 7}
    hunter detain {"target": "woodcutter"}: ok detain is possible.
      perceived by hunter, woodcutter, player, innkeeper
      appraisal woodcutter -> hunter: detained_me (event) +40 = hostile
      appraisal innkeeper -> hunter: threatens_inn (manner) +30 = hostile  ** suspicious -> hostile **
      chronicle #36 said: the Hunter said to the Woodcutter: "Stay where you are, woodcutter. The girl's blade showed the trut  [hunter, player, innkeeper, woodcutter]
      journal: you know: f_fur_under_the_cut
    rule: {"rule": "silver_conclusion", "who": "player"}
    rule: {"rule": "fur_means_a_beast", "who": "player"}
      claim c29: hunter -> innkeeper: f_fur_under_the_cut
      claim c30: hunter -> woodcutter: f_fur_under_the_cut
    hunter talk {"to": ["woodcutter"], "words": "Stay where you are, woodcutter. The girl's blade showed the truth: fur under your skin.: ok talk is possible.
      perceived by hunter, player, innkeeper, woodcutter
    manner_repeat: {"npc": "innkeeper", "toward": "hunter", "category": "threatens_inn"}
    gesture: {"npc": "hunter", "gesture": "keeps the rifle levelled on the Woodcutter, finger on the trigger guard"}
    queue: {"wave": ["woodcutter (addressed)"]}
      belief woodcutter: believe f_silver_weakness (hearsay, from hunter)
      belief woodcutter: believe f_fur_under_the_cut (strong, from hunter)
    rule: {"rule": "silver_conclusion", "who": "woodcutter"}
    rule: {"rule": "fur_means_a_beast", "who": "woodcutter"}
      belief woodcutter: doubt a_woodcutter_is_werewolf (judgment, from -)
      chronicle #37 said: the Woodcutter said to the Hunter: "F-fur... I-I fell in the wolf-pit lane outside, I must have take  [woodcutter, player, hunter, innkeeper]
      persuasion woodcutter -> hunter: d20 13 +2 vs 20 (hostile): fail
      journal: you heard from woodcutter: l_noise_in_kitchen
      journal: you heard from woodcutter: l_chef_bloody_hands
      journal: you know: f_fur_under_the_cut
    rule: {"rule": "silver_conclusion", "who": "player"}
    rule: {"rule": "fur_means_a_beast", "who": "player"}
      claim c31: woodcutter -> hunter: l_noise_in_kitchen
      claim c32: woodcutter -> hunter: l_chef_bloody_hands
      claim c33: woodcutter -> hunter: f_fur_under_the_cut
      claim c34: woodcutter -> innkeeper: l_noise_in_kitchen
      claim c35: woodcutter -> innkeeper: l_chef_bloody_hands
      claim c36: woodcutter -> innkeeper: f_fur_under_the_cut
    woodcutter talk {"to": ["hunter"], "words": "F-fur... I-I fell in the wolf-pit lane outside, I must have taken hide-scrapings into the c: ok talk is possible.
      perceived by woodcutter, player, hunter, innkeeper
    gesture: {"npc": "woodcutter", "gesture": "cradles his bleeding left arm and shrinks back from the rifle, voice cracking"}
      belief innkeeper: doubt f_fur_under_the_cut (judgment, from -)
      belief innkeeper: doubt l_noise_in_kitchen (judgment, from -)
      belief innkeeper: doubt l_chef_bloody_hands (judgment, from -)
      belief innkeeper: doubt f_fur_under_the_cut (judgment, from -)
    queue_done: {"acted": ["hunter", "woodcutter"], "dropped": [{"npc": "hunter", "why": "addressed", "reason": "already acted"}], "calls": 3}
    rule: {"rule": "the_moon_presses_the_hunter"}
      effect {"op": "set_status", "who": "hunter", "status": "moon_dread", "until": null}

### Notices
- (none)

### Narration (model)

You cross to the Woodcutter and reach for his hand. The silver edge opens his skin — the cut smokes, and beneath it lies coarse grey fur. The Innkeeper goes grey and starts at every sound. The Hunter levels his rifle at the Woodcutter.
The Hunter (to the Woodcutter): "Stay where you are, woodcutter. The girl's blade showed the truth: fur under your skin. Nobody moves till the moon peaks." [keeps the rifle levelled on the Woodcutter, finger on the trigger guard]
The Woodcutter flinches back against the counter's edge, stammering.
The Woodcutter (to the Hunter): "F-fur... I-I fell in the wolf-pit lane outside, I must have taken hide-scrapings into the cut... P-please, sir, the scratching at the kitchen door—the Chef's bloody hands—look there, n-not at a poor woodcutter who cannot even flee!" [cradles his bleeding left arm and shrinks back from the rifle, voice cracking]
He cannot flee with the rifle trained on him, but he hunches deeper into his cloak, pressing his nicked hand against his chest, eyes darting between you and the doorway to the kitchen.


## Round 7 - "I tie the woodcutter down with the rope while the hunter helps me hold him. "Hunter, help me!""
time passed: True; total 25893 ms

### Model calls
- **planner / player** (read message, interpreter-13): retried, 2 attempt(s), 5920 ms, tokens 6591/238
  ```
  {"kind":"act","intent":"tie the woodcutter down with the hunter's help","move":null,"command":"detain","params":{"target":"woodcutter"},"lines":[{"to":["hunter"],"basis":"answer","volume":"talk","words":"Hunter, help me!","facts":[],"persuade":true,"manner":"calm"}],"manner":"calm"}
  ```
  ```
  {"kind":"act","intent":"tie the woodcutter down with the hunter's help","move":null,"command":"detain","params":{"target":"woodcutter"},"lines":[{"to":["hunter"],"basis":"named","volume":"talk","words":"Hunter, help me!","facts":[],"persuade":true,"manner":"calm"}],"manner":"calm"}
  ```
  error: line 'Hunter, help me!': basis answer, but ['hunter'] said nothing to her last round (spoke to you last: [])
- **npc / hunter** (addressed: Red Riding Hood spoke to them, npc-9.0): ok, 1 attempt(s), 7775 ms, tokens 3273/316
  ```
  {"move": null, "command": "shoot", "params": {"target": "woodcutter"}, "words": "I saw the fur with my own eye, woodcutter. Hide-scrapings don't smoke silver.", "volume": "talk", "gesture": "steadies the rifle against his shoulder and fires at the tied-down Woodcutter", "facts": [{"id": "f_fur_under_the_cut", "quote": "I saw the fur with my own eye, woodcutter."}], "persuade": false, "manner": "violent", "beliefs": {"c31": "doubt", "c32": "doubt", "c33": "doubt"}, "judgments": [{"category": "obstructs_investigation", "toward": "woodcutter"}]}
  ```
- **npc / woodcutter** (aim: Someone in this room has turned against you., npc-9.0): ok, 1 attempt(s), 6709 ms, tokens 2682/306
  ```
  {"move": null, "command": "talk", "params": {"to": ["hunter", "player", "innkeeper"]}, "words": "P-please... I cannot flee even if I wished, you've bound me well... b-but hear me: something scratches at the kitchen's back door right now—the Chef came in from the snow with blood on his hands, and yet he hides in the kitchen alone. I-if there is a beast wearing a man here, w-would it not more likely be him than a crippled woodcutter who cannot stand?", "volume": "talk", "gesture": "strains weakly against the rope, face pale and pleading", "facts": [{"id": "l_noise_in_kitchen", "quote": "something scratches at the kitchen's back door right now"}, {"id": "l_chef_bloody_hands", "quote": "the Chef came in from the snow with blood on his hands"}, {"id": "f_beast_among_guests", "quote": "I-if there is a beast wearing a man here"}, {"id": "l_sprained_ankle", "quote": "a crippled woodcutter who cannot stand"}], "persuade": true, "manner": "evasive", "beliefs": {}, "judgments": []}
  ```
- **npc / innkeeper** (witness judgments, witness-7.0): ok, 1 attempt(s), 3853 ms, tokens 547/125
  ```
  {"judgments": {"innkeeper": [{"category": "spreads_panic", "toward": "hunter"}]}, "beliefs": {"innkeeper": {}}}
  ```
- **narrator / narrator** (narrate round, narrator-9.1): ok, 1 attempt(s), 8314 ms, tokens 1123/239
  ```
  {L1}
  
  You loop the rope over the Woodcutter's arms, and the Hunter needed no second asking — he's already there, pressing the big man's shoulders down against the floorboards while you cinch the knots tight. The Woodcutter twists once, twice, then lies still, bound fast beside the fireplace's fading warmth.
  
  The rifle comes off the Hunter's shoulder with a soft creak of leather. The crack of the shot fills the hall, and the bound man jerks — but the wound opens strange, fur showing silver-singed through the split man-skin, a shudder running the length of his body as if something inside him is shedding itself loose. He goes limp. Dead.
  
  Then, slowly, the hall grows quiet. The wind loses its grip on the eaves. Beyond the barred front door, the snowlight of morning seeps gray and cold through the cracks, and the storm has broken at last.
  
  {L2}
  
  The Hunter lowers the rifle and looks down at what lies on the floor, one eye dark, the other unreadable. The night is over — and the road to Grandmother's waits beyond the door.
  ```

### Engine
    interpreter: act move=None command=detain {"target": "woodcutter"} facts=[] persuade=False manner=calm
      chronicle #38 said: Red Riding Hood said to the Hunter: "Hunter, help me!"  [player, hunter, innkeeper, woodcutter]
      persuasion player -> hunter: d20 18 +1 vs 5 (cooperative): success
    player talk {"to": ["hunter"], "words": "Hunter, help me!", "volume": "talk"}: ok talk is possible.
      perceived by player, hunter, innkeeper, woodcutter
      chronicle #39 did: Red Riding Hood ties the Woodcutter down with the rope  [player, woodcutter, hunter, innkeeper]
      effect {"op": "set_status", "who": "woodcutter", "status": "detained", "until": 8}
      effect {"op": "set_status", "who": "woodcutter", "status": "held_still", "until": 8}
    player detain {"target": "woodcutter"}: ok detain is possible.
      perceived by player, woodcutter, hunter, innkeeper
      appraisal woodcutter -> player: detained_me (event) +40 = hostile  ** suspicious -> hostile **
      appraisal hunter -> player: provocation (manner) +30 = trustful  ** cooperative -> trustful **
      appraisal innkeeper -> player: threatens_inn (manner) +30 = suspicious  ** trustful -> suspicious **
    queue: {"wave": ["hunter (addressed)", "woodcutter (aim)"]}
      belief hunter: doubt l_noise_in_kitchen (judgment, from -)
      belief hunter: doubt l_chef_bloody_hands (judgment, from -)
      belief hunter: doubt f_fur_under_the_cut (judgment, from -)
      appraisal hunter -> woodcutter: obstructs_investigation (judgment) +25 = hostile
      chronicle #40 did: the Hunter fires the silver bullet at the Woodcutter  [hunter, woodcutter, player, innkeeper]
      chronicle #41 notice: A gunshot cracks from the hall.  [chef (partly)]
      effect {"op": "consume", "item": "silver_bullet"}
      effect {"op": "kill", "who": "woodcutter"}
    ending: {"ending": "hunters_night"}
      chronicle #42 ending: The night ends: The Hunter's Night.  [player, hunter, innkeeper, chef]
    hunter shoot {"target": "woodcutter"}: ok shoot is possible.
      perceived by hunter, player, innkeeper
      appraisal innkeeper -> hunter: threatens_inn (manner) +30 = hostile
      chronicle #43 said: the Hunter said to Red Riding Hood: "I saw the fur with my own eye, woodcutter. Hide-scrapings don't  [hunter, player, innkeeper]
    gesture: {"npc": "hunter", "gesture": "steadies the rifle against his shoulder and fires at the tied-down Woodcutter"}
      appraisal innkeeper -> hunter: spreads_panic (judgment) +20 = hostile
    queue_done: {"acted": ["hunter", "woodcutter"], "dropped": [], "calls": 3}
    status_ended: {"who": "hunter", "status": "standoff"}
    status_ended: {"who": "innkeeper", "status": "panicked"}

### Notices
- Persuasion on the Hunter: d20 18 + 1 vs a cooperative listener: it lands.
- Ending: The Hunter's Night (good).

### Narration (model)

You (to the Hunter): "Hunter, help me!"
You loop the rope over the Woodcutter's arms, and the Hunter needed no second asking — he's already there, pressing the big man's shoulders down against the floorboards while you cinch the knots tight. The Woodcutter twists once, twice, then lies still, bound fast beside the fireplace's fading warmth. The rifle comes off the Hunter's shoulder with a soft creak of leather. The crack of the shot fills the hall, and the bound man jerks — but the wound opens strange, fur showing silver-singed through the split man-skin, a shudder running the length of his body as if something inside him is shedding itself loose. He goes limp. Dead. Then, slowly, the hall grows quiet. The wind loses its grip on the eaves. Beyond the barred front door, the snowlight of morning seeps gray and cold through the cracks, and the storm has broken at last.
The Hunter (to you): "I saw the fur with my own eye, woodcutter. Hide-scrapings don't smoke silver." [steadies the rifle against his shoulder and fires at the tied-down Woodcutter]
The Hunter lowers the rifle and looks down at what lies on the floor, one eye dark, the other unreadable. The night is over — and the road to Grandmother's waits beyond the door.

