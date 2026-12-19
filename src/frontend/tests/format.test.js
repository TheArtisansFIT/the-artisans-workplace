import {
  displayNameFromEmail,
  formatDate,
  formatDateTime,
  formatNumber,
  formatVND,
  initials,
  todayInputValue,
} from '../utils/format.js'

describe('currency and number formatting', () => {
  test('formats VND amounts with thousand separators', () => {
    expect(formatVND(150000)).toBe('150,000 VND')
    expect(formatVND(null)).toBe('0 VND')
  })

  test('formats plain numbers without currency suffix', () => {
    expect(formatNumber(2500000)).toBe('2,500,000')
  })
})

describe('date formatting', () => {
  test('returns em-dash for empty values and preserves invalid date strings', () => {
    expect(formatDate('')).toBe('—')
    expect(formatDate('not-a-date')).toBe('not-a-date')
  })

  test('formats valid ISO date strings', () => {
    expect(formatDate('2026-12-01T00:00:00Z')).toMatch(/01 Dec 2026/)
  })

  test('formats date-time values and handles empty or invalid inputs', () => {
    expect(formatDateTime('')).toBe('—')
    expect(formatDateTime('invalid')).toBe('invalid')
    expect(formatDateTime('2026-12-01T09:30:00Z')).toMatch(/01 Dec 2026 · \d{2}:\d{2}/)
  })

  test('todayInputValue returns YYYY-MM-DD formatted date string', () => {
    expect(todayInputValue()).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })
})

describe('user name helpers', () => {
  test('extracts up to two uppercase initials', () => {
    expect(initials('Ngo Phuc Khang')).toBe('NP')
    expect(initials('Minh')).toBe('M')
    expect(initials('')).toBe('')
  })

  test('derives capitalized display name from email local part', () => {
    expect(displayNameFromEmail('phuc.khang@example.com')).toBe('Phuc Khang')
    expect(displayNameFromEmail('')).toBe('Friend')
  })
})
