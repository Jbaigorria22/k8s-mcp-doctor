"""
Etapa 5: agente de diagnóstico con LangGraph + MCP + Bedrock.

El agente es el host MCP: lanza el servidor (../server/servidor.py) por stdio,
descubre sus 3 tools y deja que el LLM decida cuáles usar en un loop.
"""

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_aws import ChatBedrockConverse
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

load_dotenv()  # lee BEDROCK_MODEL_ID y AWS_REGION del archivo .env

# El árbol de troubleshooting del call center, escrito para el LLM.
PROMPT_SISTEMA = """Sos un asistente de diagnóstico de Kubernetes de nivel 1. Solo podés LEER el clúster.

Seguí este árbol:
1. Usá listar_pods_con_errores para ver qué pods tienen problemas.
2. Para cada pod roto, elegí la evidencia según el síntoma:
   - Si el contenedor nunca arrancó (ImagePullBackOff, ErrImagePull, Pending): usá obtener_eventos_del_pod.
   - Si arranca y se cae (CrashLoopBackOff, Error): mirá ultima_caida.
     * OOMKilled o exit code 137: es falta de memoria.
     * Otro exit code: usá leer_logs_del_pod para ver por qué falló la app.
3. Usá siempre el nombre exacto del pod que devolvió listar_pods_con_errores.

Reglas:
- Basate solo en la evidencia que devuelven las herramientas. No inventes.
- Si una herramienta devuelve un error, decilo tal cual.
- Nunca ejecutes cambios: solo proponé la solución y el comando kubectl.

Respondé en español, con este formato para cada pod:
**<pod>**
- Síntoma: ...
- Causa: ...
- Evidencia: (cita textual de eventos, logs o última caída)
- Solución: ...
"""

# Cómo lanzar el servidor MCP: con su propio entorno de uv, en la carpeta server/.
CARPETA_SERVIDOR = Path(__file__).resolve().parent.parent / "server"
SERVIDORES = {
    "k8s-doctor": {
        "command": "uv",
        "args": ["--directory", str(CARPETA_SERVIDOR), "run", "servidor.py"],
        "transport": "stdio",
    }
}


def construir_grafo(llm, tools):
    """El loop del agente: agente -> (¿pidió tools?) -> tools -> agente -> ... -> fin."""
    llm_con_tools = llm.bind_tools(tools)  # el LLM recibe el "menú" de tools

    async def agente(state: MessagesState):
        mensajes = [SystemMessage(PROMPT_SISTEMA)] + state["messages"]
        respuesta = await llm_con_tools.ainvoke(mensajes)
        return {"messages": [respuesta]}

    grafo = StateGraph(MessagesState)
    grafo.add_node("agente", agente)          # nodo que piensa
    grafo.add_node("tools", ToolNode(tools))  # nodo que ejecuta las tools MCP
    grafo.add_edge(START, "agente")
    grafo.add_conditional_edges("agente", tools_condition)  # si pidió tools -> "tools", si no -> fin
    grafo.add_edge("tools", "agente")         # después de usar una tool, vuelve a pensar
    return grafo.compile()


def crear_llm():
    modelo = os.getenv("BEDROCK_MODEL_ID")
    if not modelo:
        sys.exit("Falta BEDROCK_MODEL_ID en el archivo .env (copialo del .env del ISP Support Agent).")
    return ChatBedrockConverse(model=modelo, region_name=os.getenv("AWS_REGION", "us-east-1"), temperature=0)


async def main():
    pregunta = " ".join(sys.argv[1:]) or "Revisá el namespace lab-roto y diagnosticá todos los pods con problemas."

    tools = await MultiServerMCPClient(SERVIDORES).get_tools()
    print(f"Tools descubiertas por MCP: {[t.name for t in tools]}\n")

    app = construir_grafo(crear_llm(), tools)

    # stream_mode="updates": vemos cada paso del loop mientras sucede.
    async for paso in app.astream({"messages": [HumanMessage(pregunta)]}, {"recursion_limit": 25}, stream_mode="updates"):
        for nodo, datos in paso.items():
            for msg in datos["messages"]:
                if nodo == "agente" and msg.tool_calls:
                    for llamada in msg.tool_calls:
                        print(f"-> El agente usa {llamada['name']}({llamada['args']})")
                elif nodo == "tools":
                    print(f"<- {msg.name} respondió ({len(str(msg.content))} caracteres)")
                elif nodo == "agente":
                    print("\n=== DIAGNÓSTICO ===\n")
                    print(msg.text)


if __name__ == "__main__":
    asyncio.run(main())
