# Commonweave Solution Autoresearch

Karpathy-style eval loop for the Commonweave Solution Composer.

It exists because recipes are cheap and reality is rude. The Composer needs a gradebook that catches missing primitives, overclaiming, weak pilots, Western template bias, and consent/safety failures before anything becomes a recommendation.

## What it does

- Defines eval cases for full solution circuits, not single organizations.
- Defines search/composition strategies for improving recipes.
- Scores existing `solution-recipes.json` deterministically.
- Writes daily reports to `C:\Users\simon\.openclaw\workspace\commonweave\solutions\autoresearch\reports\`.

## What it does not do

- No DB writes.
- No LLM calls.
- No public recommendations.
- No mapping or promotion of sensitive groups.
- No claim that a coalition exists just because a recipe is plausible.

## Commands

```powershell
node C:\Users\simon\.openclaw\workspace\commonweave\solutions\autoresearch\score-compositions.js --json
node C:\Users\simon\.openclaw\workspace\commonweave\solutions\autoresearch\run-autoresearch.js
```

## Guardrails

Scores are bias checks, not truth. A useful output is often: “this recipe is missing tenant power, patient capital, and a boring first pilot,” not “launch the thing.”
