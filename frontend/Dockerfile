FROM node:18.20.8-bookworm-slim AS build

WORKDIR /app
ENV CYPRESS_INSTALL_BINARY=0

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . ./
ENV REACT_APP_BACKEND_URL=""
RUN npm run build

FROM nginx:1.28.0-alpine

COPY --from=build /app/build /usr/share/nginx/html
COPY default.conf /etc/nginx/conf.d/default.conf

EXPOSE 80
