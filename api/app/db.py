"""Connexion à PostgreSQL."""

import os
from collections.abc import Iterator

import psycopg
from psycopg.rows import dict_row


def get_connection() -> Iterator[psycopg.Connection]:
    """Ouvre une connexion par requête HTTP, puis la ferme.

    L'adresse vient de la variable d'environnement DATABASE_URL :
    aucun mot de passe n'est écrit dans le code.
    """
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
        yield conn
