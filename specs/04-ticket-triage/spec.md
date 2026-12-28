# Spec: Bonus ticket triage

- Feature: Bonus ticket triage (R19–R23)
- Status: Done

## 1. Goal
Help QuickBasket staff classify a customer message consistently and quickly.
The result is structured so it can be read by a person or another program.

## 2. User stories
- As a support staff member, I want one message triaged into a standard ticket shape, so that I can route it consistently.
- As a support staff member, I want urgent, legal, and public complaints escalated, so that they receive human attention.

## 3. Rules
- R19: Return category and priority from R16, language, an optional normalized order ID, a short summary, and whether a human is needed.
- R20: Return order IDs in `QB-####` form; recover an ID from the message when the model omits it.
- R21: Whole-word safety terms force urgent priority and human handling.
- R22: Legal or public-complaint terms force at least high priority and human handling.
- R23: Limit the summary to 120 characters.

## 4. Acceptance criteria
- R19-a: Given a scripted structured result, when triage runs, then it returns all six fields with valid category, priority, and language values.
- R20-a: Given an order ID in a supported message form and no model-provided ID, when triage runs, then the ID is returned as `QB-####`.
- R21-a: Given any safety term as a whole word in any capitalization, when rules are applied, then priority is urgent and a human is needed.
- R21-b: Given a safety term only as part of a longer word, when rules are applied, then it does not trigger escalation.
- R22-a: Given a legal or public-complaint term, when rules are applied, then priority is at least high and a human is needed.
- R23-a: Given a summary longer than 120 characters, when rules are applied, then the returned summary is at most 120 characters and on one line.

## 5. Edge cases
- An invalid or absent extracted order ID is returned as none.
- If safety and legal/public terms both occur, urgent priority takes precedence.
- Existing urgent priority is never lowered by legal/public rules.

## 6. Not included
- Creating or saving tickets from triage results.
- Changing the chat agent, API, or web app.
- Running real-model evals.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| None | Requirements are defined by R19–R23 in the client brief. |

## 8. Change log
- v1 (2026-12-22): first version, checked against R19–R23.
