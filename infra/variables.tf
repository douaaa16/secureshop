variable "kubeconfig" {
  description = "Fichier de connexion à Kubernetes."
  type        = string
  default     = "~/.kube/config"
}

variable "kube_context" {
  description = "Nom du cluster dans ce fichier."
  type        = string
  default     = "k3d-secureshop"
}
