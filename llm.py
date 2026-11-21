from ollama import AsyncClient

client = AsyncClient(host="http://localhost:11434")

async def genera_risposta(message: str) -> str:
    response = await client.chat(
        model="qwen3.5:9b",
        messages=[{"role": "user", "content": message}],
        think=False,
        options={"num_predict": 512}
    )
    return response.message.content