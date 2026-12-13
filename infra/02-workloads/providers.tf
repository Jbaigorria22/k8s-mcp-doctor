# Root module "02-workloads": despliega los pods rotos en el clúster kind.

terraform {
  required_version = ">= 1.10"

  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 3.6" # cualquier 3.x desde 3.6, nunca 4.0
    }
  }
}

# Acá SÍ se dice a qué clúster conectarse (la "cocina").
provider "kubernetes" {
  config_path    = "~/.kube/config"
  config_context = "kind-k8s-doctor"
}
