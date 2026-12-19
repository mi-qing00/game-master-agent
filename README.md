# Game Master Agent

Text games where language models play the game master and the characters, and Python owns every rule. The
models read the player's free text, play each character and narrate; the engine checks every proposal against
the rules and is the only thing that changes the game.

**Core rule: the model proposes, the engine decides.**

**Blood Moon Inn**: a social deduction game. You are Little Red Riding Hood, stranded by a storm at an inn where
a werewolf wears one of the guests. Win people over, find proof, and see the beast put down before the blood moon
peaks. Each character is its own model agent that sees only what it could know; every event is recorded once with
who perceived it; rules, characters and endings are data.

The first world, a goblin adventure (v4/v5), was archived in the move to one engine (D55); the graded course
hand-in, with that world, stays on `main`. The direction: one engine that hosts many games as data, played in the
terminal today and in a browser later ([docs/roadmap.md](docs/roadmap.md)).

## Quick start

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt     # requirements.txt plus ruff
cp .env.example .env          # then put your Zhipu key in it: ZAI_API_KEY=...
```

```bash
python cli.py --session inn --new          # start the Blood Moon Inn
python cli.py --session inn                # resume it
python cli.py --session inn --show story   # story only (demo is the default, debug shows everything)
ruff check . && python -m pytest -q        # the check: about 2 seconds, offline, no key needed
```

Type what you do in plain words and put what you say in quotes. `/look`, `/state`, `/help` and `/quit` cost
nothing.

## Documentation

Everything is in [docs/](docs/):

| Read | For |
| --- | --- |
| [docs/guide.md](docs/guide.md) | Every feature: playing, the screen, save files, scripts, evaluations, tests, configuration, extending a world |
| [docs/system-design.md](docs/system-design.md) | How the engine is built and why |
| [docs/agent-design.md](docs/agent-design.md) | How the model agents work and why |
| [docs/roadmap.md](docs/roadmap.md) | What gets built next, milestone by milestone |
| [docs/architecture-decisions.md](docs/architecture-decisions.md) | The decisions in force today |
| [docs/decisions.md](docs/decisions.md) | The full reasoning behind each decision, with its status |
| [TODOS.md](TODOS.md) | Open work and open questions |

## Project layout

```text
cli.py            the entry point for the terminal game
data/             the worlds as data: blood_moon.json (the inn)
gm/frontends/     how the player sees and types: cli/ (the terminal) today, a web front end later
gm/engine/        the one engine: models/ (schemas), rules/, prompts/, session/ (the round loop, saves), evals/
gm/agents/        the model gateway: provider client, per-role profiles, the harness, usage totals
gm/core/          no game and no model: dice, geometry, schema base, live log, storage
schemas/          JSON Schema exported from gm/engine/models
scripts/          replay, evals, session review, live-log tail, map drawing, schema export
tests/            the pytest suite
docs/             all documentation
presentation/     the course hand-in: slides (PDF), recorded presentation, demo video, v4 slides
```

## Final presentation

- Recorded presentation: https://github.com/mi-qing00/game-master-agent/blob/main/presentation/GameMasterAgentPresentation.mov
- Slides: https://github.com/mi-qing00/game-master-agent/blob/main/presentation/Game%20Master%20Agent%20The%20Blood%20Moon%20Inn.pdf
- Demo video: https://drive.google.com/file/d/1fg91qsQ77FxzFIgl3ARdLWixwVT8U0u9/view?usp=sharing

Never commit `.env`: it holds the API key and is in `.gitignore`.
