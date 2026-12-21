# Assembly mode: functional decision profiles

[Español](modo-asamblea.md)

## What it is and when to use it

Assembly mode is a procedure for difficult VIE decisions where the available evidence is not enough to decide with a single measurement. Use it for a UX judgment with contradictory signals, a security or data-loss risk, an ambiguous requirement, or a high-impact architecture, domain, or product decision. Do not use it for routine changes where a test, screenshot, or measurement resolves the question, and do not use it to replace tests, OpenCodeReview, human review, or maintainer approval.

The operational rule lives in `AGENTS.md`. This document explains the full procedure, the minutes template, and how to evaluate whether the change improves decisions. The research report behind the decision is issue #267: it reviews the literature on multi-agent debate, profile diversity, and compute budgets.

The assembly does not assign invented "personalities." It assigns **functional profiles**: three seats with a mandate, an evidence standard, and a failure they must watch. The diversity it seeks is diversity of criteria and mandate, not adjectives, protected characteristics, or psychological archetypes. Three instances of the same model with the same prompt tend to share biases; changing answer style does not remove that correlation.

## Actors and terms

- **Maintainer**: makes the final decision; receives the escalation when the assembly has no majority or the risk is high. Only the maintainer approves merges or irreversible actions.
- **Coordinator**: prepares the common package, assigns seats, hides initial votes, moderates the exchange, and records minutes. Does not impose a position or vote on behalf of the seats.
- **Seat (worker)**: answers independently with an assigned functional profile. Does not see another seat's draft or vote before round 0.
- **Common package**: the same question, the same options (in randomized order), the same success criteria, constraints, and verifiable evidence for every seat.
- **Blind evaluator**: a person or mechanism that scores the outcome without knowing the experimental arm or the seats' identities. Used only in the evaluation pilot.

## Protocol diagram

```mermaid
flowchart TD
  A["Coordinator defines decision, options, rubric, and common package"] --> B["Assigns three functional profiles and hides votes between seats"]
  B --> C1["Seat 1: affected person or user"]
  B --> C2["Seat 2: risk and security"]
  B --> C3["Seat 3: operations and maintenance"]
  C1 --> D["Independent round 0: vote, confidence, evidence, counterargument, falsifier"]
  C2 --> D
  C3 --> D
  D --> E["Anonymized exchange: 1 or 2 rounds"]
  E --> F["Independent final vote with confidence and brief rationale"]
  F --> G{"Majority 2 of 3 with no unanswered material evidence?"}
  G -- "Yes" --> H["Coordinator integrates the decision and records minutes"]
  G -- "No: tie, three alternatives, substantive disagreement, or high risk" --> I["Escalate to maintainer with all three positions and evidence"]
  I --> H
  H --> J["Merge or irreversible action still requires maintainer approval"]
```

## Functional seats

| Seat | Mandate | Evidence it must provide | Failure it watches |
|---|---|---|---|
| **1. Affected person or user** | Represent the person living the decision: resident, guard, administration, or support, as applicable | Concrete usage scenario, steps, impact on clarity, accessibility, and flow; in VIE, impact on real roles and available languages | Unnecessary friction, confusing messages, loss of access or data |
| **2. Risk and security** | Protect data integrity, permissions, authentication, irreversible actions, and abuse resistance | Concrete threat, affected asset, exploitation condition, reversibility, and compensating control | Treating external actions, personal data, or merges as reversible |
| **3. Operations and maintenance** | Care for complexity, deployment, migrations, cost, support, and ability to remove the change | Required migration, tests, impact on `docs/`, wiki, i18n, and runbooks; maintenance cost and reversal plan | Changes that are hard to deploy, document, operate, or maintain |

For architecture, research, or domain decisions, one seat may be replaced with a domain expert profile, as long as all three profiles remain functionally distinct and are not three copies of the same role.

### Devil's advocate for high-risk decisions

For high-risk decisions, the coordinator may assign seat 3 or a rotating fourth seat the **devil's advocate** mandate: formulate the best possible argument against the leading option and the scenario that would make it fail. This is not a "negative" personality, not a blocking vote, and does not replace the three functional seats. Its challenge must be answered with evidence before closing the decision; if material evidence remains unanswered, escalate to the maintainer.

## Step-by-step protocol

1. **Prepare the common package.** The coordinator writes the decision in one sentence, the options in randomized order, the success criteria and evaluation rubric, constraints, and available evidence with verifiable links or paths (files, tests, screenshots, measurements, documentation). It contains no secrets, credentials, or unnecessary personal data. All three seats receive exactly the same package.
2. **Assign seats and isolate contexts.** Each seat works in its own context and does not see another seat's draft, notes, or vote. The coordinator does not filter a position before round 0.
3. **Independent round 0.** Each seat delivers:
   - vote: **confirm**, **reject**, or **alternative**;
   - informative confidence from 0 to 100;
   - reasons and verifiable evidence supporting them;
   - the strongest counterargument against its own position;
   - what information or result would change its vote (falsifier).
4. **Structured exchange.** The coordinator shares anonymized positions (without names) and opens at most one or two rounds. Each seat must answer the strongest argument against its position, correct factual errors, and state whether it maintains, changes, or qualifies its vote. There is no hierarchy or leader who closes the discussion. New claims without evidence or without marking uncertainty are not allowed.
5. **Independent final vote.** Each seat votes again with confidence and a brief rationale after reading the exchange. Confidence is informative: it does not replace the majority unless a pilot shows it is calibrated.
6. **Decide and record.** The coordinator applies the decision rule, integrates the outcome, and records minutes in the issue or PR (or a linked document). Evidence — files, tests, measurements, documentation — weighs more than rhetoric. An intuition may be recorded as an intuition, but does not count as favorable proof.

## Decision rule and escalation

- **Majority 2 of 3** seats, with no unanswered material evidence, lets the coordinator integrate the decision.
- **Escalate to the maintainer** for a 1-1-1 tie, three different alternatives, substantive disagreement, a dissent with material evidence that was not answered, or a high-risk decision.
- Also escalate if the change is irreversible, affects security, permissions, or personal data, or is a merge. In those cases the panel is **advisory**: maintainer approval is not delegated and no merge is made by votes.
- If the maintainer has already decided or requested a concrete action, the assembly cannot replace that instruction; it may provide evidence to execute it better or to surface a new risk.

## Common package template

```markdown
## Decision
<One-sentence question the seats must answer.>

## Options (randomized order)
1. <Option A>
2. <Option B>
3. <Option C if any>

## Success criteria and rubric
- <Observable criterion 1>
- <Observable criterion 2>

## Constraints and scope
- <What cannot change, deadlines, compatibility, languages, roles.>

## Common evidence
- <Path or link to file/test/screenshot/measurement, with what it shows.>
- <Missing data or known uncertainties.>

## Falsifier
- <What observation or test would change the decision.>
```

## Minutes template

```markdown
## Assembly minutes: <short decision>

- Date (UTC):
- Issue/PR:
- Coordinator:
- Decision and options presented (randomized order):
- Common package (links/paths and freeze date):
- Seats and assigned profiles (no unnecessary personal data):
  - Seat 1 — affected person or user:
  - Seat 2 — risk and security:
  - Seat 3 — operations and maintenance:
  - Devil's advocate (if applicable):

### Round 0
- Seat 1: vote / confidence / evidence / counterargument / falsifier
- Seat 2: vote / confidence / evidence / counterargument / falsifier
- Seat 3: vote / confidence / evidence / counterargument / falsifier

### Exchange
- Rounds held: <0, 1, or 2>
- Key arguments and factual corrections:
- Unanswered material evidence:

### Final vote
- Seat 1: vote / confidence / brief rationale
- Seat 2: vote / confidence / brief rationale
- Seat 3: vote / confidence / brief rationale
- Outcome: <majority 2 of 3 / escalation to maintainer>
- Maintainer decision (if escalated):
- Unresolved dissent:
- Approximate time and cost (turns or tokens if measured):
```

## Privacy, evidence, and cost

- The assembly does not replace tests, OpenCodeReview, or human review; the panel is used only when a decision cannot be resolved with a single measurement.
- Do not share secrets, credentials, production data, or unnecessary personal data in the common package. If a screenshot contains personal data, redact it or describe it in a verifiable way.
- Seats must cite files, lines, tests, or measurements when available. Lack of evidence is declared.
- The coordinator records approximate cost (turns, time, or tokens) so evaluation can compare at equal budget and detect when an assembly is not worth its cost.
- This protocol does not claim that profile diversity improves accuracy. The literature shows that diversity of hypotheses, criteria, and methods can help, but also that the same model under different framings shares errors and that debate by itself does not beat voting at equal compute. The full report and references are in issue #267.

## How to evaluate whether it improves decisions

The pilot starts when a small bank of evaluable decisions exists. It does not expose or use production: it uses past decisions or representative synthetic cases from UX, permissions, migrations, languages, data handling, or package delivery. The current state is **protocol adopted, pilot pending**; no empirical improvement is claimed until measured.

- **Question:** for VIE decisions with incomplete or contradictory evidence, does the panel with functional profiles and the complete protocol produce better decisions than the current homogeneous panel or three independent samples at equal budget?
- **Bank:** 20 to 40 cases with predefined success criteria or blind evaluation by at least two reviewers; rubric and inter-evaluator disagreement documented; test cases are not used to tune prompts.
- **Comparison arms:**
  - A: one agent with the same evidence.
  - B: current panel of three homogeneous workers with the same prompt.
  - C: three functional profiles without exchange, voting only.
  - D: three functional profiles with the complete protocol (round 0 + exchange + final vote).
  - E: three independent samples of the same model with majority voting (sampling control).
  - F (optional): profiles using different models or providers when cost and availability allow it.
- **Metrics:** accuracy against the success criterion; dangerous-error rate (approving something that should be rejected); calibration when confidence is used; tie and escalation rate; time, tokens, and cost per decision; stability across runs. Report variability, not just averages; with few cases present the result as a pilot.
- **Anti-bias:** randomize option order; hide the experimental arm and seat identities from the evaluator; use the same evidence package and token budget (or declare the difference); avoid evaluating with the same model that generated the answer when possible; predefine the primary metric and adoption criterion; record failures too.
- **Adoption criterion:** modify the `AGENTS.md` protocol only if the diversified mode shows a consistent advantage over the current panel and the sampling control at equal cost, or reduces dangerous errors without disproportionately worsening cost. If the only benefit is more varied opinions or better exploration, use it as an exploration mode but do not present it as an accuracy improvement.

This is the first implementation step for #267: the protocol and templates are available for upcoming assemblies, and the pilot will run when the labeled bank exists.
