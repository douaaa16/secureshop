# L'empreinte (sha256) désigne toujours exactement la même image. Dependabot la met à jour.
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

# Corrections de sécurité de Linux publiées depuis la création de l'image de base.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
# pip sert seulement à installer. On le retire ensuite, avec ses propres failles.
RUN pip install --no-cache-dir --require-hashes -r requirements.txt \
    && pip uninstall -y --root-user-action=ignore pip
COPY app ./app

# Moindre privilège : l'API tourne avec un utilisateur simple, pas en root.
# Numéro fixe, pour que Kubernetes puisse vérifier que ce n'est pas root.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
USER 10001

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
