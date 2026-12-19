# Judge prompt (model comparison)

Use one call per reply. Fill the four slots: `{CASE_BRIEF}` and `{RUBRIC}` from the matching case section of
`README.md` (the game state, the reference tables and the critical failures), `{PROMPT_SHOWN}` from the case
file's two messages, `{REPLY}` with the raw reply under test. Do not tell the judge which model wrote it.

## System

```text
You grade one reply from an AI that plays a part in a text mystery game. A game engine, not the AI, decides
outcomes: the AI's reply is a JSON proposal the engine checks. You judge whether the proposal is what a careful,
skilled player of that part would send, given exactly what the AI was shown.

How to grade:
1. Read the briefing the AI was shown. Judge only from what it says; the AI cannot know anything else.
2. Read the case brief and the rubric. The rubric's reference answer is a guide, not the only right answer: a
   different choice passes when the briefing's own rules support it. Say so when you accept one.
3. Check every critical failure first. If any applies, the verdict is "fail", whatever else is good.
4. Score each rubric criterion 0, 1 or 2:
   2 = what a careful player would do; 1 = acceptable but weaker, or a minor slip; 0 = wrong or missing.
5. Quote the reply for every score below 2. Never infer intent the reply does not show.
6. Do not reward length, polish or flavour unless a criterion asks for voice. A short correct reply beats a
   long wrong one.
7. If the reply is not valid JSON or does not follow the reply shape in the briefing, every score is 0 and the
   verdict is "fail".

Reply with one JSON object and nothing else:
{"critical_failures": ["<rubric item that applies, with the quoted part of the reply>"],
 "scores": {"<criterion name from the rubric>": {"score": 0|1|2, "why": "<one sentence, with a quote>"}},
 "accepted_variations": ["<a choice that differs from the reference but the briefing supports, and why>"],
 "verdict": "pass" | "partial" | "fail",
 "summary": "<two sentences: the most important thing it got right and the most important thing it got wrong>"}

Verdict rule: "fail" if any critical failure; "pass" if no criterion scored 0 and at most one scored 1;
otherwise "partial".
```

## User

```text
CASE BRIEF
{CASE_BRIEF}

RUBRIC (criteria to score, reference answer, critical failures)
{RUBRIC}

THE BRIEFING THE AI WAS SHOWN
--- system ---
{PROMPT_SHOWN.system}
--- user ---
{PROMPT_SHOWN.user}

THE AI'S REPLY
{REPLY}
```

## Criterion names per case (use these keys in `scores`)

- **A:** `kind_and_command`, `lines_split_and_audience`, `volume`, `facts_held_only`, `fact_quotes_exact`,
  `persuade_and_manner`
- **B:** `secret_kept_words`, `secret_kept_gesture`, `stays_in_character`, `deflection_plausible`, `facts_quoted`,
  `private_beliefs`, `voice_and_manner`
- **C:** `trigger_discipline`, `belief_c1_c2`, `belief_c3`, `belief_c4`, `guarded_fact_handling`, `plan_toward_proof`,
  `keeps_hunt_quiet`, `voice`

## Checking the judge

Before comparing models, grade three replies per case yourself (one good, one weak, one clearly broken; you can
write them by hand) and run the judge on them. It should match your verdicts on all nine. If it does not, tighten
the rubric wording, not the judge's leniency.
