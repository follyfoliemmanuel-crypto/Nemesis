export interface Env {
  DB: D1Database
  ALLOWED_ORIGIN: string
  AGENT_ONLINE_TTL_SECONDS: string
  JWT_SECRET: string
  AGENT_TOKEN: string
  HMAC_SECRET: string
  ADMIN_EMAIL?: string
  ADMIN_PASSWORD?: string
  GEMINI_API_KEY?: string
  GROQ_API_KEY?: string
  WEBHOOK_SECRET?: string
}

export interface JwtPayload {
  sub: string
  email: string
  role: string
  exp: number
}
