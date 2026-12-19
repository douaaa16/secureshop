"""Prépare Vault : ouverture, puis configuration. À relancer après chaque démarrage du cluster.

Commande : uv run --no-project infra/coffre/installer.py
"""

import json
import secrets
import subprocess
import sys
import time
from pathlib import Path

ICI = Path(__file__).parent
# En dehors du dépôt Git : ce fichier ouvre le coffre.
CLES = Path.home() / ".secureshop" / "vault.json"
VAULT = ["exec", "-i", "vault-0", "--namespace", "vault", "--"]
BASE = ["exec", "-i", "db-0", "--namespace", "secureshop", "--"]


def kubectl(*args: str, entree: str = "", tolere: tuple[int, ...] = ()) -> str:
    """Lance kubectl. Les secrets passent par l'entrée standard, jamais en argument."""
    r = subprocess.run(
        ["kubectl", "--context", "k3d-secureshop", *args],
        input=entree.encode(),
        capture_output=True,
        check=False,  # le code de retour est contrôlé juste après
    )
    if r.returncode not in (0, *tolere):
        sys.exit(f"Erreur : {r.stderr.decode(errors='replace').strip()}")
    return r.stdout.decode()


def etat() -> dict:
    """État du coffre. Attend que Vault réponde (le code 2 veut dire « fermé »)."""
    for _ in range(60):
        sortie = kubectl(*VAULT, "vault", "status", "-format=json", tolere=(1, 2))
        if sortie.strip():
            return json.loads(sortie)
        # Exception Semgrep justifiée : on attend seulement le démarrage de Vault.
        time.sleep(5)  # nosemgrep: arbitrary-sleep
    sys.exit("Vault ne répond pas. Vérifie : kubectl get pods --namespace vault")


def main() -> None:
    coffre = etat()

    if not coffre["initialized"]:
        # Une seule clé pour la démonstration. En entreprise : 5 clés, dont 3 pour ouvrir.
        sortie = kubectl(
            *VAULT,
            "vault",
            "operator",
            "init",
            "-key-shares=1",
            "-key-threshold=1",
            "-format=json",
        )
        CLES.parent.mkdir(exist_ok=True)
        if CLES.exists():
            CLES.replace(CLES.with_suffix(".ancien.json"))
        CLES.write_text(sortie, encoding="utf-8")
        CLES.chmod(0o600)
        print(f"Coffre créé. Clés enregistrées dans {CLES}")

    if not CLES.exists():
        sys.exit(f"Fichier des clés introuvable : {CLES}")
    cles = json.loads(CLES.read_text(encoding="utf-8"))

    if etat()["sealed"]:
        kubectl(
            *VAULT,
            "vault",
            "write",
            "sys/unseal",
            "key=-",
            entree=cles["unseal_keys_b64"][0],
        )
        print("Coffre ouvert.")
    else:
        print("Coffre déjà ouvert.")

    jeton = cles["root_token"]
    roles = kubectl(
        *VAULT,
        "sh",
        "-s",
        entree=f"export VAULT_TOKEN={jeton}\nvault list database/roles\n",
        tolere=(1, 2),
    )
    if "api" in roles.split():
        print("Vault est déjà configuré. Terminé.")
        return

    mot_de_passe = secrets.token_hex(24)
    sql = (ICI / "roles.sql").read_text(encoding="utf-8")
    kubectl(
        *BASE, "psql", "-U", "shop", "-d", "shop", "-v", "ON_ERROR_STOP=1", "-q",
        entree=f"\\set mot_de_passe '{mot_de_passe}'\n{sql}",
    )  # fmt: skip
    print("Rôles créés dans PostgreSQL.")

    script = (ICI / "configurer.sh").read_text(encoding="utf-8")
    kubectl(
        *VAULT, "sh", "-s",
        entree=f"export VAULT_TOKEN={jeton}\nexport MOT_DE_PASSE={mot_de_passe}\n{script}",
    )  # fmt: skip
    print("Vault est configuré : l'API recevra des accès valables une heure. Terminé.")


if __name__ == "__main__":
    main()
