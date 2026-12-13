# Datos que el módulo devuelve a quien lo llama.

output "nombre" {
  description = "Nombre del Deployment creado"
  value       = kubernetes_deployment_v1.this.metadata[0].name
}

output "namespace" {
  description = "Namespace donde quedó el Deployment"
  value       = kubernetes_deployment_v1.this.metadata[0].namespace
}
