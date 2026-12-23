FROM node:22-bookworm-slim
ARG PUBLIC_EDGE=0
ENV PUBLIC_EDGE=$PUBLIC_EDGE
ENV NEXT_TELEMETRY_DISABLED=1 MATCH_API=http://api:8000
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build
USER node
CMD ["npm","start"]
