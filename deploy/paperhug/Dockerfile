FROM node:22-slim
ARG PAPERHUG_REPO=https://github.com/rogerchappel/paperhug.git
ARG PAPERHUG_REF=6cf03d4a6d0af0d7dcfbd18178fba06efada9261
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates git poppler-utils cups-client \
  && git clone --filter=blob:none "$PAPERHUG_REPO" /app \
  && git -C /app checkout --quiet "$PAPERHUG_REF" \
  && rm -rf /app/.git /app/apps /app/packages \
  && apt-get purge -y git && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
COPY server.mjs /service/server.mjs
RUN mkdir -p /jobs && chown node:node /jobs
USER node
CMD ["node", "/service/server.mjs"]
