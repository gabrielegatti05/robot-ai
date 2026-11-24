from ollama import AsyncClient
from mcp_robottino import client_mcp
from mcp.types import TextContent 

client = AsyncClient(host="http://localhost:11434")
system_prompt = "You are the brain of a little robot; you will need to issue commands based on the input you receive and what you are asked to do."

async def genera_risposta(message: str) -> str:
    async with client_mcp.connetti() as (ollama_tools, mcp_client):
        messages = [{
            "role": "system",
            "content": system_prompt
        },{
            "role": "user", 
            "content": message
        }]

        nomi_consentiti = {
            definizione["function"]["name"]
            for definizione in ollama_tools
        }

        while True: 
            response = await client.chat(
                model="qwen3.5:9b",
                messages=messages,
                think=False,
                options={"num_predict": 512},
                tools=ollama_tools,
            )
                    
            messages.append(response.message)

            if response.message.tool_calls:
                for tool in response.message.tool_calls: 
                    if tool.function.name in nomi_consentiti: 
                        result = await mcp_client.call_tool(
                            tool.function.name,
                            tool.function.arguments,
                        )
                        
                        testi = []
                        
                        for blocco in result.content: 
                            if isinstance(blocco, TextContent):
                                testi.append(blocco.text)

                        contenuto = "\n".join(testi) 

                        messages.append({
                            'role': 'tool', 
                            'tool_name': tool.function.name, 
                            'content': contenuto
                        })

                    else: 
                        messages.append({
                            "role": "tool",
                            "tool_name": tool.function.name,
                            "content": (
                                f"Errore: il tool '{tool.function.name}' non è disponibile. "
                                f"Tool disponibili: {', '.join(sorted(nomi_consentiti))}. "
                                "Scegli un tool disponibile se adatto alla richiesta."
                            )
                        })

            else: 
                return response.message.content or ""