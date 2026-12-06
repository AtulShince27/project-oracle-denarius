/* eslint-disable @typescript-eslint/no-magic-numbers -- this file is a data table of synthetic assets */
import type { Quote } from '@ft/types'
import { MF_PREFIX } from '@ft/constants'

export interface DemoAsset {
  name: string
  currency: string
  kind: Quote['kind']
  start: number
  drift: number
  vol: number
}

/** Synthetic assets served when MARKET_DATA=demo. */
export const DEMO_ASSETS: Record<string, DemoAsset> = {
  'RELIANCE.NS': {
    name: 'Reliance Industries Limited',
    currency: 'INR',
    kind: 'EQUITY',
    start: 1900,
    drift: 0.0004,
    vol: 0.016,
  },
  'HDFCBANK.NS': { name: 'HDFC Bank Limited', currency: 'INR', kind: 'EQUITY', start: 1450, drift: 0.0003, vol: 0.014 },
  'TCS.NS': {
    name: 'Tata Consultancy Services Limited',
    currency: 'INR',
    kind: 'EQUITY',
    start: 3100,
    drift: -0.0002,
    vol: 0.015,
  },
  'NIFTYBEES.NS': {
    name: 'Nippon India ETF Nifty 50 BeES',
    currency: 'INR',
    kind: 'ETF',
    start: 160,
    drift: 0.0005,
    vol: 0.01,
  },
  AAPL: { name: 'Apple Inc.', currency: 'USD', kind: 'EQUITY', start: 130, drift: 0.0006, vol: 0.017 },
  MSFT: { name: 'Microsoft Corporation', currency: 'USD', kind: 'EQUITY', start: 240, drift: 0.0007, vol: 0.016 },
  VOO: { name: 'Vanguard S&P 500 ETF', currency: 'USD', kind: 'ETF', start: 350, drift: 0.0005, vol: 0.01 },
  [`${MF_PREFIX}122639`]: {
    name: 'Parag Parikh Flexi Cap Fund - Direct Plan - Growth',
    currency: 'INR',
    kind: 'MUTUALFUND',
    start: 45,
    drift: 0.0007,
    vol: 0.008,
  },
  '^NSEI': { name: 'NIFTY 50', currency: 'INR', kind: 'INDEX', start: 17500, drift: 0.0004, vol: 0.009 },
  '^BSESN': { name: 'S&P BSE SENSEX', currency: 'INR', kind: 'INDEX', start: 59000, drift: 0.0004, vol: 0.009 },
  '^NSEBANK': { name: 'NIFTY BANK', currency: 'INR', kind: 'INDEX', start: 40000, drift: 0.0003, vol: 0.012 },
  '^INDIAVIX': { name: 'India VIX', currency: 'INR', kind: 'INDEX', start: 14, drift: 0, vol: 0.04 },
  '^GSPC': { name: 'S&P 500', currency: 'USD', kind: 'INDEX', start: 3900, drift: 0.0005, vol: 0.01 },
  '^IXIC': { name: 'NASDAQ Composite', currency: 'USD', kind: 'INDEX', start: 11000, drift: 0.0006, vol: 0.013 },
  '^VIX': { name: 'CBOE Volatility Index', currency: 'USD', kind: 'INDEX', start: 18, drift: 0, vol: 0.05 },
  'INR=X': { name: 'USD/INR', currency: 'INR', kind: 'CURRENCY', start: 82, drift: 0.00005, vol: 0.002 },
}

/** Shape of the synthetic series and quote. */
export const DEMO = {
  historyDays: 1827,
  /** Slow regime wave so signals vary across the history. */
  waveCycles: 5,
  waveAmplitude: 0.0012,
  wavePhases: 7,
  intradayRange: 0.006,
  volume: 1_000_000,
  marketCapMultiple: 6.7e9,
  trailingPE: 24.6,
  fundHouse: 'PPFAS Mutual Fund',
  exchange: { INR: 'NSE', USD: 'NasdaqGS' },
  marketState: 'CLOSED',
  weekend: [0, 6] as number[],
  newsAgesHours: [3, 26],
}
