# k8s-mcp-doctor

Asistente de diagnóstico de nivel 1 para Kubernetes: un **agente de IA** que investiga pods con errores, encuentra la causa raíz y propone la solución. **Solo lee el clúster: nunca ejecuta cambios.**

![Demo](docs/demo.gif)

> Salida real de una ejecución contra el laboratorio local, reproducida en la animación.

## Qué problema resuelve

Cuando un pod falla, alguien tiene que correr `kubectl get pods`, después `describe`, después `logs`, e interpretar todo. Este proyecto automatiza ese primer diagnóstico siguiendo el mismo árbol de troubleshooting que usaría una persona de soporte:

1. ¿Qué pods están rotos? → síntoma
2. ¿El contenedor llegó a arrancar?
   - **No** → revisar los **eventos** (por ejemplo, una imagen que no existe)
   - **Sí, y se cae** → revisar **cómo murió la última vez**:
     - `OOMKilled` / exit code 137 → falta de memoria
     - otro exit code → revisar los **logs** de la ejecución anterior

## Arquitectura

```mermaid
flowchart LR
    U[Usuario] --> A
    subgraph agent["agent/ - LangGraph"]
        A[Nodo agente<br/>Claude en Bedrock] -->|pide tools| T[Nodo tools]
        T -->|resultados| A
    end
    T <-->|MCP sobre stdio| S
    subgraph server["server/ - Servidor MCP"]
        S[3 tools de solo lectura]
    end
    S -->|API de Kubernetes| K[(Clúster kind)]
    subgraph infra["infra/ - Terraform"]
        TF[Módulo pod-roto x3]
    end
    TF -->|crea pods rotos| K
```

| Pieza | Tecnología | Qué hace |
|---|---|---|
| `infra/` | Terraform + provider de Kubernetes | Crea un laboratorio reproducible con 3 pods rotos a propósito |
| `server/` | Python + SDK de MCP + cliente oficial de Kubernetes | Expone 3 tools de solo lectura por MCP |
| `agent/` | LangGraph + Amazon Bedrock | Loop ReAct que decide qué tools usar y escribe el diagnóstico |

### Las tools del servidor MCP

| Tool | Equivale a | Cuándo se usa |
|---|---|---|
| `listar_pods_con_errores` | `kubectl get pods` + estado de cada contenedor | Siempre primero |
| `obtener_eventos_del_pod` | `kubectl describe pod` → Events | El contenedor nunca arrancó |
| `leer_logs_del_pod` | `kubectl logs --previous` | El contenedor arranca y se cae |

## Resultados

| Escenario | Causa real | Herramientas que usó el agente | ¿Acertó? |
|---|---|---|---|
| `pod-imagen` (ImagePullBackOff) | Tag de imagen inexistente | listar → eventos | ✅ |
| `pod-crash` (CrashLoopBackOff) | Falta la variable `DB_URL` | listar → logs | ✅ |
| `pod-oom` (CrashLoopBackOff) | Límite de memoria (exit code 137) | listar (la última caída ya alcanzaba) | ✅ |

**3 de 3 diagnósticos correctos** en una ejecución manual. No es una suite de evaluación automatizada (ver *Próximos pasos*).

## Decisiones de diseño

- **No alcanza con mirar la fase del pod.** Un pod en `CrashLoopBackOff` suele tener fase `Running`. El servidor revisa el estado de cada contenedor.
- **El síntoma no alcanza: hace falta la última caída.** `pod-crash` y `pod-oom` muestran el mismo síntoma (`CrashLoopBackOff`). Solo `last_state` los distingue: `Error (exit code 1)` contra `OOMKilled (exit code 137)`.
- **Solo lectura y human-in-the-loop.** El agente propone comandos `kubectl`, pero nunca los ejecuta.
- **Dos root modules de Terraform.** El clúster se crea aparte (kind) y `infra/02-workloads` despliega los pods. Así el provider de Kubernetes nunca intenta conectarse a un clúster que todavía no existe.
- **Deployments con `wait_for_rollout = false`.** Los pods están rotos a propósito, así que Terraform no debe esperar a que funcionen.
- **Entornos separados para el agente y el servidor.** `langchain-mcp-adapters` todavía exige `mcp<2`, y el servidor usa `mcp` 2.x. Como se comunican por el protocolo (stdio) y no compartiendo código, cada uno usa su versión.
- **Errores como datos.** Si el clúster no responde, las tools devuelven un error legible en lugar de romperse, para que el LLM pueda explicarlo.
- **Sin `print()` en el servidor.** Con transporte stdio, stdout transporta los mensajes JSON-RPC; los logs van a stderr.

## Cómo correrlo

### Requisitos
Docker, [kind](https://kind.sigs.k8s.io/), kubectl, Terraform ≥ 1.10, [uv](https://docs.astral.sh/uv/) y credenciales de AWS con acceso a un modelo de Claude en Amazon Bedrock.

### 1. Clúster local
```bash
kind create cluster --name k8s-doctor
```

### 2. Laboratorio de pods rotos
```bash
cd infra/02-workloads
terraform init
terraform apply
kubectl get pods -n lab-roto
```

### 3. (Opcional) Probar el servidor MCP solo
```bash
cd server
uv sync
uv run mcp dev servidor.py   # abre el MCP Inspector
```

### 4. Ejecutar el agente
```bash
cd agent
uv sync
cp .env.example .env         # completar BEDROCK_MODEL_ID y AWS_REGION
uv run agente.py
```

También acepta una pregunta propia:
```bash
uv run agente.py "¿Por qué se reinicia pod-oom?"
```

### Limpiar
```bash
cd infra/02-workloads && terraform destroy
kind delete cluster --name k8s-doctor
```

## Estructura

```
k8s-mcp-doctor/
├── infra/
│   ├── 02-workloads/        # root module: namespace + 3 escenarios
│   └── modules/pod-roto/    # child module reutilizable
├── server/
│   ├── diagnostico.py       # lógica de diagnóstico (también corre como script)
│   └── servidor.py          # servidor MCP con 3 tools
└── agent/
    └── agente.py            # agente LangGraph (grafo ReAct)
```

## Próximos pasos

- Incluir el mensaje del estado de espera (`state.waiting.message`) en `listar_pods_con_errores`: no expira como los eventos.
- Incluir el límite de memoria actual, para que la solución de OOM proponga un valor justificado.
- Usar un ServiceAccount con RBAC de solo lectura en lugar de las credenciales del kubeconfig.
- Más escenarios (por ejemplo, `CreateContainerConfigError` o probes que fallan) y evaluaciones automatizadas.
