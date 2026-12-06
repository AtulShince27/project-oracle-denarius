require('dotenv').config();

const express = require('express')
const pinoHttp = require('pino-http');

const app = express()

// Instantiate pino-http middleware with options
// This creates the logger that attaches to every request as req.log
const httpLogger = require("./config/logger.ts");

app.use(httpLogger)

app.get('/', function (req, res) {

  // ── TRACE ────────────────────────────────────────────────────────
  // Lowest level. Extremely granular — function entry/exit, loop iterations.
  // Silenced in most environments. Use for deep debugging only.
  req.log.trace({ route: '/', method: req.method }, 'Entering route handler')

  // ── DEBUG ────────────────────────────────────────────────────────
  // Development-time information. Request details, variable values,
  // step-by-step flow. Should be off in production.
  req.log.debug({
    query:   req.query,
    headers: req.headers['user-agent'],
    ip:      req.ip,
  }, 'Request details')

  // ── INFO ─────────────────────────────────────────────────────────
  // Standard operational messages. "This thing happened as expected."
  // This is the minimum level you run in production.
  req.log.info({ route: '/' }, 'Handling root route request')

  // ── WARN ─────────────────────────────────────────────────────────
  // Something unexpected happened but the request can still complete.
  // Needs attention but is not an immediate failure.
  if (!req.headers['authorization']) {
    req.log.warn({
      route:  '/',
      reason: 'No authorization header present',
    }, 'Unauthenticated request — this route is public but flag for review');
  }

  // ── ERROR ────────────────────────────────────────────────────────
  // Something failed. Pino serializes Error objects automatically —
  // pass the actual Error instance as the first argument, not a string.
  try {
    // Simulating something that might throw
    const result = riskyOperation()
    req.log.info({ result }, 'Operation succeeded')
  } catch (err) {
    // Pass err as first arg — pino extracts message, stack, name automatically
    req.log.error({ err, route: '/' }, 'Operation failed, using fallback')
  }

  // ── FATAL ────────────────────────────────────────────────────────
  // Application cannot continue. Process should exit.
  // You would never normally use this inside a route handler —
  // shown here for completeness only.
  // req.log.fatal({ route: '/' }, 'Unrecoverable state — shutting down')

  res.send({
    message: 'hello world',
    status: 'success',
  })
})

// ── Process-level logger for startup/shutdown events ─────────────────────────
// For logs outside of a request context (startup, DB connection, shutdown)
// use a standalone pino instance, not req.log
const logger = require('pino')({
  level: process.env.LOG_LEVEL || 'debug',
  transport: process.env.NODE_ENV !== 'production'
    ? { target: 'pino-pretty', options: { colorize: true } }
    : undefined,
})

app.listen(3000, () => {
  logger.info({ port: 3000, env: process.env.NODE_ENV || 'development' },
    'Server started')
})

// Simulated function to demonstrate error logging
function riskyOperation() {
  // Comment this throw out to see the success path
  throw new Error('Something went wrong inside riskyOperation')
}