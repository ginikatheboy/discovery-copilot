import json
import re
from dotenv import load_dotenv
import anthropic

load_dotenv()
client = anthropic.Anthropic()

BRIEF_TOOL = {
    "name": "submit_brief",
    "description": "Submit the final discovery brief. Call this exactly once.",
    "input_schema": {
        "type": "object",
        "properties": {
            "customer_problem": {"type": "string"},
            "stakeholders": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "role": {"type": "string"},
                        "on_call": {"type": "boolean"},
                    },
                    "required": ["name", "role", "on_call"],
                },
            },
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "category": {
                            "type": "string",
                            "enum": ["requirement", "contradiction", "risk", "gap"],
                        },
                        "text": {"type": "string"},
                        "inferred": {"type": "boolean"},
                        "evidence": {"type": "string"},
                    },
                    "required": ["category", "text", "inferred", "evidence"],
                },
            },
            "followup_questions": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 6,
            },
            "suggested_approach": {"type": "string"},
        },
        "required": [
            "customer_problem", "stakeholders", "findings",
            "followup_questions", "suggested_approach",
        ],
    },
}

SYSTEM_PROMPT = """You are a technical discovery copilot for a solutions team that helps customers adopt Claude.

You will receive a customer discovery call transcript. Analyse it and call the submit_brief tool exactly once.

Rules:
- For every finding, 'evidence' must be an exact quote copied from the transcript (under 25 words).
- If a finding is your own inference rather than something said, set inferred to true and evidence to an empty string.
- Never characterise people's attitudes. Report what was said, not how you think they feel.
- If something was not said, treat it as unknown. Do not guess.
- Give at most 6 follow-up questions, most important first."""

def norm(s):
    return re.sub(r"\s+", " ", s.lower()).strip()

def run(transcript_path="transcript.txt"):
    with open(transcript_path) as f:
        transcript = f.read()

    response = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=8000,
        system=SYSTEM_PROMPT,
        tools=[BRIEF_TOOL],
        messages=[{"role": "user", "content": f"Transcript:\n\n{transcript}"}],
    )

    if response.stop_reason == "max_tokens":
        print("WARNING: output was truncated.")

    brief = next((b.input for b in response.content if b.type == "tool_use"), None)
    if brief is None:
        print("No tool call returned. stop_reason:", response.stop_reason)
        return

    with open("brief.json", "w") as f:
        json.dump(brief, f, indent=2)

    # First automatic check: is every quoted piece of evidence really in the transcript?
    t = norm(transcript)
    bad = [x for x in brief["findings"] if x["evidence"] and norm(x["evidence"]) not in t]
    print(f"{len(brief['findings'])} findings, {len(bad)} with quotes NOT found in transcript")
    for x in bad:
        print("  UNSUPPORTED:", x["evidence"])
    print("tokens:", response.usage.input_tokens, "in /", response.usage.output_tokens, "out")

if __name__ == "__main__":
    run()
