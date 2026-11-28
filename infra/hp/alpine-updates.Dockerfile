ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ARG RUNTIME_USER=root
ARG PEIN_BUILD_SHA
USER root
RUN apk upgrade --no-cache
USER ${RUNTIME_USER}
LABEL org.opencontainers.image.revision=$PEIN_BUILD_SHA
