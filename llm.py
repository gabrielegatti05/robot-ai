from ollama import AsyncClient
from mcp_robottino import client_mcp

client = AsyncClient(host="http://localhost:11434")

async def genera_risposta(message: str) -> str:
    ollama_tools = await client_mcp.main()

    response = await client.chat(
        model="qwen3.5:9b",
        messages=[{"role": "user", "content": message}],
        think=False,
        options={"num_predict": 512},
        tools=ollama_tools,
    )
    return response.message.content