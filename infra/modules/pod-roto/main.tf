# Child module "pod-roto": crea un Deployment configurado para fallar a propósito.

terraform {
  required_providers {
    kubernetes = {
      source = "hashicorp/kubernetes"
    }
  }
}

resource "kubernetes_deployment_v1" "this" {
  # No esperar a que el pod funcione: va a estar roto a propósito.
  wait_for_rollout = false

  # Capa 1: el Deployment (el supervisor)
  metadata {
    name      = var.nombre
    namespace = var.namespace
    labels    = { app = var.nombre }
  }

  spec {
    replicas = 1

    # "Mis pods son los que tienen la etiqueta app = <nombre>"
    selector {
      match_labels = { app = var.nombre }
    }

    # Capa 2: la receta del pod
    template {
      metadata {
        labels = { app = var.nombre } # debe coincidir con el selector
      }

      spec {
        # Capa 3: el contenedor
        container {
          name    = var.nombre
          image   = var.imagen
          command = var.comando # null = usa el comando de la imagen

          # Bloque opcional: solo se crea si hay límite de memoria.
          dynamic "resources" {
            for_each = var.limite_memoria == null ? [] : [var.limite_memoria]
            content {
              limits = { memory = resources.value }
            }
          }
        }
      }
    }
  }
}
