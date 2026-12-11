FROM node:22-alpine
WORKDIR /app
COPY apps/mock-pacs ./apps/mock-pacs
WORKDIR /app/apps/mock-pacs
EXPOSE 3002
CMD ["node", "server.mjs"]
