"""Démarre DefectDojo et y range les rapports de sécurité du pipeline.

uv run --no-project suivi/suivi.py demarrer   allume DefectDojo
uv run --no-project suivi/suivi.py importer   récupère les rapports sur GitHub
uv run --no-project suivi/suivi.py arreter    éteint, sans rien effacer
"""

import http.client
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import uuid
from pathlib import Path

DEPOT = "douaaa16/secureshop"
PORT = 8082
URL = f"http://localhost:{PORT}"
COMPOSE = Path(__file__).with_name("compose.yaml")
# Les mots de passe restent dans le dossier personnel, jamais dans Git.
REGLAGES = Path.home() / ".secureshop" / "defectdojo.env"

# fichier du pipeline -> (type attendu par DefectDojo, nom affiché)
RAPPORTS = {
    "rapport-gitleaks.json": ("Gitleaks Scan", "Secrets - Gitleaks"),
    "rapport-semgrep.json": ("Semgrep JSON Report", "Code - Semgrep"),
    "rapport-trivy.json": ("Trivy Scan", "Dépendances - Trivy"),
    "rapport-image-api.json": ("Trivy Scan", "Image API - Trivy"),
    "rapport-image-web.json": ("Trivy Scan", "Image Web - Trivy"),
    "rapport-checkov.json": ("Checkov Scan", "Infrastructure - Checkov"),
    "rapport-zap.xml": ("ZAP Scan", "Attaque du site - ZAP"),
}


def lire_reglages():
    if not REGLAGES.exists():
        REGLAGES.parent.mkdir(exist_ok=True)
        noms = (
            "DD_DATABASE_PASSWORD",
            "DD_SECRET_KEY",
            "DD_CREDENTIAL_AES_256_KEY",
            "DD_ADMIN_PASSWORD",
        )
        REGLAGES.write_text("".join(f"{nom}={secrets.token_hex(16)}\n" for nom in noms))
        REGLAGES.chmod(0o600)
    lignes = REGLAGES.read_text().splitlines()
    return dict(ligne.split("=", 1) for ligne in lignes if "=" in ligne)


def compose(action, *options):
    fichiers = ["--env-file", str(REGLAGES), "-f", str(COMPOSE)]
    subprocess.run(["docker", "compose", *fichiers, action, *options], check=True)


def repondre(methode, chemin, corps=None, entetes=None, delai=600):
    """Parle seulement à ce PC : aucune autre adresse n'est possible."""
    connexion = http.client.HTTPConnection("localhost", PORT, timeout=delai)
    try:
        connexion.request(methode, chemin, body=corps, headers=entetes or {})
        reponse = connexion.getresponse()
        return reponse.status, reponse.read()
    finally:
        connexion.close()


def appeler(methode, chemin, jeton=None, corps=None, type_corps="application/json"):
    entetes = {"Content-Type": type_corps}
    if jeton:
        entetes["Authorization"] = f"Token {jeton}"
    try:
        statut, contenu = repondre(methode, chemin, corps, entetes)
    except ConnectionRefusedError:
        sys.exit("DefectDojo est éteint. Lancer d'abord : suivi.py demarrer")
    if statut >= 300:
        detail = contenu.decode(errors="replace")[:500]
        sys.exit(f"DefectDojo refuse ({statut}) : {detail}")
    return json.loads(contenu)


def demarrer():
    lire_reglages()
    print("Démarrage de DefectDojo. La première fois, compter plusieurs minutes.")
    compose("up", "--detach")
    for _ in range(120):
        try:
            if repondre("GET", "/login", delai=5)[0] == 200:
                break
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(5)  # nosemgrep: arbitrary-sleep
    else:
        sys.exit("DefectDojo ne répond pas après 10 minutes.")
    print(f"DefectDojo est prêt : {URL}")
    print(f"Utilisateur : admin. Mot de passe : ligne DD_ADMIN_PASSWORD de {REGLAGES}")


def gh(*arguments):
    resultat = subprocess.run(
        ["gh", *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if resultat.returncode:
        sys.exit(f"GitHub CLI a échoué : {resultat.stderr.strip()}")
    return resultat.stdout


def lister_executions():
    """Les exécutions terminées du pipeline, de la plus ancienne à la plus récente."""
    chemin = (
        f"repos/{DEPOT}/actions/workflows/ci.yml/runs?status=completed&per_page=100"
    )
    filtre = (
        ".workflow_runs[] | {id, date: .created_at, sha: .head_sha, branche: .head_branch,"
        " auteur: .actor.login, source: .head_repository.full_name}"
    )
    lignes = gh("api", "--paginate", chemin, "--jq", filtre).splitlines()
    executions = [json.loads(ligne) for ligne in lignes if ligne.strip()]
    # Seulement notre dépôt : le rapport d'un inconnu ne doit pas entrer ici.
    # Les essais de Dependabot sont aussi laissés de côté.
    gardees = [
        e
        for e in executions
        if e["source"] == DEPOT and not e["auteur"].startswith("dependabot")
    ]
    return sorted(gardees, key=lambda e: e["date"])


def deja_importees(jeton):
    numeros, decalage = set(), 0
    while True:
        page = appeler(
            "GET", f"/api/v2/test_imports/?limit=200&offset={decalage}", jeton
        )
        numeros |= {i["build_id"] for i in page["results"] if i["build_id"]}
        decalage += 200
        if not page["next"]:
            return numeros


def formulaire(champs, fichier):
    limite = uuid.uuid4().hex
    parties = [
        f'--{limite}\r\nContent-Disposition: form-data; name="{nom}"\r\n\r\n{valeur}\r\n'
        for nom, valeur in champs.items()
    ]
    entete = (
        f"--{limite}\r\nContent-Disposition: form-data; "
        f'name="file"; filename="{fichier.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    )
    corps = "".join(parties).encode() + entete.encode() + fichier.read_bytes()
    return (
        corps + f"\r\n--{limite}--\r\n".encode(),
        f"multipart/form-data; boundary={limite}",
    )


def envoyer(jeton, execution, fichier):
    type_rapport, nom = RAPPORTS[fichier.name]
    champs = {
        "scan_type": type_rapport,
        "test_title": nom,
        "product_type_name": "PFA",
        "product_name": "SecureShop",
        "engagement_name": "Pipeline CI/CD",
        "auto_create_context": "true",
        # Une faille absente du nouveau rapport est marquée corrigée.
        "close_old_findings": "true",
        "minimum_severity": "Info",
        "active": "true",
        "verified": "false",
        "scan_date": execution["date"][:10],
        "build_id": str(execution["id"]),
        "commit_hash": execution["sha"],
        "branch_tag": execution["branche"],
    }
    corps, type_corps = formulaire(champs, fichier)
    reponse = appeler("POST", "/api/v2/reimport-scan/", jeton, corps, type_corps)
    bilan = reponse.get("statistics") or {}
    ouvertes = bilan.get("after", {}).get("total", {}).get("active", 0)
    corrigees = (
        bilan.get("delta", {}).get("closed", {}).get("total", {}).get("total", 0)
    )
    print(f"   {nom:28} ouvertes : {ouvertes:3}   corrigées : {corrigees:3}")


def importer():
    if not shutil.which("gh"):
        sys.exit("GitHub CLI est introuvable : l'installer, puis rouvrir le terminal.")
    acces = {"username": "admin", "password": lire_reglages()["DD_ADMIN_PASSWORD"]}
    jeton = appeler(
        "POST",
        "/api/v2/api-token-auth/",
        corps=urllib.parse.urlencode(acces).encode(),
        type_corps="application/x-www-form-urlencoded",
    )["token"]
    connues = deja_importees(jeton)
    a_faire = [e for e in lister_executions() if str(e["id"]) not in connues]
    print(f"{len(a_faire)} exécution(s) du pipeline à examiner.")
    for execution in a_faire:
        artefacts = gh(
            "api",
            f"repos/{DEPOT}/actions/runs/{execution['id']}/artifacts?per_page=100",
            "--jq",
            '.artifacts[] | select(.expired | not) | .name | select(startswith("rapport-"))',
        ).split()
        if not artefacts:
            continue
        print(
            f"{execution['date'][:16]}  {execution['branche']}  {execution['sha'][:7]}"
        )
        with tempfile.TemporaryDirectory() as dossier:
            gh(
                *("run", "download", str(execution["id"]), "--repo", DEPOT),
                *("--dir", dossier, "--pattern", "rapport-*"),
            )
            for nom in RAPPORTS:
                for fichier in Path(dossier).rglob(nom):
                    if fichier.stat().st_size:
                        envoyer(jeton, execution, fichier)
    print(f"Terminé. Résultat : {URL}/finding")


def arreter():
    compose("stop")


ACTIONS = {
    "demarrer": demarrer,
    "importer": importer,
    "arreter": arreter,
}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ACTIONS:
        sys.exit(__doc__)
    ACTIONS[sys.argv[1]]()
