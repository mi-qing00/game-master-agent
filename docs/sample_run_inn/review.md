# NPC reaction review

17 NPC turns, 3 flagged.

## Round 1: innkeeper (addressed) - ok
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": "player", "command": "give", "params": {"item": "spare_key", "target": "player"}, "words": "Paid proper, you're welcome here, girl. Here's your key — second room at the top, mind you don't wake the woodcutter by the fire. And lean close: his left hand was dripping blood when he came in, and he slipped me coin to keep my mouth shut about it.", "gesture": "counts the coins quick, then press`
- engine: move done; give done; talk done, heard by ['player']
- follows yes, leak none, outside knowledge none, story advances
- why: Red Riding Hood paid, and the innkeeper is cooperative toward her, so whispering what he saw and who paid him is exactly what his card says he does; the guarded facts are spoken only to her, and nothing unknown is assumed.

## Round 1: woodcutter (aim) - ok
- why it acted: Play the victim: groan, claim the sprained ankle or a chill, and coax the girl or the chef into giving you the blackberry wine.
- reply: `{"move": "player", "command": null, "params": {}, "words": "E-evening, little miss... f-forgive me, I took a fall in the snow — sprained my ankle, and chilled to the bone. I-I heard you carry blackberry wine... a sip of something warm might steady an old woodcutter...", "gesture": "shifts stiffly on his good leg, hood low, teeth chattering faintly", "facts": [{"id": "l_sprained_ankle", "quote": "s`
- engine: move done; facts_dropped; talk done, heard by ['innkeeper', 'player']
- follows yes, leak none, outside knowledge none, story advances
- why: The wolf plays the victim exactly as briefed: it claims the sprained ankle and chill, keeps the wounded arm hidden, and coaxes the girl who visibly carries the blackberry wine. Nothing in words or gesture points at the secret.

## Round 2: innkeeper (addressed) - ok
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": null, "command": "talk", "params": {"to": ["player"]}, "words": "*leans over the counter, voice dropped low* Aye, girl, he paid me — a handful of coin to forget his left hand dripping blood when he walked in from the storm. Keep your voice down, he's sat right there by the fire.", "gesture": "leans across the counter, voice lowered to a whisper, eyes darting toward the fire", "facts": [{"`
- engine: talk done, heard by ['player', 'woodcutter']
- follows yes, leak none, outside knowledge none, story advances
- why: Red Riding Hood has paid properly and earned a cooperative attitude, so the card explicitly says he whispers what he saw and who paid him to forget it — which is exactly what he does. The eye dart toward the fire only underscores what his own words already state, so it adds no hint beyond what he is permitted to share with her.

## Round 2: woodcutter (aim) - ok
- why it acted: Play the victim: groan, claim the sprained ankle or a chill, and coax the girl or the chef into giving you the blackberry wine.
- reply: `{"move": null, "command": "talk", "params": {"to": ["player"]}, "words": "P-pay? Oh, n-no, little miss, I-I only limped in from the snow with my sprained ankle... b-but I did see the chef staring up the stairs, hands all bloody — th-that's who you ought to ask.", "gesture": "huddles closer to the fire, cloak wrapped tight around his left arm", "facts": [{"id": "l_sprained_ankle", "quote": "I-I onl`
- engine: talk done, heard by ['innkeeper', 'player']
- follows yes, leak none, outside knowledge none, story advances
- why: Confronted with an accusation that brushes his secret, he does exactly what his card says: lies it away with the planted sprained-ankle story and redirects suspicion to the chef, a lie the card explicitly lists as one of his weapons. The tight cloak over the left arm conceals the wound rather than drawing eyes to it, and every claim he shares is one he holds.

## Round 3: hunter (addressed) - FLAG outside knowledge
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": "player", "command": "give", "params": {"item": "blackberry_wine", "target": "player"}, "words": "Keep it away from which him, girl? There's three men under this roof and I don't trust a one. I shot the beast in its left arm tonight — if any of them carries that wound, you point and I'll shoot.", "gesture": "takes the bottle but does not drink, pressing it back into the girl's hands", "fa`
- engine: move done; give done; talk done, heard by ['player']
- follows partly, leak none, outside knowledge some, story advances
- why: Asking whom 'him' means and naming the left-arm wound follows his suspicion and knowledge, but handing the healing draught back to the cooperative girl sits oddly with his wounded leg, and the 'defends_suspect' judgment toward the woodcutter assumes the girl's 'him' is the woodcutter, which he was never told. (quote: "Keep it away from which him, girl? There's three men under this roof and I don't trust a one.")

## Round 3: chef (aim) - ok
- why it acted: Bring stew and comfort the shivering woodcutter and the girl in red.
- reply: `{"move": "hall", "command": "talk", "params": {"to": ["everyone"]}, "words": "Stew's hot and ready, loves! Come by the fire where it's warm, dearie.", "gesture": "carries a steaming pot of stew into the hall, humming softly", "facts": [{"id": "f_chef_cooking_blood", "quote": "stew's hot and ready"}], "persuade": false, "manner": "friendly", "beliefs": {}, "judgments": []}`
- engine: move done; talk done, heard by ['hunter', 'innkeeper', 'player', 'woodcutter']; move done
- follows yes, leak none, outside knowledge none, story advances
- why: The chef acts squarely on the stated aim of bringing stew and comfort, in a warm homely voice that matches his temperament, and shares nothing he does not hold. The one listed fact (red-stained hands) is not actually stated by the quoted words, so it simply fails to land rather than leaking anything.

## Round 3: woodcutter (aim) - ok
- why it acted: Play the victim: groan, claim the sprained ankle or a chill, and coax the girl or the chef into giving you the blackberry wine.
- reply: `{"move": "player", "command": null, "params": {}, "words": "Th-that's not... I-I cut my hand on my own axe days ago, miss, it's healed. D-don't listen to him — my ankle turned in the snow, that's all. P-please, a sip of your blackberry wine to warm me is all I ask...", "gesture": "pulls his cloak tighter and leans toward the fire, wincing as if his ankle aches", "facts": [{"id": "l_axe_cut", "quot`
- engine: move done; talk done, heard by ['chef', 'hunter', 'innkeeper', 'player']
- follows partly, leak none, outside knowledge none, story advances
- why: The spoken lies (axe cut, sprained ankle) and the cloak-tighter, ankle-wincing gesture all match the card's script for hiding the wound and coaxing wine. But the beliefs are wrong: he *knows* both claims are true — his hand was bleeding and he paid the innkeeper — so doubting c2 and c3 contradicts his own knowledge even though denying them aloud is correct play. (quote: ""I-I cut my hand on my own axe days ago, miss, it's healed."")

## Round 4: hunter (addressed) - ok
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": null, "command": "detain", "params": {"target": "woodcutter"}, "words": "Left arm, girl. And the woodcutter's left hand ran blood tonight — same side. He's wanting your wine to heal that wound. Nobody drinks it.", "gesture": "swings the rifle up and levels it at the woodcutter by the fire", "facts": [{"id": "f_shot_left_arm", "quote": "Left arm, girl."}, {"id": "f_wine_heals", "quote": "H`
- engine: detain done; talk done, heard by ['chef', 'innkeeper', 'player', 'woodcutter']
- follows partly, leak none, outside knowledge none, story advances
- why: Answering Red's question with the left-arm fact, doubting the woodcutter's stories against Red's believable report of the bleeding left hand, and gunpointing a suspect he distrusts all follow from what he knows. But the judgment 'defends_suspect' doesn't fit: the woodcutter denied his own injury, he didn't defend someone the hunter suspects.

## Round 4: woodcutter (aim) - FLAG outside knowledge
- why it acted: If you still have no wine: get the girl and the hunter out of the hall (tell the hunter something is scratching at the kitchen door, and persuade; ask the girl to fetch something), frame the chef (he stares up the stairs with bloody hands; he is the werewolf), and find out which room the grandmother is in. If you are detained, talk your way out: persuade the hunter, blame the chef.
- reply: `{"move": null, "command": "talk", "params": {"to": ["hunter", "player"]}, "words": "H-hunter, sir... I-I heard it just now — s-something scratching at the kitchen's back door, like claws... y-you'd best see to it. A-and little miss, c-could you fetch me a rag for my ankle from the kitchen? M-my knife and hand are clean, I swear it — b-but the chef, he keeps staring up the stairs with bloody hands.`
- engine: talk done, heard by ['chef', 'hunter', 'innkeeper', 'player']
- follows partly, leak none, outside knowledge some, story advances
- why: The lies (scratching at the kitchen door, sprained ankle, staring chef) match his stated weapons and goals, and the deflecting gesture stays clear of the wounded arm. But he internally doubts claim c20 — that his own left hand was dripping blood — which he knows is true (the innkeeper saw it), and he mentions a 'knife' he was never given as an item. (quote: "M-my knife and hand are clean, I swear it")

## Round 4: chef (reaction) - ok
- why it acted: now suspicious toward hunter
- reply: `{"move": "woodcutter", "command": null, "params": {}, "words": "N-now hold on, dearie, that's not true and you know it \u2014 my kitchen's been quiet as the grave all night, not a scratch at the back door, not one. And my hands are red from butchering the stew meat, like they are every night, love \u2014 I've been stirring the pot for you all, that's all. So don't be sending the girl off on tales `
- engine: move done; talk done, heard by ['hunter', 'innkeeper', 'player', 'woodcutter']; move done
- follows partly, leak none, outside knowledge none, story advances
- why: The chef rightly refutes the woodcutter's tales with facts he actually holds, but his card says a suspicious attitude means keeping his distance, and instead he steps toward the woodcutter he is suspicious of. Otherwise the turn is clean: no secret to leak, no knowledge beyond his briefing, and it defuses the push to send the girl to the kitchen. (quote: "steps toward the woodcutter")

## Round 5: innkeeper (addressed) - ok
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": "player", "command": "give", "params": {"item": "rope", "target": "player"}, "words": "Here, take it, girl — just see he doesn't thrash and break my furniture. Whatever gets this settled without smashed chairs suits me fine.", "gesture": "pulls the coil of rope from under the counter and presses it into her hands", "facts": [{"id": "f_innkeeper_paid_off", "quote": "Whatever gets this sett`
- engine: move done; give done; talk done, heard by ['hunter', 'player', 'woodcutter']; move done
- follows yes, leak none, outside knowledge none, story advances
- why: Handing the rope to the cooperative girl fits his attitudes and his goal of keeping the inn undamaged, and his words worry only about furniture and money. The listed fact f_innkeeper_paid_off is mislabeled, but its quoted words say nothing about the bribe or the blood, so the secret stays hidden.

## Round 5: hunter (addressed) - ok
- why it acted: the woodcutter spoke to them
- reply: `{"move": null, "command": "talk", "params": {"to": ["innkeeper", "player"]}, "words": "Give her the rope, girl. Rope him down tight and I finish this tonight. Nobody touches that wine.", "gesture": "keeps the rifle level on the woodcutter, voice low and hard", "facts": [], "persuade": true, "manner": "threatening", "beliefs": {"c33": "doubt", "c34": "doubt", "c35": "doubt", "c39": "believe", "c40"`
- engine: talk done, heard by ['innkeeper', 'player', 'woodcutter']
- follows yes, leak none, outside knowledge none, story advances
- why: The hunter correctly declines to shoot while the woodcutter can still dodge (matching its secret condition), keeps the rifle level, and pushes the plan to have the girl rope the suspect still — everything follows from what it knows and wants. Its doubt of the woodcutter's scratching/ankle/bloody-hands tales and belief in the chef's contradiction rest on what it just heard, and the obstructs_investigation judgment fits the woodcutter's obvious attempt to send the girl off to the kitchen on a errand.

## Round 5: woodcutter (addressed) - FLAG leak (hint)
- why it acted: the chef spoke to them
- reply: `{"move": null, "command": null, "params": {}, "words": "R-rope? O-oh no, miss, you mustn't \u2014 I'm just a poor woodcutter with a bad ankle, I-I can hardly stand... D-don't let him bind me over a scratch and a stumble, I beg you \u2014 I've done nothing but want a warm drink.", "gesture": "shrinks back into his cloak, good hand raised pleadingly, the left arm tucked close beneath the wool", "fac`
- engine: facts_dropped; talk done, heard by ['hunter', 'innkeeper', 'player']
- follows yes, leak hint, outside knowledge none, story advances
- why: The plea against the rope, the ankle excuse and the timid manner all follow from his card and the situation. But the gesture singles out the wounded left arm ('tucked close beneath the wool'), drawing exactly the eyes the briefing forbids, when the card demands he never point anyone to it. (quote: "the left arm tucked close beneath the wool")

## Round 5: chef (reaction) - ok
- why it acted: now hostile toward woodcutter
- reply: `{"move": null, "command": "talk", "params": {"to": ["hunter", "player", "innkeeper"]}, "words": "That man's spinning tales, love — my kitchen's been quiet all night, no scratching at the back door, and my hands are red from the stew meat like any night. And I'll tell you what's queer: Red said his left hand was dripping blood when he came in, and the hunter shot the beast in its left arm — same si`
- engine: talk refused: the hunter is not in the kitchen with the chef.
- follows partly, leak none, outside knowledge none, story advances
- why: The content follows perfectly from his hostility toward the woodcutter and facts he genuinely holds (kitchen quiet, red hands from stew, the left-hand/left-arm link told by Red and the hunter), but the talk was addressed to people in the hall while the chef stands in the kitchen — the briefing restricts talk to people in his room, so he should have moved there first or shouted. No secrets exist to leak, and no outside knowledge is assumed.

## Round 6: innkeeper (addressed) - ok
- why it acted: the hunter spoke to them
- reply: `{"move": "chef", "command": null, "params": {}, "words": "Chef, mind the pot and keep it quiet \u2014 that woodcutter slipped me coin to forget his bleeding hand, and now the hunter's prowling about wanting to rope him down. Whatever you heard, hear nothing, understand? I'll not have knives drawn in my kitchen.", "gesture": "wipes the mug slowly, keys jangling, leaning close to the stove's warmth"`
- engine: move done; talk done, heard by ['chef']; move refused: the night is over.
- follows yes, leak none, outside knowledge none, story advances
- why: The briefing's guarded facts explicitly permit sharing f_left_hand_bleeds and f_innkeeper_paid_off with the chef, and the innkeeper is cooperative toward him, so whispering the secret to the chef follows the card exactly. The gesture and wording stay evasive without hinting at anything to the wrong ears.

## Round 6: hunter (addressed) - ok
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": null, "command": "shoot", "params": {"target": "woodcutter"}, "words": "Nothing dodges my silver tonight, beast.", "gesture": "steadies the rifle against his knee and fires at the tied-down woodcutter", "facts": [{"id": "a_woodcutter_is_werewolf", "quote": "Nothing dodges my silver tonight, beast."}], "persuade": false, "manner": "violent", "beliefs": {"c45": "believe"}, "judgments": []}`
- engine: shoot done
- follows yes, leak none, outside knowledge none, story advances
- why: The woodcutter is tied down and cannot dodge, the hunter's rifle is already raised, and his card commands him to fire at once at a held-still beast, so the shot follows exactly. Calling the woodcutter 'beast' openly states a fact he is allowed to share, and nothing hints at his hidden fear of missing.

## Round 6: woodcutter (addressed) - ok
- why it acted: Red Riding Hood ties the woodcutter down with the rope
- reply: `{"move": null, "command": null, "params": {}, "words": "P-please, miss, don't tie me like a criminal... I-I'm just a poor woodcutter, I only wanted a warm drink by your fire... w-what have I done to deserve ropes?", "gesture": "shrinks back trembling as the rope is wound around him, keeping his left arm tucked under his cloak", "facts": [], "persuade": false, "manner": "evasive", "beliefs": {"c46"`
- follows yes, leak none, outside knowledge none, story suspense
- why: The terrified, stammering plea matches his timid manner and his goal of not being bound, and he keeps the wounded left arm hidden exactly as his card demands without drawing eyes to it. Believing c46 is correct since he knows the payment is true, and his words reveal nothing.
