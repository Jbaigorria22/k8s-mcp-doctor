output "namespace" {
  description = "Namespace del laboratorio"
  value       = kubernetes_namespace_v1.lab.metadata[0].name
}

output "deployments_rotos" {
  description = "Deployments creados para practicar el diagnóstico"
  value       = [module.imagen_mala.nombre, module.crash.nombre, module.sin_memoria.nombre]
}
