# Next.js frontend. This is the only service exposed to the host (nginx
# reverse-proxies to it); it reaches the backend over the docker-compose
# network at API_BASE, never from the browser directly.
FROM node:20-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# next.config.ts's rewrites() resolves API_BASE into routes-manifest.json at
# build time, not read fresh at container start — so this must be the
# in-cluster address now, matching docker-compose's backend service name.
ARG API_BASE=http://backend:8000
ENV API_BASE=$API_BASE
RUN npm run build

FROM node:20-slim
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app/.next ./.next
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/package.json ./package.json

EXPOSE 3000
CMD ["npm", "start"]
