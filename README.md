# SecureShop

[![CI](https://github.com/douaaa16/secureshop/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/douaaa16/secureshop/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/douaaa16/secureshop/badge)](https://scorecard.dev/viewer/?uri=github.com/douaaa16/secureshop)

Application de démonstration du PFA « Mise en place d'une chaîne CI/CD sécurisée (DevSecOps) ».

> **Attention :** cette application contient des vulnérabilités volontaires.
> Ne la mets jamais en ligne et n'y place aucun vrai mot de passe.

## Architecture

```mermaid
flowchart LR
  N[Navigateur] --> W[web : nginx + React]
  W -->|/api| A[api : FastAPI]
  A --> D[(db : PostgreSQL)]
```

| Dossier | Contenu |
|---|---|
| `web/` | Site React, servi par nginx |
| `api/` | API Python (FastAPI) et ses tests |
| `db/` | Création des tables et données de départ |
| `.github/workflows/ci.yml` | Pipeline CI |

## Lancer l'application

Il faut Docker avec Docker Compose.

```bash
cp .env.example .env
docker compose up --build --detach --wait
```

Ouvre ensuite <http://localhost:8080>.

Arrêter : `docker compose down`. Arrêter et effacer les données : `docker compose down --volumes`.

## Pipeline

1. **API** : lint (Ruff) et tests (pytest) avec une base PostgreSQL jetable.
2. **Web** : lint (ESLint) et build (Vite).
3. **Images** : construction des images, démarrage et vérification que l'application répond.

L'étape 3 ne démarre que si les étapes 1 et 2 et tous les contrôles de sécurité réussissent.

## Pour les développeurs : contrôles avant chaque commit

À faire une seule fois après avoir cloné le dépôt (Windows) :

```bash
winget install --exact --id Gitleaks.Gitleaks
winget install --exact --id astral-sh.uv
uv tool install pre-commit
pre-commit install
```

Ensuite, chaque `git commit` est vérifié sur le PC. Un secret détecté bloque le commit.
Ces contrôles peuvent être contournés : c'est pourquoi le pipeline les refait sur GitHub.

## Commits signés

La branche `main` n'accepte que des commits signés : la mention **Verified** sur GitHub prouve leur auteur.
Chaque développeur signe avec sa propre clé SSH, dont la partie privée ne quitte jamais son PC :

```bash
git config gpg.format ssh
git config user.signingkey CHEMIN_DE_LA_CLE.pub
git config commit.gpgsign true
```

## Mises à jour automatiques

Les images de base et les actions sont fixées par empreinte. Chaque semaine, Dependabot
propose les nouvelles versions par pull request : elles passent les mêmes contrôles que le reste.

## Contrôles de sécurité

| Contrôle | Outil | Ce qui bloque le pipeline |
|---|---|---|
| Avant le commit, sur le PC | pre-commit | Secrets, erreurs Python, YAML invalide |
| Secrets | Gitleaks | Tout secret trouvé, même dans l'historique Git |
| Code (SAST) | Semgrep | Alertes de niveau `WARNING` et `ERROR` |
| Dépendances (SCA) | Trivy | Failles `HIGH` et `CRITICAL` qui ont un correctif |
| Images `api` et `web` (phase 3) | Trivy | Failles `HIGH` et `CRITICAL` qui ont un correctif |
| Dockerfile et Kubernetes (phase 4) | Checkov | Toute règle non respectée, sauf celles justifiées dans `.checkov.yaml` |
| Site et API en marche, DAST (phase 4) | OWASP ZAP | Risque moyen ou haut |

Chaque exécution enregistre un rapport JSON par outil (onglet Actions, section *Artifacts*).

Les dépendances Python choisies sont dans les fichiers `.in` (`api/` et `outils/`). Les fichiers `.txt`,
générés par `pip-compile --generate-hashes`, fixent aussi les dépendances indirectes et leur empreinte :
`pip` refuse tout paquet modifié. Deuxième analyse du code (SAST) : CodeQL, dans `codeql.yml`.

## Publication et signature (phase 3)

Après un merge dans `main`, les images vérifiées sont publiées sur GHCR
(`ghcr.io/douaaa16/secureshop-api` et `secureshop-web`), puis signées avec Cosign.
Il n'y a pas de clé secrète à garder : la signature est liée à l'identité du pipeline
(`ci.yml` sur la branche `main`). Le SBOM de chaque image est dans l'artefact `sbom-images`.

## Déploiement sur Kubernetes (phase 4)

Le cluster k3s tourne dans Docker grâce à k3d. Les fichiers sont dans `k8s/`.

```bash
kubectl apply -f k8s/namespace.yaml
kubectl create secret generic secureshop-db --namespace secureshop --from-env-file=.env
kubectl apply -k .
```

Le mot de passe vient du fichier `.env` local : il n'est jamais dans Git.
Le site est ensuite sur <http://localhost:8081>.

## Refus des images non signées (Kyverno)

```bash
kubectl create -f https://github.com/kyverno/kyverno/releases/download/v1.19.2/install.yaml
kubectl apply -f politiques/images-signees.yaml
```

Dans l'espace `secureshop`, une image démarre seulement si elle est signée par `ci.yml` sur `main`.
Seule exception : l'image officielle de PostgreSQL. Essai : `kubectl apply -f demo/pirate.yaml` doit être refusé.

## Déploiement automatique (Argo CD)

```bash
kubectl create namespace argocd
kubectl apply --server-side --namespace argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.7/manifests/install.yaml
kubectl apply -f argocd/secureshop.yaml
```

Argo CD applique tout seul ce qui entre dans `main` et annule les changements faits à la main.
Pour déployer une nouvelle version : mettre son numéro de commit dans `newTag` (`kustomization.yaml`),
puis passer par une pull request. Pour revenir en arrière : remettre l'ancien numéro.

## Faiblesses volontaires de départ

| Faiblesse | Emplacement | Correction prévue |
|---|---|---|
| Injection SQL dans la recherche | `api/app/main.py` | **Corrigée en phase 2** (bloquée par Semgrep, exécution CI n° 3) |
| Conteneur de l'API exécuté en root | `api/Dockerfile` | **Corrigée en phase 3** (utilisateur `app`, n° 10001) |
| Conteneur du site exécuté en root | `web/Dockerfile` | **Corrigée en phase 4** (utilisateur `nginx`, n° 101) |
| Images de base non fixées par digest | `Dockerfile`, `compose.yaml` | **Corrigée en phase 5** (empreintes `sha256`) |
| En-têtes de sécurité HTTP absents | `web/nginx.conf` | **Corrigée en phase 4** (trouvée par OWASP ZAP) |

## Mesures avant / après

| Mesure | Avant (phase 1) | Après (phase 2) |
|---|---|---|
| Durée totale du pipeline vert | 1 min 16 s (CI n° 1), 1 min 5 s (CI n° 2) | 1 min 23 s (CI n° 4) |
| Contrôles de sécurité automatiques | 0 | 3 |
| Injection SQL détectée par le pipeline | Non | Oui (CI n° 3) |
