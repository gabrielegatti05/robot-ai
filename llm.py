from ollama import AsyncClient
from mcp_robottino import client_mcp

client = AsyncClient(host="http://localhost:11434")

async def genera_risposta(message: str) -> str:
    async with client_mcp.connetti() as (ollama_tools, mcp_client):
        messages = [{"role": "user", "content": message}]

        response = await client.chat(
            model="qwen3.5:9b",
            messages=messages,
            think=False,
            options={"num_predict": 512},
            tools=ollama_tools,
        )
        
        messages.append(response.message)

        nomi_consentiti = {
            definizione["function"]["name"]
            for definizione in ollama_tools
        }

        if response.message.tool_calls:
            for tool in response.message.tool_calls: 
                if tool.function.name in nomi_consentiti: 
                    result = await mcp_client.call_tool(
                        tool.function.name,
                        tool.function.arguments,
                    )
                    messages.append({'role': 'tool', 'tool_name': tool.function.name, 'content': str(result)})