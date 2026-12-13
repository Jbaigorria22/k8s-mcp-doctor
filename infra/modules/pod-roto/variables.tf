# Interfaz del child module "pod-roto".
# Cada variable es un parámetro que se pasa al llamar al módulo.

variable "nombre" {
  description = "Nombre del Deployment que se va a romper"
  type        = string

  # Kubernetes solo acepta nombres en minúsculas, números y guiones.
  validation {
    condition     = can(regex("^[a-z0-9]([-a-z0-9]*[a-z0-9])?$", var.nombre))
    error_message = "El nombre solo puede tener minúsculas, números y guiones, y no puede empezar ni terminar con guion."
  }
}

variable "namespace" {
  description = "Namespace donde se crea el Deployment"
  type        = string
  default     = "default"
}

variable "imagen" {
  description = "Imagen del contenedor, por ejemplo nginx:stable o busybox"
  type        = string
}

variable "comando" {
  description = "Comando que ejecuta el contenedor. Si es null, usa el de la imagen"
  type        = list(string)
  default     = null
}

variable "limite_memoria" {
  description = "Límite de memoria del contenedor, por ejemplo 64Mi. Si es null, no tiene límite"
  type        = string
  default     = null
}
