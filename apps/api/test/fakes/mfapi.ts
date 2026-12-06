// Stand-in for infrastructure/providers/mfapi: always unreachable, so tests
// prove that search survives one provider failing.
import { AppError } from '../../shared/errors'

const offline = () => Promise.reject(new AppError('UPSTREAM_UNAVAILABLE', 'MFAPI: offline'))

export const mfScheme = offline
export const mfSearch = offline
export const mfQuote = () => {
  throw new AppError('UPSTREAM_UNAVAILABLE', 'MFAPI: offline')
}
