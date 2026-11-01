FROM node:18-alpine

WORKDIR /app

# Install libc6-compat for Alpine compatibility with Next.js SWC on macOS / Apple Silicon
RUN apk add --no-cache libc6-compat

COPY package*.json ./
RUN npm install

COPY . .

ENV NEXT_TELEMETRY_DISABLED 1
ENV NODE_ENV production
ENV BACKEND_INTERNAL_URL http://backend:8000

RUN npm run build

EXPOSE 3000

CMD ["npm", "start"]
