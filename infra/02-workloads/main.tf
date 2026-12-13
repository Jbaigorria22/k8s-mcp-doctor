# Namespace propio para el laboratorio: así los pods rotos no se mezclan con nada.
resource "kubernetes_namespace_v1" "lab" {
  metadata {
    name = "lab-roto"
  }
}

# Escenario 1: ImagePullBackOff (la imagen no existe)
module "imagen_mala" {
  source    = "../modules/pod-roto"
  nombre    = "pod-imagen"
  namespace = kubernetes_namespace_v1.lab.metadata[0].name
  imagen    = "nginx:version-que-no-existe"
}

# Escenario 2: CrashLoopBackOff (la app arranca y sale con error)
module "crash" {
  source    = "../modules/pod-roto"
  nombre    = "pod-crash"
  namespace = kubernetes_namespace_v1.lab.metadata[0].name
  imagen    = "busybox"
  comando   = ["sh", "-c", "echo 'Iniciando app...'; echo 'ERROR: falta la variable DB_URL'; exit 1"]
}

# Escenario 3: OOMKilled (usa 150Mi con un límite de 100Mi)
module "sin_memoria" {
  source         = "../modules/pod-roto"
  nombre         = "pod-oom"
  namespace      = kubernetes_namespace_v1.lab.metadata[0].name
  imagen         = "polinux/stress"
  comando        = ["stress", "--vm", "1", "--vm-bytes", "150M", "--vm-hang", "1"]
  limite_memoria = "100Mi"
}
