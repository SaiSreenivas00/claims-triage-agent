# Claims Triage Agent

An LLM agent that reads insurance claim documents, checks them against policy data with tools, and recommends how each claim should be routed, with guardrails, PII redaction and a full audit trail so every decision can be explained.

It works with **OpenAI**, **Anthropic Claude** or a **free local model through Ollama**, switched with one setting, and has an offline mock mode so the tests and CI run without an API key.

> All policies, people and claims in this repo are synthetic. Names, emails, phone numbers (Ofcom drama range) and postcodes are made up.

## The problem

Claims teams spend a lot of time on first-pass triage: reading a claim, finding the policy, checking it is covered, looking for warning signs and deciding who should handle it. Most claims are simple, but every one still needs a person to read it.

This project automates that first pass while keeping a human in control:

- Simple, low-value, covered claims with no warning signs are marked **FAST_TRACK**.
- Anything not covered, risky or unclear is sent to a person, with the reasons written out.
- The model is never allowed to invent policy facts or to decline a claim on its own.

## How it works

```mermaid
flowchart LR
    A[Claim document<br/>form or email] --> B[Redact PII<br/>email, phone, postcode, card]
    B --> C[LLM: extract fields<br/>validated with Pydantic]
    C --> D[LLM agent loop<br/>calls tools step by step]
    D <--> T[(Tools over SQLite<br/>policy, coverage, history,<br/>fraud signals, payout)]
    D --> E[Guardrails<br/>deterministic rule checks]
    E --> F[Decision + reasons<br/>human review flag]
    B & C & D & E --> G[[Audit log<br/>JSONL per run]]
```

1. **Redaction** removes contact and card details before any text leaves the machine. The model does not need them to triage a claim.
2. **Extraction**: the LLM turns a structured form or a free-text email into typed fields. Output is validated with Pydantic, and invalid output is sent back to the model with the error so it can fix it.
3. **Agent loop**: the LLM decides which tools to call (`get_policy`, `check_coverage`, `get_claim_history`, `fraud_signals`, `estimate_payout`) and in what order, then gives a final recommendation. It must call `check_coverage` and `fraud_signals` before it is allowed to finish, and it stops after 8 steps.
4. **Guardrails**: deterministic Python re-checks coverage and risk flags. If the model's route contradicts the tool results (for example fast-tracking a flagged claim, or declining a covered one), the route is corrected and the override is recorded.
5. **Fallback**: if extraction or the agent fails, the claim goes to `STANDARD_REVIEW` for a person, rather than failing silently.
6. **Audit trail**: every model reply, tool call, validation error and override is written to `runs/*.jsonl` with the model name and a hash of the prompts, so any decision can be traced and replayed.

### Routing rules

| Route | When |
|---|---|
| `NOT_COVERED` | Outside the policy period, wrong cover type, or amount not above the excess |
| `REFER_TO_INVESTIGATOR` | Covered, but one or more risk flags |
| `FAST_TRACK` | Covered, no flags, £5,000 or less |
| `STANDARD_REVIEW` | Everything else, and any failure |

Risk flags: `NEW_POLICY` (incident within 30 days of the start date), `LATE_REPORT` (reported more than 30 days after the incident), `NEAR_LIMIT` (90% or more of the cover limit), `FREQUENT_CLAIMS` (2 or more claims in the previous 12 months).

## Design choices

- **LLM proposes, rules decide the limits.** The model handles the messy parts (reading free text, choosing which checks to run, explaining the outcome), and business rules stay in tested Python where they can be reviewed.
- **Provider-agnostic JSON tool protocol** instead of one vendor's function-calling API, so the same loop runs on OpenAI, Claude and local models.
- **Temperature 0 and versioned prompts** for repeatable results.
- **Human in the loop by design**: anything other than `FAST_TRACK` is flagged for human review.

## Quick start

```bash
git clone <this repo> && cd claims-triage-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[all,dev]"

# Offline mock mode, no API key needed
triage run data/claims/CLM-1004.txt
triage eval
pytest
```

### With a real model

```bash
cp .env.example .env   # then fill in your key and model, and load it into your shell

# OpenAI
export OPENAI_API_KEY=...;    triage --provider openai --model <model-name> eval

# Anthropic Claude
export ANTHROPIC_API_KEY=...; triage --provider anthropic --model <model-name> eval

# Free local model with Ollama (https://ollama.com): ollama pull llama3.1
triage --provider ollama --model llama3.1 eval
```

Use a current model name from your provider's model list.

### Docker

```bash
docker build -t claims-triage .
docker run --rm claims-triage                     # runs the evaluation in mock mode
docker run --rm -e OPENAI_API_KEY claims-triage --provider openai --model <model-name> eval
```

## Evaluation

`triage eval` runs all 10 labelled claims in `data/claims` (8 structured forms, 2 free-text emails) and writes a report to `results/eval_<provider>.md`. It measures:

- **Extraction field accuracy**: claim ID, policy ID, claim type, dates and amount against ground truth.
- **Route accuracy** and **risk flag accuracy**.
- **Guardrail overrides**: how often the rules had to correct the model.
- **Average seconds per claim**.

| Run | Extraction accuracy | Final route accuracy | Model's own route correct | Flag accuracy | Avg time per claim |
|---|---|---|---|---|---|
| Mock (rule-based, no LLM) | 80% | 80% | n/a | 100% | <0.1 s |
| **Llama 3.1 8B via Ollama** (local, MacBook Air) | **100%** | **100%** | 70% (7/10) | **100%** | 86 s |

Full reports: [`results/eval_ollama.md`](results/eval_ollama.md), [`results/eval_mock.md`](results/eval_mock.md).

What the results show:

- **The LLM is what makes free-text claims work.** The rule-based mock only reads the fixed form layout and sends both emails to a human; Llama 3.1 extracted every field correctly from the forms *and* the emails.
- **The guardrails earn their place.** On 3 of 10 claims (CLM-1004, CLM-1005, CLM-1007) the model's own route was wrong, and the deterministic checks corrected it, each one recorded in the audit log. The model alone was right 7/10 times; the full system was right 10/10.
- **Errors are recoverable.** The audit logs show the model sometimes sends a step with no tool; the loop returns the error and the model recovers on the next turn.
- **Caveat:** 10 synthetic claims is a small test set. It shows the design works end to end, not production-level accuracy.

## Project structure

```
src/triage/
  pipeline.py    redact -> extract -> agent -> guardrails, with fallbacks
  agent.py       extraction and the tool-calling loop
  tools.py       SQL-backed tools and the business rules
  guardrails.py  deterministic checks on the agent's decision
  redact.py      PII redaction
  audit.py       JSONL audit trail
  llm.py         OpenAI / Anthropic / Ollama / mock providers
  evaluate.py    metrics and report
data/            schema.sql (policies, claims history), claims/, labels.json
tests/           tools, redaction, agent recovery, guardrails, end-to-end
```

## Limitations and next steps

- The data is synthetic and small, and the fraud rules are simple illustrations, not a real fraud model.
- Next: PDF and scanned document input (OCR), a larger labelled set, confidence scores for when to ask a human, and a small web interface for claims handlers.

## Licence

MIT
