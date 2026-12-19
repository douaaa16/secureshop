# 1. L'espace de SecureShop, où les conteneurs root sont interdits.
resource "kubernetes_namespace_v1" "secureshop" {
  metadata {
    name = "secureshop"
    labels = {
      "pod-security.kubernetes.io/enforce" = "restricted"
      "pod-security.kubernetes.io/warn"    = "restricted"
    }
  }

  # Argo CD gère ensuite cet espace et y ajoute ses propres étiquettes.
  lifecycle {
    ignore_changes = [metadata[0].labels, metadata[0].annotations]
  }
}

# 2. Le mot de passe de la base, tiré au hasard.
# « ephemeral » et « data_wo » : il n'est jamais écrit dans l'état de Terraform.
ephemeral "random_password" "db" {
  length  = 32
  special = false
}

resource "kubernetes_secret_v1" "db" {
  metadata {
    name      = "secureshop-db"
    namespace = kubernetes_namespace_v1.secureshop.metadata[0].name
  }

  data_wo = {
    DB_PASSWORD = ephemeral.random_password.db.result
  }
  data_wo_revision = 1
}

# 3. Kyverno : refuse les images non signées.
resource "helm_release" "kyverno" {
  name             = "kyverno"
  namespace        = "kyverno"
  create_namespace = true
  repository       = "https://kyverno.github.io/kyverno/"
  chart            = "kyverno"
  version          = "3.9.2" # Kyverno 1.19.2
  timeout          = 900
}

# 4. Argo CD : garde le cluster identique à GitHub.
resource "helm_release" "argocd" {
  name             = "argocd"
  namespace        = "argocd"
  create_namespace = true
  repository       = "https://argoproj.github.io/argo-helm"
  chart            = "argo-cd"
  version          = "10.20.12" # Argo CD 3.6.6
  timeout          = 900
}

# 5. Vault : le coffre qui crée les mots de passe temporaires.
resource "helm_release" "vault" {
  name             = "vault"
  namespace        = "vault"
  create_namespace = true
  repository       = "https://helm.releases.hashicorp.com"
  chart            = "vault"
  version          = "0.35.0" # Vault 2.2.2
  # Vault démarre fermé : il n'est prêt qu'après infra/coffre/installer.py.
  wait = false

  values = [yamlencode({
    injector = { enabled = false }
    server = {
      dataStorage = { size = "1Gi" }
      resources = {
        requests = { cpu = "50m", memory = "128Mi" }
        limits   = { memory = "512Mi" }
      }
      standalone = {
        enabled = true
        config  = <<-EOT
          ui = false
          listener "tcp" {
            tls_disable     = 1
            address         = "[::]:8200"
            cluster_address = "[::]:8201"
          }
          storage "file" {
            path = "/vault/data"
          }
        EOT
      }
      # Seul l'opérateur ci-dessous peut parler à Vault par le réseau.
      networkPolicy = {
        enabled = true
        ingress = [{
          from  = [{ namespaceSelector = { matchLabels = { "kubernetes.io/metadata.name" = "vault-operator" } } }]
          ports = [{ port = 8200, protocol = "TCP" }]
        }]
      }
    }
  })]
}

# 6. L'opérateur de Vault : apporte ces mots de passe à SecureShop et les renouvelle.
resource "helm_release" "vault_operator" {
  name             = "vault-operator"
  namespace        = "vault-operator"
  create_namespace = true
  repository       = "https://helm.releases.hashicorp.com"
  chart            = "vault-secrets-operator"
  version          = "1.6.2"
  timeout          = 900
}

# 7. Ce qu'Argo CD doit suivre : chaque fichier du dossier argocd/.
locals {
  applications = {
    for fichier in fileset("${path.module}/../argocd", "*.yaml") :
    trimsuffix(fichier, ".yaml") => yamldecode(file("${path.module}/../argocd/${fichier}"))
  }
}

resource "helm_release" "applications" {
  name       = "applications"
  namespace  = helm_release.argocd.namespace
  repository = "https://argoproj.github.io/argo-helm"
  chart      = "argocd-apps"
  version    = "2.0.10"

  values = [yamlencode({
    applications = {
      for nom, app in local.applications : nom => merge(app.spec, {
        namespace             = app.metadata.namespace
        additionalAnnotations = app.metadata.annotations
      })
    }
  })]

  # La règle de signature a besoin de Kyverno, et la base de son mot de passe.
  depends_on = [helm_release.kyverno, helm_release.vault_operator, kubernetes_secret_v1.db]
}
