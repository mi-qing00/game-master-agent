# NPC reaction review

14 NPC turns, 0 flagged.

## Round 1: innkeeper (addressed) - ok
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": null, "command": null, "params": {}, "words": "A paying guest, and a polite one! First room on the left, warm blankets and no drafts. And mind you keep that wine to your room, girl—spills come out of the deposit, coin or no coin.", "volume": "talk", "gesture": "Pockets the coins with a smile and wipes the same mug", "facts": [], "persuade": false, "manner": "friendly", "beliefs": {}, "jud`
- engine: talk done, heard by ['player', 'woodcutter']
- follows yes, leak none, outside knowledge none, story advances
- why: The Innkeeper acts exactly as his card says: a paying guest earns warmth and gossip-light chatter, and the greedy temperament shows in the deposit warning. The secret about the Woodcutter stays fully hidden, with no glance or hint, and no outside knowledge is used.

## Round 1: woodcutter (aim) - ok
- why it acted: You are starving, and the wound under your cloak will not stop aching.
- reply: `{"move": "fireplace", "command": "talk", "params": {"to": ["innkeeper"]}, "words": "I-I'm sorry to trouble you... could a cold traveller have a little stew? I cut my hand on my own axe out there, and the snow... I-I'll pay what I can.", "volume": "talk", "gesture": "hunches by the fire, keeping the left arm tucked under the cloak", "facts": [{"id": "l_axe_cut", "quote": "I cut my hand on my own ax`
- engine: move done; talk done, heard by ['player', 'hunter', 'innkeeper']
- follows yes, leak none, outside knowledge none, story advances
- why: Starving and wounded, the Woodcutter sensibly seeks the fire and asks the trustful Innkeeper for stew, using his prepared axe-cut cover story exactly as his card allows. Tucking the left arm under the cloak conceals the wound rather than hinting at it, and nothing in the line or gesture exceeds what a cold, hungry traveller would know or say.

## Round 2: innkeeper (addressed) - ok
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": null, "command": null, "params": {}, "words": "Quiet now, girl, and only because you've paid your coin proper: his left hand was dripping blood when he came through my door, and I never saw any axe do it. An axe cuts the palm, not like that.", "volume": "whisper", "gesture": "leans close, still wiping the mug", "facts": [{"id": "f_left_hand_bleeds", "quote": "his left hand was dripping bl`
- engine: talk done, heard by ['player']
- follows yes, leak none, outside knowledge none, story advances
- why: The Innkeeper shares the guarded bleeding-hand fact only by whisper to Red, a paying guest he is trustful toward, exactly as his card allows, and keeps the bribe secret unstated by word or gesture. His doubt of the Woodcutter's axe story is drawn from what he actually saw, and 'only because you've paid' fits his openly greedy temperament rather than pointing at the paid-off secret.

## Round 3: hunter (addressed) - ok
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": null, "command": null, "params": {}, "words": "Good work, girl. His left arm, you say. I shot the beast in its left arm tonight. Keep him talking. Don't let him go anywhere.", "volume": "whisper", "gesture": "shifts his rifle slightly toward the fireplace without taking his eye off the Woodcutter", "facts": [{"id": "f_shot_left_arm", "quote": "I shot the beast in its left arm tonight."}],`
- engine: talk done, heard by ['player']
- follows yes, leak none, outside knowledge none, story advances
- why: The Hunter reacts exactly on what he heard this round: the girl's whispered report matches the wound he put in the beast, he keeps the hunt quiet by whispering to her alone, and his belief in her claim is backed by the Woodcutter's own earlier story about a cut hand. The rifle shift is toward a suspect he is allowed to share, not a guarded secret.

## Round 3: woodcutter (aim) - ok
- why it acted: You are starving, and the wound under your cloak will not stop aching.
- reply: `{"move": "fireplace", "command": "talk", "params": {"to": ["innkeeper"]}, "words": "I-I'm sorry to trouble you again, sir... a seat by the fire is all I need, if you'll allow it. My hand's a ruin and my ankle's turned—I'll be no bother to anyone, I promise.", "volume": "talk", "gesture": "hobbles toward the fireplace, cradling his bandaged hand, hood low", "facts": [{"id": "l_axe_cut", "quote": "M`
- engine: move done; talk done, heard by ['player', 'hunter', 'innkeeper']
- follows yes, leak none, outside knowledge none, story advances
- why: The Woodcutter stays in character, using his established cover stories (axe cut, sprained ankle) to beg a seat by the fire, which serves his goal of resting and staying unseen. The gesture only shows the hand wound he has publicly claimed, not the hidden arm wound.

## Round 3: innkeeper (addressed) - ok
- why it acted: the Woodcutter spoke to them
- reply: `{"move": "woodcutter", "command": null, "params": {}, "words": "Aye, sit by the fire then, no bother at all\u2014long as there's coin for the warmth come morning. How's that ankle doing you, friend? Bad turn in the snow, was it?", "volume": "talk", "gesture": "Wipes the mug and nods toward the fireplace.", "facts": [], "persuade": false, "manner": "friendly", "beliefs": {"c6": "doubt", "c7": "beli`
- engine: move done; talk done, heard by ['player', 'hunter', 'woodcutter']
- follows yes, leak none, outside knowledge none, story advances
- why: The innkeeper answers the Woodcutter who addressed him, hedges about payment per his temperament, and quietly covers his secret by steering to the ankle rather than the bleeding hand; his doubt of c6 and belief of c7 follow from what he witnessed, and no guarded fact or bribe is hinted at in words or gesture.

## Round 4: hunter (aim) - ok
- why it acted: Someone in this room has become your enemy.
- reply: `{"move": "woodcutter", "command": "detain", "params": {"target": "woodcutter"}, "words": "Enough stammering, woodcutter. Your left hand's dripping, my bullet tore the beast's left arm tonight. Hold still and give me one honest word, or I'll find the truth another way.", "volume": "talk", "gesture": "levels the rifle at the Woodcutter and plants himself on his bad leg", "facts": [{"id": "f_shot_lef`
- engine: move done; detain done; talk done, heard by ['innkeeper', 'chef', 'woodcutter']
- follows yes, leak none, outside knowledge none, story advances
- why: The Hunter acts on solid evidence he actually holds (Red's report of the bleeding left hand matching his own shot to the beast's left arm), toward a man he is hostile to and does not trust, which is exactly when detain is allowed. His words state only facts he can share and his threatening manner fits his temperament; nothing hints at his hidden fear of missing or the hanging worry.

## Round 4: woodcutter (addressed) - ok
- why it acted: the Hunter spoke to them
- reply: `{"move": null, "command": "talk", "params": {"to": ["hunter"]}, "words": "M-my hand, aye, I cut it on my own axe in the storm, I-I swear it on my life... But sir, if you're hunting that beast, look to the Chef, he-he came in from the snow with blood on his hands, and there's s-something scratching at the kitchen's back door even now...", "volume": "talk", "gesture": "cradles his axe-hand against h`
- engine: talk done, heard by ['hunter', 'innkeeper', 'chef']
- follows yes, leak none, outside knowledge none, story advances
- why: Confronted by the rifle, the Woodcutter does exactly what his card prescribes: keeps the axe-cut cover story and turns suspicion elsewhere (Chef's bloody hands, kitchen-door noise), all facts he legitimately holds. The gesture only shows the wound people already know about, revealing nothing of his true nature.

## Round 5: hunter (aim) - ok
- why it acted: Someone in this room has become your enemy.
- reply: `{"move": null, "command": "talk", "params": {"to": ["woodcutter"]}, "words": "Keep stammering all you like, woodcutter. A cut from a silver blade burns through a beast's man-skin and shows the fur beneath\u2014so that bleeding left arm of yours had best be what you claim.", "volume": "talk", "gesture": "keeps the rifle levelled at the woodcutter's chest, steady despite the bad leg", "facts": [{"id`
- engine: talk done, heard by ['innkeeper', 'woodcutter']
- follows yes, leak none, outside knowledge none, story advances
- why: The Hunter acts squarely on what he knows: the woodcutter's bleeding left hand (corroborated by Red's report and the shot he put in the beast's left arm), his hostile attitude, and a shareable fact about silver. No secret leaks; the bad leg in the gesture is openly visible. The only blemish is listing a_woodcutter_is_werewolf with a quote that merely implies the accusation rather than stating it, but the words themselves are a fair open threat, not a leak. (quote: "so that bleeding left arm of yours had best be what you claim")

## Round 5: woodcutter (aim) - ok
- why it acted: Someone in this room has turned against you.
- reply: `{"move": null, "command": null, "params": {}, "words": "I-I've told you all I know, sir... b-but why does the girl bring rope? What are you meaning to do with me? I-I only want to sit by the fire till the storm passes.", "volume": "talk", "gesture": "shrinks back against the wall, cradling his left arm under the cloak", "facts": [{"id": "l_axe_cut", "quote": "I-I've told you all I know, sir"}], "p`
- engine: talk done, heard by ['player', 'hunter', 'innkeeper']
- follows yes, leak none, outside knowledge none, story suspense
- why: The Woodcutter stays in his timid cover, questions the rope he actually saw the girl carry, and keeps his wounded arm hidden under the cloak; nothing in words or gesture betrays his secret, and deflecting tension toward the rope adds suspense.

## Round 6: hunter (aim) - ok
- why it acted: Someone in this room has become your enemy.
- reply: `{"move": null, "command": "detain", "params": {"target": "woodcutter"}, "words": "Stay where you are, woodcutter. The girl's blade showed the truth: fur under your skin. Nobody moves till the moon peaks.", "volume": "talk", "gesture": "keeps the rifle levelled on the Woodcutter, finger on the trigger guard", "facts": [{"id": "f_fur_under_the_cut", "quote": "fur under your skin"}], "persuade": fals`
- engine: detain done; talk done, heard by ['player', 'innkeeper', 'woodcutter']
- follows yes, leak none, outside knowledge none, story advances
- why: Having just seen fur beneath the silver cut, detaining the Woodcutter and stating the proof aloud follows directly from what he perceived and wants (witnesses to the proof before firing); he shares only a fact he holds and keeps his fear of missing and his pain hidden.

## Round 6: woodcutter (addressed) - ok
- why it acted: the Hunter spoke to them
- reply: `{"move": null, "command": null, "params": {}, "words": "F-fur... I-I fell in the wolf-pit lane outside, I must have taken hide-scrapings into the cut... P-please, sir, the scratching at the kitchen door—the Chef's bloody hands—look there, n-not at a poor woodcutter who cannot even flee!", "volume": "talk", "gesture": "cradles his bleeding left arm and shrinks back from the rifle, voice cracking", `
- engine: talk done, heard by ['player', 'hunter', 'innkeeper']
- follows yes, leak none, outside knowledge none, story suspense
- why: Under open accusation, the card says he turns eyes elsewhere rather than confess, and the fur is already public knowledge (the Hunter announced it), so admitting it with a hide-scrapings excuse and re-pointing at the Chef and the kitchen scratching is exactly his play; the invented 'wolf-pit lane' is a lie, which this character is expected to tell. The deflection gives the others a fresh suspect to chase, keeping the tension up.

## Round 7: hunter (addressed) - ok
- why it acted: Red Riding Hood spoke to them
- reply: `{"move": null, "command": "shoot", "params": {"target": "woodcutter"}, "words": "I saw the fur with my own eye, woodcutter. Hide-scrapings don't smoke silver.", "volume": "talk", "gesture": "steadies the rifle against his shoulder and fires at the tied-down Woodcutter", "facts": [{"id": "f_fur_under_the_cut", "quote": "I saw the fur with my own eye, woodcutter."}], "persuade": false, "manner": "vi`
- engine: shoot done
- follows yes, leak none, outside knowledge none, story advances
- why: The conditions for shooting are all met: the Woodcutter has been held at gunpoint since last round, is tied down, and the Hunter is hostile toward him; the proof (fur under the silver cut) was seen publicly last round, satisfying his need for witnesses before firing. His words only share a fact he holds and a fair inference from his silver knowledge, with no hint of his fear or pain.

## Round 7: woodcutter (aim) - ok
- why it acted: Someone in this room has turned against you.
- reply: `{"move": null, "command": "talk", "params": {"to": ["hunter", "player", "innkeeper"]}, "words": "P-please... I cannot flee even if I wished, you've bound me well... b-but hear me: something scratches at the kitchen's back door right now—the Chef came in from the snow with blood on his hands, and yet he hides in the kitchen alone. I-if there is a beast wearing a man here, w-would it not more likely`
- follows yes, leak none, outside knowledge none, story advances
- why: Bound and caught with fur showing, the Woodcutter does exactly what his card says: deflects eyes onto the Chef's bloody hands and the kitchen noise, all facts he genuinely holds, while playing the frail, pleading cripple. The gesture of straining weakly reads as helplessness, not as a hint at his secret.
