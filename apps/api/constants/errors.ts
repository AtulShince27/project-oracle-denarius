/**
 * The single catalogue of API error codes. Every error the API returns is one
 * of these; the HTTP status and title come from here, never from call sites.
 */
export const ERROR_CATALOGUE = {
  VALIDATION_FAILED: { status: 400, title: 'Request validation failed' },
  MALFORMED_JSON: { status: 400, title: 'Request body is not valid JSON' },
  ORIGIN_NOT_ALLOWED: { status: 403, title: 'Origin not allowed' },
  ROUTE_NOT_FOUND: { status: 404, title: 'No such API route' },
  SYMBOL_NOT_FOUND: { status: 404, title: 'Unknown symbol' },
  INSUFFICIENT_HISTORY: { status: 422, title: 'Not enough price history to analyse' },
  RATE_LIMITED: { status: 429, title: 'Too many requests; try again later' },
  INTERNAL: { status: 500, title: 'Unexpected server error' },
  UPSTREAM_BAD_RESPONSE: { status: 502, title: 'A data provider returned an invalid response' },
  FEATURE_DISABLED: { status: 503, title: 'This feature is turned off' },
  UPSTREAM_UNAVAILABLE: { status: 503, title: 'A data provider could not be reached' },
  UPSTREAM_TIMEOUT: { status: 504, title: 'A data provider took too long to respond' },
} as const satisfies Record<string, { status: number; title: string }>

export type ErrorCode = keyof typeof ERROR_CATALOGUE

/** Problem `type` URIs are this prefix plus the code in kebab case. */
export const PROBLEM_TYPE_PREFIX = 'urn:oracle-denarius:problem:'

export const PROBLEM_CONTENT_TYPE = 'application/problem+json'

/** HTTP status at or above which an error is logged as a server fault. */
export const SERVER_ERROR_STATUS = 500
