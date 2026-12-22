from dotenv import load_dotenv
import anthropic

load_dotenv()
client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are a technical discovery copilot for a solutions team that helps customers adopt Claude.

You will receive a transcript of a customer discovery call. Produce a discovery brief with these sections:

1. Customer problem (in the customer's own terms, and what is still unclear)
2. Stakeholders (who is mentioned, their role, and whether they were on the call)
3. Stated requirements
4. Contradictions or gaps in what the customer said
5. Risks (security, compliance, data, adoption)
6. Follow-up questions for the next call (prioritised, most important first)
7. Suggested approach (a high-level architecture and why, with tradeoffs)

Rules:
- Only state facts that appear in the transcript. Mark anything you infer as "inferred".
- If the customer has not said something, say it is unknown. Do not guess.
- Be concise. Write for a busy account executive."""

def run(transcript_path="transcript.txt"):
    with open(transcript_path) as f:
        transcript = f.read()

    response = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=8000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Transcript:\n\n{transcript}"}],
    )

    if response.stop_reason == "max_tokens":
        print("WARNING: output was truncated. Raise max_tokens.\n")
    print("thinking tokens:", response.usage.output_tokens_details.thinking_tokens)

    text = "".join(b.text for b in response.content if b.type == "text")
    print(text)
    print("\n---", response.usage.input_tokens, "in /", response.usage.output_tokens, "out")

if __name__ == "__main__":
    run()
