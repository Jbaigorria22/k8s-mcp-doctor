"""
Etapa 4: servidor MCP que expone el diagnóstico como una herramienta (tool) para un LLM.
Transporte stdio: stdout está reservado para los mensajes del protocolo. Por eso acá NO hay print().
"""

import logging
import sys

from mcp.server.mcpserver import MCPServer

# Reutilizamos la lógica de la Etapa 3: no se reescribe, se importa.
from diagnostico import conectar, diagnosticar_contenedor

# Los mensajes internos van a stderr, nunca a stdout.
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("k8s-doctor")

mcp = MCPServer("k8s-doctor")


@mcp.tool()
def listar_pods_con_errores(namespace: str = "lab-roto") -> dict:
    """
    Lista los pods con problemas de un namespace de Kubernetes.

    Para cada pod roto devuelve: nombre, fase, síntoma actual, cantidad de reinicios
    y cómo terminó la última vez (última caída, con su exit code).
    Usá esta herramienta primero para saber qué pods investigar.
    """
    try:
        api = conectar()
        pods = api.list_namespaced_pod(namespace).items
    except Exception as e:
        log.error("Fallo al consultar el clúster: %s", e)
        return {
            "error": f"No pude consultar el clúster: {type(e).__name__}: {e}",
            "sugerencia": "Verificá que Docker y el clúster kind estén levantados (kubectl get nodes).",
        }

    rotos = []
    for pod in pods:
        for cs in pod.status.container_statuses or []:
            problema = diagnosticar_contenedor(cs)
            if problema:
                rotos.append({"pod": pod.metadata.name, "fase": pod.status.phase, **problema})

    log.info("Revisados %d pods en '%s', %d con errores", len(pods), namespace, len(rotos))
    return {"namespace": namespace, "pods_revisados": len(pods), "pods_con_errores": rotos}


if __name__ == "__main__":
    log.info("Servidor MCP k8s-doctor iniciado (stdio)")
    mcp.run(transport="stdio")
