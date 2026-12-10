FROM node:22-slim AS base
WORKDIR /app

# Dependencies first for layer caching
FROM base AS deps
COPY package.json package-lock.json* ./
# Audit runs in CI (npm audit gate), not silently skipped here.
RUN npm ci --no-fund

FROM base AS build
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# NEXT_PUBLIC_* is inlined into the client bundle at build time.
ARG NEXT_PUBLIC_API_BASE=http://localhost:8001
ENV NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_API_BASE=$NEXT_PUBLIC_API_BASE
RUN npm run build

FROM base AS run
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000
# Standalone output: copy .next/standalone for minimal container
COPY --from=deps --chown=node:node /app/node_modules ./node_modules
COPY --from=build --chown=node:node /app/.next ./.next
COPY --from=build --chown=node:node /app/package.json ./package.json
COPY --from=build --chown=node:node /app/public ./public
COPY --from=build --chown=node:node /app/next.config.* ./
# Standalone server files (if output: "standalone" in next.config.ts)
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
