"""
Etapa 4: servidor MCP que expone el diagnóstico como una herramienta (tool) para un LLM.
Transporte stdio: stdout está reservado para los mensajes del protocolo. Por eso acá NO hay print().
"""

import logging
import sys

from kubernetes.client.rest import ApiException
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


@mcp.tool()
def obtener_eventos_del_pod(nombre_pod: str, namespace: str = "lab-roto") -> dict:
    """
    Devuelve los eventos de Kubernetes de un pod (la sección Events de `kubectl describe pod`).

    Sirve para causas de infraestructura: imagen inexistente (ErrImagePull), falta de
    recursos (FailedScheduling), volúmenes (FailedMount) o reinicios (BackOff).
    Usala cuando el contenedor NO llegó a arrancar, por ejemplo con ImagePullBackOff.
    El nombre del pod tiene que ser exacto: obtenelo con listar_pods_con_errores.
    """
    try:
        api = conectar()
        eventos = api.list_namespaced_event(
            namespace,
            field_selector=f"involvedObject.kind=Pod,involvedObject.name={nombre_pod}",
        ).items
    except Exception as e:
        log.error("Fallo al leer eventos: %s", e)
        return {"error": f"No pude leer los eventos: {type(e).__name__}: {e}"}

    if not eventos:
        return {
            "pod": nombre_pod,
            "eventos": [],
            "nota": "Sin eventos. Puede que el nombre no coincida o que hayan expirado (duran 1 hora).",
        }

    # Ordenar del más viejo al más nuevo, como en el describe.
    eventos.sort(key=lambda ev: str(ev.last_timestamp or ev.event_time or ev.metadata.creation_timestamp))
    return {
        "pod": nombre_pod,
        "eventos": [
            {"tipo": ev.type, "motivo": ev.reason, "mensaje": ev.message, "veces": ev.count or 1}
            for ev in eventos
        ],
    }


@mcp.tool()
def leer_logs_del_pod(nombre_pod: str, namespace: str = "lab-roto", lineas: int = 50) -> dict:
    """
    Lee las últimas líneas de log del contenedor principal de un pod.

    Si el contenedor se reinició, también trae los logs de la ejecución anterior
    (la que se cayó), que es donde suele estar la causa de un CrashLoopBackOff.
    Si el contenedor nunca arrancó (ImagePullBackOff) no hay logs: usá obtener_eventos_del_pod.
    """
    lineas = max(1, min(lineas, 500))  # tope para no inundar el contexto del LLM
    try:
        api = conectar()
        pod = api.read_namespaced_pod(nombre_pod, namespace)
    except Exception as e:
        log.error("Fallo al leer el pod: %s", e)
        return {"error": f"No pude leer el pod: {type(e).__name__}: {e}"}

    contenedor = pod.spec.containers[0].name
    estados = pod.status.container_statuses or []
    reinicios = estados[0].restart_count if estados else 0

    def leer(previo: bool) -> str:
        try:
            texto = api.read_namespaced_pod_log(
                nombre_pod, namespace, container=contenedor, tail_lines=lineas, previous=previo
            )
            return texto or "(el contenedor no escribió nada)"
        except ApiException as e:
            # 400 típico: el contenedor todavía no arrancó o no hay ejecución anterior.
            return f"(logs no disponibles: {e.status} {e.reason})"

    resultado = {
        "pod": nombre_pod,
        "contenedor": contenedor,
        "reinicios": reinicios,
        "logs_actuales": leer(previo=False),
    }
    if reinicios > 0:
        resultado["logs_ejecucion_anterior"] = leer(previo=True)
    return resultado


if __name__ == "__main__":
    log.info("Servidor MCP k8s-doctor iniciado (stdio)")
    mcp.run(transport="stdio")
