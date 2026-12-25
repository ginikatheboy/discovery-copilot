# Discovery Copilot

**A tool-using Claude agent that turns a messy customer discovery call into a brief where every claim is backed by a quote, then proves how trustworthy that brief is.**

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Claude API](https://img.shields.io/badge/Claude-API%20%7C%20Tool%20Use%20%7C%20Agent%20Loop-D97757)
![Evals](https://img.shields.io/badge/Evals-4%20cases%20%C2%B7%20100%25%20pass-2EA44F)
![Demo](https://img.shields.io/badge/Demo-Streamlit-FF4B4B?logo=streamlit&logoColor=white)

---

## Overview

Solutions teams run technical discovery calls, then have to turn a rambling transcript into something an account executive can act on: who decides, what is unknown, what contradicts what, what to ask next.

**Discovery Copilot** is a Claude agent built on the Anthropic Python SDK. It reads a transcript, and before it submits its brief it **verifies its own evidence** with a `check_quote` tool and consults a playbook of discovery questions with a `search_playbook` tool. Every finding must carry an **exact quote** from the call, or be flagged as an inference. That one rule makes the output checkable by code.

I built it in three layers:

1. **An agent** (`agent_v3.py`): a tool loop where Claude decides what to verify and look up.
2. **A single-call workflow baseline** (`copilot_v2.py`): the simplest thing that could work, kept as a control.
3. **An evaluation framework**: hand-written test calls, deterministic checks, multi-run reliability scoring, and an LLM judge with bias controls. This is how I tested whether the agent earned its extra cost.

> All customers and transcripts are fictional. Company and person names are invented.

---

## Demo

A Streamlit app lets you pick a sample call (or paste your own), run the agent, and watch it work: each tool call as it happens, then the brief with every quote re-verified against the transcript, and the automated eval score.

![Agent tool trace and metrics](docs/demo-agent-trace.png)

![Verified brief with evidence](docs/demo-brief.png)

```bash
streamlit run demo_app.py
```

---

## Key Results

| Metric | Result |
|---|---|
| Test cases | 4 hand-written calls (messy, clean control, technical, vague) |
| Deterministic checks passed | **100%** across 4 cases x 3 runs |
| Agent vs single-call baseline (checks) | Both 100%. The agent used **3.4x the input tokens**, +17% latency |
| LLM judge, order-swapped | Position bias found: the second option won **6 of 8** trials |
| A/A control (baseline vs baseline) | Judge picked a "winner" in **3 of 4** cases, so run-to-run noise is larger than the agent/baseline gap |
| Takeaway | The agent works and passes every check, but on these tests it did not beat the cheaper baseline. In production I would default to the baseline and use the agent where verification matters most |

---

## Architecture

```mermaid
flowchart LR
    T[Call transcript] --> A[Agent v3<br/>tool loop]
    T --> W[Baseline v2<br/>1 Claude call]

    A <-->|verify evidence| CQ[check_quote]
    A <-->|question ideas| PB[search_playbook<br/>markdown notes]

    A --> B[Structured brief<br/>submit_brief]
    W --> B

    B --> E[Deterministic checks<br/>eval.py]
    B --> J[LLM judge<br/>order-swapped + A/A control]

    E --> R[Per-case reliability<br/>run_eval.py]
    J --> R
    B --> D[Streamlit demo<br/>demo_app.py]
```

### The brief

Each brief is a structured object submitted through a `submit_brief` tool:

- `customer_problem`: only problems the customer actually stated
- `stakeholders`: name, role, and whether they were **on the call**
- `findings`: category (requirement, contradiction, risk, gap), text, an `inferred` flag, and an exact `evidence` quote
- `followup_questions`: at most 6, most important first
- `suggested_approach`

### Agent v3 vs baseline v2

| | Agent v3 | Baseline v2 |
|---|---|---|
| Control flow | Model decides which tools to call | Fixed in code |
| Tools | `check_quote`, `search_playbook`, `submit_brief` | `submit_brief` |
| Model calls per run | up to 8 (typically 2 to 3) | 1 |
| Purpose | Self-verify quotes, use the playbook for sharper questions | Fast, cheap, easy to test |

`check_quote` confirms a quote exists in the transcript and returns the closest line if it doesn't. `search_playbook` searches a small folder of discovery notes (data residency, legacy-system integration, success metrics, decision makers, messaging channels). The playbook is advice for writing questions. It is never allowed to be used as evidence.

The agent's behaviour is not fixed: on the same call it used the playbook in one run and skipped it in another. That is exactly why it needs evals.

---

## Evaluation Framework

### Test cases

| Case | Purpose | Planted traps |
|---|---|---|
| `eko` | Messy, realistic call | 500 vs 180-200 tickets, 2 vs 3 WhatsApp agents, unseen legal memo, absent MD, unknown API, failed past chatbot |
| `clean` | Control: nothing is wrong | Must report **zero** contradictions and invent nothing |
| `technical` | Fast-talking CTO | 2M vs 20M events slip, hard SOC 2 requirement, second-hand CEO deadline, absent security approver |
| `vague` | Low-engagement owner | Timeline contradiction, refused budget, unclear authority, unnamed software, vague goal |

### Deterministic checks (free to re-run)

| Check | What it catches |
|---|---|
| Quotes are grounded | Evidence quotes that don't appear in the transcript |
| Stated findings carry evidence | Claims presented as said, with nothing behind them |
| Off-call people marked absent | An absent decision-maker treated as present |
| Planted traps caught | Missed contradictions and requirements |
| Second-hand attribution | "Devon says the CEO wants March" must not become "the CEO set March" |
| Forbidden words | Invented currency or guessed product names |
| Contradiction cap | Invented contradictions on the clean control |
| No invented numbers | Figures in stated claims that never appeared in the call |
| At most 6 questions | Padding |

### Reliability, not one lucky run

`run_eval.py` runs every case N times and reports the average score plus every **flaky** check, because model output varies between runs.

### LLM judge

Follow-up question quality can't be checked by code, so `judge.py` and `judge2.py` use a stronger model (Sonnet) to compare question sets blind on five criteria: critical unknowns, specificity, prioritisation, non-redundancy and grounding. Two controls guard against a bad judge:

- **Order swap:** every pair is judged both ways, and a verdict only counts if it survives the swap.
- **A/A control:** the baseline is compared against *another run of itself*. If the judge declares clear winners there, its "wins" are mostly noise.

---

## Results

### Agent vs baseline (average per run, 4 cases x 3 runs)

| | Agent v3 | Baseline v2 |
|---|---|---|
| Checks passed | 100% | 100% |
| Model calls | 2.0 | 1 |
| Tool calls | 11.5 | 0 |
| Input tokens | 8,144 | 2,395 |
| Output tokens | 3,903 | 3,402 |
| Latency | 16.7 s | 14.3 s |

### Per-case checks

| Case | Checks | Score |
|---|---|---|
| clean | 11 | 11.0 / 11 |
| eko | 16 | 16.0 / 16 |
| technical | 14 | 14.0 / 14 |
| vague | 18 | 18.0 / 18 |

### What the judge showed

- **Position bias:** across 8 judged trials, the option shown second won 6. Naive pairwise judging would have been misleading.
- **A/A control:** two runs of the *same* baseline got a clear winner in 3 of 4 cases. Run-to-run variation in question quality is larger than any difference between agent and baseline.
- **Agent vs baseline (order-swapped):** agent 2, baseline 1, inconclusive 1. Not distinguishable from noise.

### Conclusion

On every check I can verify with code, the agent and the baseline are equal, and the agent costs about 3.4x the input tokens. On question quality the comparison is inconclusive at this sample size. So the agent is a working, tested system, but the honest recommendation is to default to the simpler baseline and reserve the agent for cases where self-verification and playbook lookups are worth the cost. The next step is more samples per case, not more tools.

---

## What Went Wrong (and How I Found It)

Most of the value in this project came from debugging the **evaluation**, not only the model.

| Problem | How it showed up | Fix |
|---|---|---|
| Truncated briefs | Output cut off mid-section at exactly `max_tokens`. Reasoning tokens used part of the budget | Check `stop_reason`, raise the limit to 8000 |
| Typography mismatch | Correct quotes failed grounding because the transcript has curly apostrophes and the model returned straight ones | Normalise quotes and dashes before comparing |
| Escape-code false positive | `json.dumps` turned an apostrophe into `\u2019`, which my number check read as the year "2019". It also silently disabled my `₦` check | `ensure_ascii=False` |
| Over-strict number check | "Thirty days" in the call vs "30 days" in the brief, and derived maths like 120 x 30 | Map number words to digits, and check only claims the model says were stated |
| Findings that report nothing | A "contradiction" saying "no contradictions found" | Prompt rule: never create a finding to say nothing was found |
| Second-hand claims upgraded to fact | "Target is March, **set by** the CEO" when the CTO only said the CEO *wants* it | Attribution rule and a dedicated check. The technical case went from 13/14 to **14/14** with no regression elsewhere |
| Biased judge | Second option won 6 of 8 trials | Order swap plus A/A control |

---

## Project Structure

```
discovery-copilot/
├── agent_v3.py          # Agent: tool loop with check_quote and search_playbook
├── copilot_v2.py        # Baseline: one call, structured output, evidence quotes
├── demo_app.py          # Streamlit demo with live tool trace and verified quotes
├── eval.py              # Deterministic checks
├── run_eval.py          # Multi-case, multi-run reliability (agent or baseline)
├── judge.py             # LLM judge (order-swapped pairwise comparison)
├── judge2.py            # Judge with A/A control and playbook-use logging
├── docs/                # Demo screenshots
├── playbook/            # Discovery notes the agent can search
│   ├── data_residency.md
│   ├── legacy_integration.md
│   ├── success_metrics.md
│   ├── decision_makers.md
│   └── channels.md
└── cases/
    ├── eko/             # transcript.txt + expected.json
    ├── clean/
    ├── technical/
    └── vague/
```

---

## Setup

```bash
git clone https://github.com/ginikatheboy/discovery-copilot.git
cd discovery-copilot

python3 -m venv venv
source venv/bin/activate
pip install anthropic python-dotenv streamlit

echo "ANTHROPIC_API_KEY=your-key-here" > .env   # .env is git-ignored
```

## Usage

```bash
# Interactive demo
streamlit run demo_app.py

# Watch the agent work, with a live tool trace
python3 agent_v3.py cases/technical/transcript.txt

# Reliability: all cases, 3 runs each
python3 run_eval.py 3 all agent
python3 run_eval.py 3 all workflow

# LLM judge with A/A control
python3 judge2.py
```

To add a case, create `cases/<name>/transcript.txt` and `cases/<name>/expected.json`.

---

## Limitations

- **Quote checks prove a quote exists, not that it supports the claim.** In one demo run, a finding correctly quoted "we'd love something before the end of next quarter" but added that this was "his own wish, not a formal date". The quote is real, but that interpretation goes beyond it. My checks don't catch this yet. A second model call that checks whether each quote actually supports its finding is the next improvement.
- **Small, hand-written test set.** Four fictional calls. The prompt was tuned while looking at three of them, so 100% overstates real-world performance. The `vague` case was run before any tuning and is the fairest test.
- **One judge model family.** Generator and judge are both Claude models, and the judge may favour its own style.
- **One sample per case in the judge comparison.** Not enough to separate small effects from noise.
- **Keyword checks are crude by design.** They can miss paraphrases and have produced false alarms that I fixed after reading the outputs.

## What I'd Do Next

- Add a "does this quote support this claim?" verification step
- Run many samples per case and compare **absolute** rubric scores, so noise averages out
- Add held-out test cases that are never used for prompt tuning
- Test with anonymised real transcripts
- Trigger the playbook step only when the call touches a relevant topic, instead of leaving it to the model each time
- Add prompt caching for the long system prompt

---

## Author

**Ginika** (Jehohanan Okeke) · Computer Engineering, University of Lagos
GitHub: [ginikatheboy](https://github.com/ginikatheboy) · LinkedIn: [okeke-jehohanan-a46365120](https://linkedin.com/in/okeke-jehohanan)

Built with Claude's help as a pair-programmer. Every result above comes from running the code in this repo.
