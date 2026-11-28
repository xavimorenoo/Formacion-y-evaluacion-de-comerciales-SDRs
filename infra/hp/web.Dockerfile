FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS build
ENV NODE_OPTIONS=--max-old-space-size=1024
WORKDIR /build
RUN npm install --global npm@11.19.1 --ignore-scripts
COPY package.json package-lock.json ./
COPY frontend/package.json ./frontend/package.json
RUN npm ci --ignore-scripts && npm rebuild esbuild
COPY frontend ./frontend
ENV VITE_API_BASE_URL=/api
RUN npm run build --workspace frontend

FROM nginx:1.30.8-alpine-slim@sha256:e9eaa7298465eab06d618c51556fdcf3fb5061f9ff40bd28ee898fbd7ee7f900
RUN apk add --no-cache 'zlib>=1.4-r0'
COPY infra/hp/nginx.runtime.conf /etc/nginx/nginx.conf
COPY infra/hp/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /build/frontend/dist /usr/share/nginx/html
USER nginx
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD wget -q -O /dev/null http://127.0.0.1:8080/web-health || exit 1
ARG PEIN_BUILD_SHA
LABEL org.opencontainers.image.revision=$PEIN_BUILD_SHA
ENTRYPOINT []
CMD ["nginx", "-g", "daemon off;"]
