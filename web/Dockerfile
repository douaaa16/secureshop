# Étape 1 : construire le site
FROM node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Étape 2 : ne garder que les fichiers du site et un serveur web
FROM nginx:stable-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce
# Corrections de sécurité de Linux publiées depuis la création de l'image de base.
RUN apk upgrade --no-cache
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html

# Moindre privilège : nginx tourne avec son utilisateur simple (n° 101), pas en root.
RUN chown nginx:nginx /var/cache/nginx /run
USER 101

EXPOSE 8080
