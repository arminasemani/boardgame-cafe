# ---- Dependencies: install exactly what the lockfile pins ----
FROM node:18-alpine AS deps

WORKDIR /app

# libc6-compat is required by Next.js SWC on Alpine.
RUN apk add --no-cache libc6-compat

COPY package.json package-lock.json ./
RUN npm ci


# ---- Builder: compile the Next.js app to standalone output ----
FROM node:18-alpine AS builder

WORKDIR /app

RUN apk add --no-cache libc6-compat

COPY --from=deps /app/node_modules ./node_modules
COPY . .

# `public/` is optional; create it so the runtime COPY below is always valid.
RUN mkdir -p public

ENV NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production \
    BACKEND_INTERNAL_URL=http://backend:8000

RUN npm run build


# ---- Runtime: only the standalone server, static assets and node ----
FROM node:18-alpine AS runner

WORKDIR /app

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0

RUN addgroup -g 1001 -S nodejs && adduser -S nextjs -u 1001

COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs

EXPOSE 3000

CMD ["node", "server.js"]
