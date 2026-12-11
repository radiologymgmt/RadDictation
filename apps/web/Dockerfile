FROM node:22-alpine AS builder
WORKDIR /app
COPY package.json ./
COPY packages/event-schemas ./packages/event-schemas
COPY apps/web ./apps/web
WORKDIR /app/apps/web
RUN npm install --legacy-peer-deps && npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/apps/web/.next/standalone ./
COPY --from=builder /app/apps/web/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]
