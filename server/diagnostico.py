"""
Etapa 3: diagnóstico de pods con la librería oficial de Kubernetes.
Hace lo mismo que `kubectl get pods`, pero mirando el estado de cada contenedor.
"""

from kubernetes import client, config

NAMESPACE = "lab-roto"


def conectar() -> client.CoreV1Api:
    """Paso 1 del árbol: verificar identidad. Lee ~/.kube/config con el contexto del lab."""
    config.load_kube_config(context="kind-k8s-doctor")
    return client.CoreV1Api()


def diagnosticar_contenedor(cs):
    """
    Recibe el estado de un contenedor (container status).
    Devuelve None si está sano, o un diccionario con el problema.
    """
    sintoma = None

    # Esperando: ImagePullBackOff, CrashLoopBackOff, etc.
    if cs.state.waiting:
        sintoma = cs.state.waiting.reason
    # Terminado con error: Error, OOMKilled
    elif cs.state.terminated and cs.state.terminated.exit_code != 0:
        sintoma = cs.state.terminated.reason

    # La última caída: acá está la diferencia entre un crash y un OOM.
    ultima_caida = None
    if cs.last_state.terminated:
        t = cs.last_state.terminated
        ultima_caida = f"{t.reason} (exit code {t.exit_code})"

    if sintoma is None and cs.ready:
        return None  # contenedor sano

    return {
        "sintoma": sintoma or "NotReady",
        "reinicios": cs.restart_count,
        "ultima_caida": ultima_caida,
    }


def main():
    api = conectar()

    # Paso 2 del árbol: el equivalente a `kubectl get pods -n lab-roto`
    pods = api.list_namespaced_pod(NAMESPACE).items
    print(f"Revisando {len(pods)} pods en '{NAMESPACE}'\n")

    for pod in pods:
        for cs in pod.status.container_statuses or []:
            problema = diagnosticar_contenedor(cs)
            if problema is None:
                continue

            print(f"[X] {pod.metadata.name}")
            print(f"    Fase del pod:  {pod.status.phase}")
            print(f"    Sintoma:       {problema['sintoma']}")
            print(f"    Reinicios:     {problema['reinicios']}")
            print(f"    Ultima caida:  {problema['ultima_caida'] or '-'}")
            print()


if __name__ == "__main__":
    main()
