import glob
import json
import os
import sys
from collections import defaultdict

import agent_v3
from agent_v3 import generate_brief_agent, generate_brief_workflow
from judge import judge, format_questions

# Track playbook use without editing agent_v3.py
playbook_calls = []
_original_search = agent_v3.search_playbook


def _tracked_search(query):
    playbook_calls.append(query)
    return _original_search(query)


agent_v3.search_playbook = _tracked_search

SAMPLES = int(sys.argv[1]) if len(sys.argv) > 1 else 1


def compare(transcript, brief_x, brief_y):
    """Judge both orders. A verdict counts only if it survives the swap."""
    qx, qy = format_questions(brief_x), format_questions(brief_y)
    r1 = judge(transcript, qx, qy)  # x is set A
    r2 = judge(transcript, qy, qx)  # y is set A
    if r1 is None or r2 is None:
        return "error"
    v1 = {"A": "x", "B": "y", "tie": "tie"}[r1["winner"]]
    v2 = {"A": "y", "B": "x", "tie": "tie"}[r2["winner"]]
    if v1 == v2 and v1 != "tie":
        return v1
    return "inconclusive"


def main():
    case_dirs = sorted(d for d in glob.glob("cases/*") if os.path.isdir(d))
    agent_tally = defaultdict(int)
    aa_tally = defaultdict(int)
    details = []

    for d in case_dirs:
        name = os.path.basename(d)
        transcript = open(f"{d}/transcript.txt").read()

        for s in range(SAMPLES):
            wf1, _ = generate_brief_workflow(transcript)
            wf2, _ = generate_brief_workflow(transcript)
            before = len(playbook_calls)
            ag, _ = generate_brief_agent(transcript)
            used = len(playbook_calls) - before

            if wf1 is None or wf2 is None or ag is None:
                print(f"{name}: skipped (missing brief)")
                continue

            # x = agent, y = workflow
            av = compare(transcript, ag, wf1)
            av_label = {"x": "agent", "y": "workflow"}.get(av, av)
            agent_tally[av_label] += 1

            # A/A control: x = second workflow run, y = first workflow run
            aa = compare(transcript, wf2, wf1)
            aa_label = "decided" if aa in ("x", "y") else aa
            aa_tally[aa_label] += 1

            print(f"{name} #{s + 1}: agent vs workflow -> {av_label} "
                  f"(playbook calls: {used}) | A/A control -> {aa_label}")
            details.append({
                "case": name, "sample": s + 1, "agent_vs_workflow": av_label,
                "playbook_calls": used, "aa_control": aa_label,
                "agent_questions": format_questions(ag),
                "workflow_questions": format_questions(wf1),
                "workflow_questions_2": format_questions(wf2),
            })

    print("\nAGENT vs WORKFLOW (verdicts must survive order swap):")
    print("  ", dict(agent_tally))
    print("A/A CONTROL (workflow vs workflow; 'decided' means pure noise got a winner):")
    print("  ", dict(aa_tally))
    with open("judge2_results.json", "w") as f:
        json.dump(details, f, indent=2)
    print("\nSaved judge2_results.json")


if __name__ == "__main__":
    main()
