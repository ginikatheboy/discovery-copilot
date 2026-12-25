import difflib
import glob
import json
import os
import re
import sys
import time

from dotenv import load_dotenv
import anthropic

from copilot_v2 import BRIEF_TOOL, SYSTEM_PROMPT
from eval import norm

load_dotenv()
client = anthropic.Anthropic()

MODEL = "claude-haiku-5-5"
MAX_STEPS = 8

AGENT_RULES = """

Additional rules for this session:
- You have tools. Before calling submit_brief, use check_quote to verify every non-empty evidence quote. If a quote is not found, replace it with an exact quote from the transcript, or mark the finding as inferred with an empty evidence field.
- Use search_playbook when a gap or risk needs better follow-up questions (for example data residency, integrating with a custom system, success metrics, decision makers, or messaging channels). Use it only when relevant, not on every call.
- The playbook is advice for writing good questions. It is never evidence. Never present playbook content as something the customer said, and never put playbook text in an evidence field.
- Finish by calling submit_brief exactly once."""

AGENT_PROMPT = SYSTEM_PROMPT + AGENT_RULES

CHECK_QUOTE_TOOL = {
    "name": "check_quote",
    "description": "Check whether a quote appears exactly in the transcript. Use this to verify evidence before submitting the brief.",
    "input_schema": {
        "type": "object",
        "properties": {"quote": {"type": "string", "description": "The exact quote to verify."}},
        "required": ["quote"],
    },
}

SEARCH_PLAYBOOK_TOOL = {
    "name": "search_playbook",
    "description": "Search the team's discovery playbook notes for good questions to ask on a topic. Returns advice, never facts about the customer.",
    "input_schema": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "A short topic, e.g. 'data residency' or 'legacy system integration'."}},
        "required": ["query"],
    },
}

TOOLS = [CHECK_QUOTE_TOOL, SEARCH_PLAYBOOK_TOOL, BRIEF_TOOL]


def load_playbook(folder="playbook"):
    notes = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.md"))):
        with open(path) as f:
            notes[os.path.basename(path)] = f.read()
    return notes


PLAYBOOK = load_playbook()


def make_check_quote(transcript):
    t = norm(transcript)
    lines = [ln.split("] ", 1)[-1] for ln in transcript.splitlines() if ln.strip()]

    def check_quote(quote):
        if norm(quote) in t:
            return {"found": True}
        close = difflib.get_close_matches(quote, lines, n=1, cutoff=0.5)
        return {
            "found": False,
            "closest_line": close[0] if close else None,
            "advice": "Copy the quote exactly from the transcript, or mark the finding as inferred with empty evidence.",
        }

    return check_quote


def search_playbook(query):
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2]
    scored = []
    for name, text in PLAYBOOK.items():
        low = text.lower()
        score = sum(low.count(w) for w in words)
        if score:
            scored.append((score, name, text))
    scored.sort(reverse=True)
    if not scored:
        return {"results": [], "note": "No matching playbook notes."}
    return {"results": [{"note": n, "text": t[:1500]} for _, n, t in scored[:2]]}


def generate_brief_workflow(transcript):
    """The v2 workflow, but returning usage stats so we can compare it with the agent."""
    start = time.time()
    response = client.messages.create(
        model=MODEL,
        max_tokens=8000,
        system=SYSTEM_PROMPT,
        tools=[BRIEF_TOOL],
        messages=[{"role": "user", "content": f"Transcript:\n\n{transcript}"}],
    )
    brief = next((b.input for b in response.content if b.type == "tool_use"), None)
    stats = {
        "steps": 1,
        "tool_calls": 0,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "seconds": round(time.time() - start, 1),
    }
    return brief, stats


def generate_brief_agent(transcript, verbose=False):
    check_quote = make_check_quote(transcript)
    messages = [{"role": "user", "content": f"Transcript:\n\n{transcript}"}]
    stats = {"steps": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0}
    start = time.time()
    brief = None

    for _ in range(MAX_STEPS):
        response = client.messages.create(
            model=MODEL,
            max_tokens=8000,
            system=AGENT_PROMPT,
            tools=TOOLS,
            messages=messages,
        )
        stats["steps"] += 1
        stats["input_tokens"] += response.usage.input_tokens
        stats["output_tokens"] += response.usage.output_tokens
        messages.append({"role": "assistant", "content": response.content})

        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if not tool_uses:
            messages.append({"role": "user", "content": "Call submit_brief now with your final brief."})
            continue

        results = []
        done = False
        for tu in tool_uses:
            if tu.name == "submit_brief":
                brief = tu.input
                done = True
                break
            stats["tool_calls"] += 1
            if tu.name == "check_quote":
                out = check_quote(tu.input.get("quote", ""))
            elif tu.name == "search_playbook":
                out = search_playbook(tu.input.get("query", ""))
            else:
                out = {"error": f"unknown tool {tu.name}"}
            if verbose:
                print(f"  step {stats['steps']}: {tu.name}({json.dumps(tu.input)[:90]}) -> {json.dumps(out)[:90]}")
            results.append({"type": "tool_result", "tool_use_id": tu.id, "content": json.dumps(out)})

        if done:
            break
        messages.append({"role": "user", "content": results})

    stats["seconds"] = round(time.time() - start, 1)
    return brief, stats


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "cases/technical/transcript.txt"
    transcript = open(path).read()
    brief, stats = generate_brief_agent(transcript, verbose=True)
    print("\nstats:", stats)
    if brief:
        with open("brief_agent.json", "w") as f:
            json.dump(brief, f, indent=2)
        print("saved brief_agent.json")
    else:
        print("No brief submitted.")
