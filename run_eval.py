import glob
import json
import os
import sys
from collections import defaultdict

from eval import run_checks
from agent_v3 import generate_brief_agent, generate_brief_workflow

N = int(sys.argv[1]) if len(sys.argv) > 1 else 3
only = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != "all" else None
mode = sys.argv[3] if len(sys.argv) > 3 else "workflow"

generate = generate_brief_agent if mode == "agent" else generate_brief_workflow

case_dirs = sorted(d for d in glob.glob("cases/*") if os.path.isdir(d))
if only:
    case_dirs = [d for d in case_dirs if os.path.basename(d) == only]

print(f"MODE: {mode}")
overall = []
totals = defaultdict(float)
total_runs = 0

for d in case_dirs:
    name = os.path.basename(d)
    transcript = open(f"{d}/transcript.txt").read()
    expected = json.load(open(f"{d}/expected.json"))

    passes = defaultdict(int)
    scores = []
    n_checks = 0

    for _ in range(N):
        brief, stats = generate(transcript)
        if brief is None:
            continue
        results = run_checks(brief, transcript, expected)
        n_checks = len(results)
        for check, ok in results:
            passes[check] += ok
        scores.append(sum(ok for _, ok in results))
        for k, v in stats.items():
            totals[k] += v
        total_runs += 1

    if not scores:
        print(f"{name}: no successful runs")
        continue

    avg = sum(scores) / len(scores)
    overall.append(avg / n_checks)
    print(f"\n== {name}: {avg:.1f}/{n_checks} average over {len(scores)} runs ==")
    for check, count in sorted(passes.items(), key=lambda x: x[1]):
        if count < len(scores):
            print(f"   FLAKY {count}/{len(scores)} - {check}")

if overall:
    print(f"\nOVERALL: {100 * sum(overall) / len(overall):.0f}% of checks passed")
    r = total_runs
    print(
        f"PER RUN AVERAGE: {totals['steps'] / r:.1f} steps, "
        f"{totals['tool_calls'] / r:.1f} tool calls, "
        f"{totals['input_tokens'] / r:.0f} input tokens, "
        f"{totals['output_tokens'] / r:.0f} output tokens, "
        f"{totals['seconds'] / r:.1f}s"
    )
else:
    print("\nNo cases ran. Check that cases/<name>/ exists with transcript.txt and expected.json.")
