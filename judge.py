import json
import sys

from dotenv import load_dotenv
import anthropic

from agent_v3 import generate_brief_agent, generate_brief_workflow
import glob
import os

load_dotenv()
client = anthropic.Anthropic()

JUDGE_MODEL = "claude-sonnet-5-5"
CRITERIA = ["critical_unknowns", "specificity", "prioritisation", "non_redundancy", "grounding"]

score_props = {c: {"type": "integer", "minimum": 1, "maximum": 5} for c in CRITERIA}

JUDGE_TOOL = {
    "name": "submit_judgement",
    "description": "Submit your comparison of the two question sets. Call this exactly once.",
    "input_schema": {
        "type": "object",
        "properties": {
            "a_scores": {"type": "object", "properties": score_props, "required": CRITERIA},
            "b_scores": {"type": "object", "properties": score_props, "required": CRITERIA},
            "winner": {"type": "string", "enum": ["A", "B", "tie"]},
            "reasoning": {"type": "string"},
        },
        "required": ["a_scores", "b_scores", "winner", "reasoning"],
    },
}

JUDGE_PROMPT = """You are a strict evaluator of follow-up questions written after a customer discovery call.

You will see the call transcript and two sets of follow-up questions, A and B. Score each set from 1 (poor) to 5 (excellent) on:
- critical_unknowns: do the questions target the unknowns that most affect whether this deal or project can proceed?
- specificity: are the questions concrete and answerable, not generic?
- prioritisation: are the most important questions first?
- non_redundancy: do the questions avoid overlapping with each other?
- grounding: do the questions avoid assuming facts that were not said on the call?

Rules:
- Do not favour a set because it is longer or appears first.
- Judge only the questions, using the transcript as ground truth.
- Pick a winner (A, B or tie) and explain briefly.
You must call submit_judgement exactly once."""


def format_questions(brief):
    return "\n".join(f"{i + 1}. {q}" for i, q in enumerate(brief["followup_questions"]))


def judge(transcript, questions_a, questions_b):
    response = client.messages.create(
        model=JUDGE_MODEL,
        max_tokens=4000,
        system=JUDGE_PROMPT,
        tools=[JUDGE_TOOL],
        messages=[{
            "role": "user",
            "content": (
                f"Transcript:\n\n{transcript}\n\n"
                f"Question set A:\n{questions_a}\n\n"
                f"Question set B:\n{questions_b}"
            ),
        }],
    )
    return next((b.input for b in response.content if b.type == "tool_use"), None)


def mean(scores):
    return sum(scores[c] for c in CRITERIA) / len(CRITERIA)


def main():
    case_dirs = sorted(d for d in glob.glob("cases/*") if os.path.isdir(d))
    tally = {"agent": 0, "workflow": 0, "tie": 0}
    a_wins = 0
    trials = 0
    agent_means, workflow_means = [], []
    details = []

    for d in case_dirs:
        name = os.path.basename(d)
        transcript = open(f"{d}/transcript.txt").read()
        wf_brief, _ = generate_brief_workflow(transcript)
        ag_brief, _ = generate_brief_agent(transcript)
        if wf_brief is None or ag_brief is None:
            print(f"{name}: skipped (no brief)")
            continue

        wf_q, ag_q = format_questions(wf_brief), format_questions(ag_brief)

        # Trial 1: workflow is A, agent is B. Trial 2: swapped.
        for order in ("wf_first", "agent_first"):
            if order == "wf_first":
                result = judge(transcript, wf_q, ag_q)
                label_a, label_b = "workflow", "agent"
            else:
                result = judge(transcript, ag_q, wf_q)
                label_a, label_b = "agent", "workflow"
            if result is None:
                continue

            trials += 1
            winner = {"A": label_a, "B": label_b, "tie": "tie"}[result["winner"]]
            tally[winner] += 1
            a_wins += result["winner"] == "A"

            scores = {label_a: result["a_scores"], label_b: result["b_scores"]}
            agent_means.append(mean(scores["agent"]))
            workflow_means.append(mean(scores["workflow"]))

            print(f"{name} ({order}): winner = {winner}  "
                  f"[agent {mean(scores['agent']):.1f} vs workflow {mean(scores['workflow']):.1f}]")
            details.append({
                "case": name, "order": order, "winner": winner,
                "reasoning": result["reasoning"],
                "agent_questions": ag_q, "workflow_questions": wf_q,
            })

    if trials:
        print(f"\nTRIALS: {trials}")
        print(f"agent wins: {tally['agent']}, workflow wins: {tally['workflow']}, ties: {tally['tie']}")
        print(f"mean score: agent {sum(agent_means) / len(agent_means):.2f}, "
              f"workflow {sum(workflow_means) / len(workflow_means):.2f}")
        print(f"position bias check: set 'A' won {a_wins} of {trials} trials (50% would be no bias)")
    with open("judge_results.json", "w") as f:
        json.dump(details, f, indent=2)
    print("\nSaved judge_results.json so you can read the pairs yourself.")


if __name__ == "__main__":
    main()
