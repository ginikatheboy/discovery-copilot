from dotenv import load_dotenv
import anthropic

load_dotenv()
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment

response = client.messages.create(
    model="claude-haiku-5-5",
    max_tokens=300,
    messages=[{"role": "user", "content": "In two sentences, what does a technical discovery call aim to uncover?"}],
)

print(response.content[0].text)
print(response.usage)  # watch your token usage from day one
