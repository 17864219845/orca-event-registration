# syntax=docker/dockerfile:1.7

FROM node:20-alpine AS build

WORKDIR /app
ENV CI=true

ARG VITE_API_BASE_URL=/api/v1
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src

RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime

COPY --from=build --chown=101:101 /app/dist /usr/share/nginx/html

USER 101:101

EXPOSE 8080 8443

# 生产环境由 compose 将 deploy/nginx/default.conf 只读挂载到
# /etc/nginx/conf.d/default.conf；镜像仅携带静态产物。
