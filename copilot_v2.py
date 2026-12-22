import json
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
- Give at most 6 follow-up questions, most important first.
- In customer_problem, describe only problems the customer actually stated. If none were stated, say so plainly.
- Compare facts stated by different speakers (numbers, counts, dates, how things work). If two speakers disagree, or one corrects an earlier statement, report it as a 'contradiction' finding. The evidence field must be ONE exact quote; describe the other statement in the text field.
- Only create a finding when there is something real to report. Never create a finding just to say that nothing was found.
- When a finding is about what an absent person wants or decided, name the person who reported it (for example, 'Devon says the CEO wants March'). Never present a second-hand report as the absent person's own statement, and never upgrade it to a fixed fact. Use the speaker's own strength of wording: 'wants' is not 'fixed' or 'set'."""


def generate_brief(transcript):
    response = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=8000,
        system=SYSTEM_PROMPT,
        tools=[BRIEF_TOOL],
        messages=[{"role": "user", "content": f"Transcript:\n\n{transcript}"}],
    )
    return next((b.input for b in response.content if b.type == "tool_use"), None)


def run(transcript_path="transcript.txt"):
    transcript = open(transcript_path).read()
    brief = generate_brief(transcript)
    if brief is None:
        print("No tool call returned.")
        return
    with open("brief.json", "w") as f:
        json.dump(brief, f, indent=2)
    print("saved brief.json")


if __name__ == "__main__":
    run()
