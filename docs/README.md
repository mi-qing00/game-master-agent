# Documentation

All project documents live in this folder. Start with the one that answers your question.

| Read | For |
| --- | --- |
| [guide.md](guide.md) | **What the project does.** Setup, how to play both worlds, the rules the player meets, the screen, the files each session writes, every script, the evaluations and their results, the tests, configuration, and how to extend a world |
| [system-design.md](system-design.md) | **How the engine is built and why.** Principles, packages, one round end to end, the world file, commands as data, the three state stores, minds, the chronicle, hearing, turns, the map, endings, persistence and replay, and every system decision in one table |
| [agent-design.md](agent-design.md) | **How the model agents work and why.** Each agent's inputs, outputs, checks and fallback; the harness; how secrets are kept out of prompts and replies; why prompts suggest rather than direct; observability; and every agent decision in one table |
| [decisions.md](decisions.md) | **The full reasoning, D1 to D52.** Each decision with its player scenarios, in the order made, with an index by subject and a list of decisions later replaced |
| [../TODOS.md](../TODOS.md) | **Open work and open questions**, including the undecided design for lasting facts created in play |

Other material:

| Item | What it is |
| --- | --- |
| [blood_moon_map.png](blood_moon_map.png) | The inn's map with everyone at their start, drawn from the world file |
| [sample_run_inn/](sample_run_inn/) | A recorded Blood Moon Inn game that reaches The Hunter's Night (world v4) |
| [sample_run/](sample_run/) | A recorded goblin playtest and the planner evaluation (v4) |
| [project_document.pdf](project_document.pdf) | The course write-up of the goblin game as handed in at v4, before the Blood Moon Inn |
| [history/](history/) | The original brief, the engineering review, the player-view evaluation and the redesign proposal, kept as written |

Two worlds share this repository. The goblin world (v4/v5) runs on the tool engine in `gm/tool_engine/`; the
Blood Moon Inn (v6) runs on the social engine in `gm/social/`. Both share `gm/core/` and `gm/models/`.
