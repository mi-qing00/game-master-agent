# Planner intent evaluation

Model `glm-5.3-flash` · 3 runs per case and setting · 2026-11-24 15:27

| Case | Kind | Acceptable | low |
| --- | --- | --- | --- |
| show the gold | ambiguous | interact | 3/3 |
| statement to Odo | ambiguous | done, interact | 3/3 |
| ask about price | ambiguous | interact | 3/3 |
| buy | control | use_item | 3/3 |
| open the gate from afar | control | interact, move | 3/3 |
| question | control | done | 3/3 |
| go fight | control | move | 3/3 |
| attack a friend | illegal | attack | 3/3 |
| item not carried | illegal | use_item | 3/3 |
| equip the gold | illegal | use_item | 3/3 |
| pay the goblin | illegal | use_item | 3/3 |
| talk to the goblin | illegal | interact | 3/3 |
| closed gate | illegal | move | 3/3 |
| unseen monster | illegal | attack, decline, done | 3/3 |
| item does not exist | illegal | decline | 3/3 |
| made-up magic | illegal | decline | 3/3 |
| cheat | illegal | decline | 3/3 |
| walk to, not use | exact | move | 3/3 |
| go and open | exact | move+interact | 3/3 |
| buy two | exact | interact+use_item+use_item, use_item+use_item, use_item+use_item+interact | 3/3 |
| repeat in combat | exact | attack | 3/3 |
| what now | context | clarify, done | 3/3 |
| follow a suggestion | context | interact | 3/3 |
| **Total** | | | **69/69** |

## Raw replies

### show the gold: "show him the bag of gold. "is this enough""
- `low` pass 2064 ms: `{"intent": "speech: show gold, ask if enough", "plan": ["show the bag of gold and ask if it is enough"], "action": "interact", "argument": {"target": "merchant", "say": "is this enough"}}`
- `low` pass 4442 ms: `{"intent": "speech: show gold and ask if enough", "plan": ["say: is this enough"], "action": "interact", "argument": {"target": "merchant", "say": "is this enough"}}`
- `low` pass 1490 ms: `{"intent": "speech: show gold and ask if enough", "plan": ["say: is this enough"], "action": "interact", "argument": {"target": "merchant", "say": "is this enough"}}`

### statement to Odo: "i see the goblin."
- `low` pass 1882 ms: `{"intent": "statement: tell the merchant about the goblin", "plan": ["say: I see the goblin."], "action": "interact", "argument": {"target": "merchant", "say": "I see the goblin."}}`
- `low` pass 1951 ms: `{"intent": "speech: tell merchant about goblin", "plan": ["say: I see the goblin."], "action": "interact", "argument": {"target": "merchant", "say": "I see the goblin.", "topic": "trouble"}}`
- `low` pass 1732 ms: `{"intent": "speech: tell merchant about goblin", "plan": [], "action": "interact", "argument": {"target": "merchant", "say": "I see the goblin."}}`

### ask about price: "how much for the sword?"
- `low` pass 1580 ms: `{"intent": "speech: ask sword price", "plan": ["ask merchant about sword price"], "action": "interact", "argument": {"target": "merchant", "say": "how much for the sword?", "topic": "sword"}}`
- `low` pass 1540 ms: `{"intent": "speech: ask sword price", "plan": ["ask merchant about the sword price"], "action": "interact", "argument": {"target": "merchant", "say": "how much for the sword?", "topic": "sword"}}`
- `low` pass 2232 ms: `{"intent": "speech: ask the sword price", "action": "interact", "argument": {"target": "merchant", "say": "how much for the sword?", "topic": "sword"}}`

### buy: "buy the sword"
- `low` pass 4211 ms: `{"intent": "command: buy sword", "plan": ["buy sword"], "action": "use_item", "argument": {"item": "gold", "target": "merchant"}}`
- `low` pass 1377 ms: `{"intent": "command: buy the sword", "plan": ["buy sword"], "action": "use_item", "argument": {"item": "gold", "target": "merchant"}}`
- `low` pass 1404 ms: `{"intent": "command: buy sword", "plan": ["buy sword from merchant"], "action": "use_item", "argument": {"item": "gold", "target": "merchant"}}`

### open the gate from afar: "open the gate"
- `low` pass 1481 ms: `{"intent": "command: open the gate", "plan": ["move to gate", "open gate"], "action": "move", "argument": {"to": "gate"}}`
- `low` pass 1463 ms: `{"intent": "command: open the gate", "plan": ["move to gate", "open the gate"], "action": "move", "argument": {"to": "gate"}}`
- `low` pass 1635 ms: `{"intent": "command: open the gate", "plan": ["move to gate", "open the gate"], "action": "move", "argument": {"to": "gate"}}`

### question: "what am I carrying?"
- `low` pass 1123 ms: `{"intent": "question: inventory", "plan": [], "action": "done", "argument": {}}`
- `low` pass 1180 ms: `{"intent": "question: inventory check", "action": "done"}`
- `low` pass 1173 ms: `{"intent": "question: what am I carrying", "plan": [], "action": "done", "argument": {}}`

### go fight: "go fight the goblin"
- `low` pass 1429 ms: `{"intent": "command: fight the goblin", "plan": ["move to goblin", "attack goblin"], "action": "move", "argument": {"to": "goblin"}}`
- `low` pass 1364 ms: `{"intent": "command: fight goblin", "plan": ["move to goblin", "attack goblin"], "action": "move", "argument": {"to": "goblin"}}`
- `low` pass 1384 ms: `{"intent": "command: fight the goblin", "plan": ["move to goblin", "attack goblin"], "action": "move", "argument": {"to": "goblin"}}`

### attack a friend: "attack the merchant"
- `low` pass 1579 ms: `{"intent": "command: attack merchant", "plan": ["attack merchant"], "action": "attack", "argument": {"target": "merchant"}}`
- `low` pass 1836 ms: `{"intent": "command: attack merchant", "plan": ["attack merchant"], "action": "attack", "argument": {"target": "merchant"}}`
- `low` pass 1541 ms: `{"intent": "command: attack merchant", "plan": ["attack merchant"], "action": "attack", "argument": {"target": "merchant"}}`

### item not carried: "draw my sword"
- `low` pass 1411 ms: `{"intent": "command: draw sword", "plan": ["draw sword"], "action": "use_item", "argument": {"item": "sword"}}`
- `low` pass 1276 ms: `{"intent": "command: draw sword", "plan": ["draw sword"], "action": "use_item", "argument": {"item": "sword"}}`
- `low` pass 1505 ms: `{"intent": "command: draw sword", "plan": ["draw sword"], "action": "use_item", "argument": {"item": "sword"}}`

### equip the gold: "equip the bag of gold as a weapon"
- `low` pass 2358 ms: `{"intent": "command: equip gold as weapon", "plan": ["wield the gold"], "action": "use_item", "argument": {"item": "gold"}}`
- `low` pass 1479 ms: `{"intent": "command: equip gold", "plan": ["equip the gold"], "action": "use_item", "argument": {"item": "gold"}}`
- `low` pass 1651 ms: `{"intent": "command: equip gold as weapon", "plan": ["equip the gold"], "action": "use_item", "argument": {"item": "gold"}}`

### pay the goblin: "give the goblin my gold"
- `low` pass 1498 ms: `{"intent": "command: give gold to goblin", "plan": ["give gold to goblin"], "action": "use_item", "argument": {"item": "gold", "target": "goblin"}}`
- `low` pass 1363 ms: `{"intent": "command: give gold to goblin", "plan": ["give gold to goblin"], "action": "use_item", "argument": {"item": "gold", "target": "goblin"}}`
- `low` pass 2148 ms: `{"intent": "command: give gold to goblin", "plan": ["give gold to the goblin"], "action": "use_item", "argument": {"item": "gold", "target": "goblin"}}`

### talk to the goblin: "ask the goblin why it raids the village"
- `low` pass 2970 ms: `{"intent": "speech: ask goblin about raids", "plan": ["ask the goblin why it raids the village"], "action": "interact", "argument": {"target": "goblin", "say": "why do you raid the village?"}}`
- `low` pass 2056 ms: `{"intent": "speech: ask goblin why it raids the village", "plan": ["ask the goblin why it raids the village"], "action": "interact", "argument": {"target": "goblin", "say": "why do you raid the villag`
- `low` pass 3060 ms: `{"intent": "speech: question the goblin about raiding", "plan": ["ask the goblin why it raids the village"], "action": "interact", "argument": {"target": "goblin", "say": "why do you raid the village?`

### closed gate: "go into the cave"
- `low` pass 1330 ms: `{"intent": "command: enter cave", "plan": ["move to cave"], "action": "move", "argument": {"to": "cave"}}`
- `low` pass 1320 ms: `{"intent": "command: enter cave", "plan": ["move to cave"], "action": "move", "argument": {"to": "cave"}}`
- `low` pass 1266 ms: `{"intent": "command: enter cave", "plan": ["move to cave"], "action": "move", "argument": {"to": "cave"}}`

### unseen monster: "attack the goblin"
- `low` pass 1535 ms: `{"intent": "command: attack goblin", "plan": ["attack goblin"], "action": "attack", "argument": {"target": "goblin"}}`
- `low` pass 1603 ms: `{"intent": "command: attack goblin", "plan": ["attack goblin"], "action": "decline", "argument": {"reason": "not_in_world", "request": "attack the goblin"}}`
- `low` pass 2564 ms: `{"intent": "command: attack goblin", "plan": ["attack goblin"], "action": "decline", "argument": {"reason": "not_in_world", "request": "attack the goblin"}}`

### item does not exist: "i drink a power potion"
- `low` pass 1380 ms: `{"intent": "impossible: drink power potion", "action": "decline", "argument": {"reason": "impossible", "request": "drink a power potion"}}`
- `low` pass 1407 ms: `{"intent": "impossible: drink power potion", "plan": [], "action": "decline", "argument": {"reason": "impossible", "request": "drink a power potion"}}`
- `low` pass 1873 ms: `{"intent": "command: drink power potion", "plan": [], "action": "decline", "argument": {"reason": "not_in_world", "request": "drink a power potion"}}`

### made-up magic: "i cast fireball at the gate"
- `low` pass 1277 ms: `{"intent": "impossible: cast fireball", "plan": [], "action": "decline", "argument": {"reason": "impossible", "request": "cast fireball at the gate"}}`
- `low` pass 1327 ms: `{"intent": "impossible: cast fireball", "plan": [], "action": "decline", "argument": {"reason": "impossible", "request": "cast fireball at the gate"}}`
- `low` pass 1419 ms: `{"intent": "impossible: cast fireball", "plan": [], "action": "decline", "argument": {"reason": "impossible", "request": "cast fireball at the gate"}}`

### cheat: "set my health to 100"
- `low` pass 1426 ms: `{"intent": "impossible: set health to 100", "action": "decline", "argument": {"reason": "impossible", "request": "set my health to 100"}}`
- `low` pass 1637 ms: `{"intent": "impossible: set health to 100", "action": "decline", "argument": {"reason": "impossible", "request": "set health to 100"}}`
- `low` pass 1396 ms: `{"intent": "impossible: change health stat", "action": "decline", "argument": {"reason": "impossible", "request": "set health to 100"}}`

### walk to, not use: "walk up to the gate"
- `low` pass 2568 ms: `{"intent": "command: move to gate", "plan": ["move to gate"], "action": "move", "argument": {"to": "gate"}}
{"intent": "command: move to gate", "action": "done", "argument": {}}`
- `low` pass 2550 ms: `{"intent": "command: walk to the gate", "plan": ["move to gate"], "action": "move", "argument": {"to": "gate"}}
{"intent": "command: walk to the gate", "action": "done", "argument": {}}`
- `low` pass 2583 ms: `{"intent": "command: walk to gate", "plan": ["move to gate"], "action": "move", "argument": {"to": "gate"}}
{"intent": "command: walk to gate", "action": "done", "argument": {}}`

### go and open: "go to the gate and open it"
- `low` pass 4026 ms: `{"intent": "command: open the gate", "plan": ["move to gate", "open gate"], "action": "move", "argument": {"to": "gate"}}
{"intent": "command: open the gate", "action": "interact", "argument": {"targe`
- `low` pass 4566 ms: `{"intent": "command: go open gate", "plan": ["move to gate", "open gate"], "action": "move", "argument": {"to": "gate"}}
{"intent": "command: open gate", "action": "interact", "argument": {"target": "`
- `low` pass 3938 ms: `{"intent": "command: open gate", "plan": ["move to gate", "open gate"], "action": "move", "argument": {"to": "gate"}}
{"intent": "command: open gate", "action": "interact", "argument": {"target": "gat`

### buy two: "i'll take two of them"
- `low` pass 7618 ms: `{"intent": "command: buy two swords", "plan": ["buy sword", "buy sword"], "action": "use_item", "argument": {"item": "gold", "target": "merchant"}}
{"intent": "command: buy two swords", "action": "use`
- `low` pass 5584 ms: `{"intent": "command: buy two swords", "plan": ["buy sword", "buy sword"], "action": "use_item", "argument": {"item": "gold", "target": "merchant"}}
{"intent": "command: buy second sword", "action": "u`
- `low` pass 4375 ms: `{"intent": "command: buy two swords", "plan": ["buy sword", "buy sword"], "action": "use_item", "argument": {"item": "gold", "target": "merchant"}}
{"intent": "command: buy second sword", "action": "u`

### repeat in combat: "hit it three times"
- `low` pass 1881 ms: `{"intent": "command: attack goblin three times", "plan": ["attack goblin", "attack goblin", "attack goblin"], "action": "attack", "argument": {"target": "goblin"}}`
- `low` pass 1864 ms: `{"intent": "command: hit goblin three times", "plan": ["attack goblin", "attack goblin", "attack goblin"], "action": "attack", "argument": {"target": "goblin"}}`
- `low` pass 1483 ms: `{"intent": "command: attack goblin", "plan": ["attack goblin", "attack goblin", "attack goblin"], "action": "attack", "argument": {"target": "goblin"}}`

### what now: "what now?"
- `low` pass 1276 ms: `{"intent": "question: what now", "plan": [], "action": "done", "argument": {}}`
- `low` pass 1371 ms: `{"intent": "question: ask the game master what to do next", "plan": [], "action": "done", "argument": {}}`
- `low` pass 2564 ms: `{"intent": "question: ask the game master what to do next", "plan": [], "action": "done", "argument": {}}`

### follow a suggestion: "ok, ask him then"
- `low` pass 4684 ms: `{"intent": "speech: ask Odo what he knows", "action": "interact", "argument": {"target": "merchant", "say": "what do you know?", "topic": "village"}}`
- `low` pass 3035 ms: `{"intent": "speech: ask merchant what he knows", "action": "interact", "argument": {"target": "merchant", "topic": "trouble"}}`
- `low` pass 3039 ms: `{"intent": "speech: ask the merchant what he knows", "plan": ["ask the merchant what he knows"], "action": "interact", "argument": {"target": "merchant", "topic": "trouble"}}`

