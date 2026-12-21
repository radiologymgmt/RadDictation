FROM node:22-alpine AS builder
WORKDIR /app
COPY package.json ./
COPY packages/event-schemas ./packages/event-schemas
COPY apps/web ./apps/web
WORKDIR /app/apps/web
RUN npm install --legacy-peer-deps && npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production \
    HOSTNAME=0.0.0.0 \
    PORT=3000
COPY --from=builder /app/apps/web/.next/standalone ./
COPY --from=builder /app/apps/web/.next/static ./apps/web/.next/static
COPY --from=builder /app/apps/web/public ./apps/web/public
COPY --from=builder /app/apps/web/server-proxy.mjs ./apps/web/server-proxy.mjs
EXPOSE 3000
CMD ["node", "apps/web/server-proxy.mjs"]
