# Exécuté dans le conteneur de Vault par installer.py.
# Reçoit VAULT_TOKEN et MOT_DE_PASSE par l'entrée standard, jamais en argument.
set -eu

# Journal : chaque accès à un secret est enregistré.
vault audit list 2>/dev/null | grep -q '^file/' || vault audit enable file file_path=stdout

# Kubernetes prouve à Vault l'identité de celui qui demande un secret.
vault auth list | grep -q '^kubernetes/' || vault auth enable kubernetes
vault write auth/kubernetes/config kubernetes_host="${KUBERNETES_URL:-https://kubernetes.default.svc}"

# Vault se connecte à PostgreSQL, puis change son propre mot de passe : plus personne ne le connaît.
vault secrets list | grep -q '^database/' || vault secrets enable database
vault write database/config/secureshop \
  plugin_name=postgresql-database-plugin \
  allowed_roles=api \
  connection_url="postgresql://{{username}}:{{password}}@${ADRESSE_BASE:-db.secureshop.svc:5432}/shop?sslmode=disable" \
  username=vault_admin \
  password="$MOT_DE_PASSE"
vault write -force database/rotate-root/secureshop

# Comptes temporaires de l'API : une heure au maximum.
vault write database/roles/api \
  db_name=secureshop \
  default_ttl=1h \
  max_ttl=1h \
  creation_statements="CREATE ROLE \"{{name}}\" LOGIN PASSWORD '{{password}}' VALID UNTIL '{{expiration}}' IN ROLE api;" \
  revocation_statements="DROP ROLE IF EXISTS \"{{name}}\";"

# Le compte « vault-auth » de SecureShop peut seulement demander ces accès.
vault policy write api - <<'REGLE'
path "database/creds/api" {
  capabilities = ["read"]
}
REGLE
vault write auth/kubernetes/role/api \
  bound_service_account_names=vault-auth \
  bound_service_account_namespaces=secureshop \
  audience=vault \
  token_policies=api \
  token_period=2h
