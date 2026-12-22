import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const nginxConfig = readFileSync('nginx.conf', 'utf8')

describe('production Nginx security headers', () => {
  it('sets a restrictive content security policy for the React app and WebSocket API', () => {
    const policy = nginxConfig.match(/add_header Content-Security-Policy "([^"]+)" always;/)?.[1]

    expect(policy).toBeTruthy()
    for (const directive of [
      "default-src 'self'",
      "script-src 'self'",
      "style-src 'self'",
      "connect-src 'self' wss:",
      "object-src 'none'",
      "base-uri 'self'",
      "frame-ancestors 'none'",
      "form-action 'self'",
    ]) expect(policy).toContain(directive)
    expect(policy).not.toMatch(/unsafe-inline|unsafe-eval/)
  })
})
