FROM node:22-alpine

ARG APP_DIR=workbench
ARG PORT=5173

WORKDIR /workspace/frontends

COPY frontends/package*.json /workspace/frontends/
COPY frontends/shared /workspace/frontends/shared
COPY frontends/legal-widgets /workspace/frontends/legal-widgets
COPY frontends/${APP_DIR} /workspace/frontends/${APP_DIR}

RUN npm install

WORKDIR /workspace/frontends/${APP_DIR}
ENV PORT=${PORT}
EXPOSE ${PORT}
CMD ["sh", "-c", "npm run dev -- --host 0.0.0.0 --port ${PORT}"]
