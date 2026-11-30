# MindCare website (Next.js). Built as a standalone server.
FROM node:24-slim AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Browsers reach the API through Caddy (/api -> backend). This is only the fallback the
# Next server itself would use, inside the Docker network.
ARG API_ORIGIN=http://backend:8000
ENV API_ORIGIN=$API_ORIGIN
# Used for links in page metadata, the sitemap, and whether search engines may index.
ARG SITE_URL=http://localhost:3000
ARG ALLOW_INDEXING=false
# true while sample doctors are loaded: a "Demo site" banner on every page.
ARG DEMO_MODE=false
ENV SITE_URL=$SITE_URL ALLOW_INDEXING=$ALLOW_INDEXING DEMO_MODE=$DEMO_MODE
RUN npm run build

FROM node:24-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
