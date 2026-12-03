# Standalone PairDrop Signaling Service (GPL-3.0-only)
# ISOLATION INVARIANT: MUST remain a separate container image from `tool-box-ad`.
FROM node:20-alpine

ENV NODE_ENV=production \
    PORT=3009 \
    WS_FALLBACK=false \
    DISABLE_IP_ROOM=true \
    LOCALHOST_ONLY=false

WORKDIR /srv/pairdrop

COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY . .
RUN chown -R node:node /srv/pairdrop

USER node

EXPOSE 3009

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:3009/healthz').then(r => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"

CMD ["node", "server/index.js"]
