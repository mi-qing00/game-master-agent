# Game Master Agent

Text games where language models play the game master and the characters, and Python owns every rule. The
models read the player's free text, play each character and narrate; the engine checks every proposal against
the rules and is the only thing that changes the game.

**Core rule: the model proposes, the engine decides.**

Two worlds:

- **Blood Moon Inn** (v6, branch `blood-moon`): a social deduction game. You are Little Red Riding Hood,
  stranded by a storm at an inn where a werewolf wears one of the guests. Win people over, find proof, and see
  the beast put down before the blood moon peaks. Each character is its own model agent that sees only what it
  could know; every event is recorded once with who perceived it; rules, characters and endings are data.
- **The goblin world** (v4/v5): a small adventure with a merchant, a gate and a goblin, where a planner model
  calls Python tools. The course hand-in: [presentation/project_document_v4.pdf](presentation/project_document_v4.pdf).

## Quick start

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then put your Zhipu key in it: ZAI_API_KEY=...
```

```bash
python cli.py --world blood_moon --session inn --new          # start the Blood Moon Inn
python cli.py --world blood_moon --session inn                # resume it
python cli.py --world blood_moon --session inn --show story   # story only (demo is the default, debug shows everything)
python cli.py                                                 # the goblin world
python -m pytest -q                                           # 628 tests, about 2 seconds, no key needed
```

Type what you do in plain words and put what you say in quotes. `/look`, `/state`, `/help` and `/quit` cost
nothing.

## Documentation

Everything is in [docs/](docs/):

| Read | For |
| --- | --- |
| [docs/guide.md](docs/guide.md) | Every feature: playing both worlds, the screen, save files, scripts, evaluations, tests, configuration, extending a world |
| [docs/system-design.md](docs/system-design.md) | How the engine is built and why |
| [docs/agent-design.md](docs/agent-design.md) | How the model agents work and why |
| [docs/decisions.md](docs/decisions.md) | The full reasoning behind each decision, D1 to D52 |
| [TODOS.md](TODOS.md) | Open work and open questions |

## Project layout

```text
cli.py            the terminal game
data/             the two worlds: world.json (goblin), blood_moon.json (the inn)
gm/core/          shared by both engines: model client, harness, judge, terminal, dice, grid, storage
gm/models/        Pydantic schemas for every file and model reply
gm/social/        the Blood Moon Inn engine and its agents' prompts
gm/tool_engine/   the goblin engine
schemas/          JSON Schema exported from gm/models
scripts/          replay, evals, session review, map drawing, scripted demo and other tools
tests/            the pytest suite
docs/             all documentation
presentation/     final slides (PDF), recorded presentation, demo video; v4 goblin slides
```

## Final presentation

- Recorded presentation: https://github.com/mi-qing00/game-master-agent/blob/main/presentation/GameMasterAgentPresentation.mov
- Slides: https://github.com/mi-qing00/game-master-agent/blob/main/presentation/Game%20Master%20Agent%20The%20Blood%20Moon%20Inn.pdf
- Demo video: https://drive.google.com/file/d/1fg91qsQ77FxzFIgl3ARdLWixwVT8U0u9/view?usp=sharing

Never commit `.env`: it holds the API key and is in `.gitignore`.
