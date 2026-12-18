# Étape 1 : construire le site
FROM node:22-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Étape 2 : ne garder que les fichiers du site et un serveur web
FROM nginx:stable-alpine
# Corrections de sécurité de Linux publiées depuis la création de l'image de base.
RUN apk upgrade --no-cache
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html

# Moindre privilège : nginx tourne avec son utilisateur simple (n° 101), pas en root.
RUN chown nginx:nginx /var/cache/nginx /run
USER 101

EXPOSE 8080
