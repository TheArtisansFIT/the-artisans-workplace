import { request } from '../services/httpClient.js'
import {
  decideRepayment,
  fetchSupportedBanks,
  generateVietQr,
  normalizeDebt,
} from '../services/debtService.js'
import { buildQrSvg, buildRealQr } from '../utils/qr.js'

jest.mock('../services/httpClient.js', () => ({ request: jest.fn() }))

beforeEach(() => request.mockReset())

test('normalizeDebt preserves rejectionReason on rejected latestReport', () => {
  const normalized = normalizeDebt({
    id: 'obg_1',
    groupId: 'grp_1',
    debtorId: 'usr_1',
    creditorId: 'usr_2',
    expenseId: 'exp_1',
    amount: 50000,
    status: 'unpaid',
    latestReport: {
      id: 'rpt_1',
      status: 'rejected',
      createdAt: '2026-11-20T00:00:00Z',
      decidedAt: '2026-11-20T01:00:00Z',
      rejectionReason: 'Transfer not received yet',
    },
  })

  expect(normalized.lastRejection).toEqual({
    rejectedAt: '2026-11-20T01:00:00Z',
    reason: 'Transfer not received yet',
  })
})

test('decideRepayment sends rejection reason when provided', async () => {
  const debt = {
    id: 'obg_1',
    groupId: 'grp_1',
    debtorId: 'usr_1',
    creditorId: 'usr_2',
    expenseId: 'exp_1',
    amount: 50000,
    latestReport: { id: 'rpt_1', status: 'pending' },
  }
  request.mockResolvedValue({
    report: { id: 'rpt_1', status: 'rejected', rejectionReason: 'Wrong amount' },
    debt: { ...debt, status: 'unpaid', latestReport: { id: 'rpt_1', status: 'rejected', rejectionReason: 'Wrong amount' } },
  })

  await decideRepayment(debt, 'reject', { reason: 'Wrong amount' })
  expect(request).toHaveBeenCalledWith(
    '/groups/grp_1/repayment-reports/rpt_1/reject',
    { method: 'POST', body: { reason: 'Wrong amount' } },
  )
})

test('generateVietQr calls the obligation vietqr endpoint and returns payload', async () => {
  const vietqr = {
    payload: '00020101021238540010A00000072701240006970436011001234567890208QRIBFTTA53037045405750005802VN6304ABCD',
    bankName: 'Vietcombank',
    accountNumber: '0123456789',
    accountHolder: 'NGUYEN VAN B',
    amount: 75000,
  }
  request.mockResolvedValue({ vietqr })

  const result = await generateVietQr({ id: 'obg_1', groupId: 'grp_1' }, 'Dinner')
  expect(request).toHaveBeenCalledWith(
    '/groups/grp_1/debts/obg_1/vietqr',
    { method: 'POST', body: { description: 'Dinner' } },
  )
  expect(result).toEqual(vietqr)
})

test('fetchSupportedBanks fetches /vietqr/banks', async () => {
  request.mockResolvedValue({ banks: [{ code: 'VCB', shortName: 'Vietcombank', bin: '970436' }] })
  await expect(fetchSupportedBanks()).resolves.toHaveLength(1)
  expect(request).toHaveBeenCalledWith('/vietqr/banks')
})

test('buildRealQr and buildQrSvg generate a real scannable QR matrix and SVG', () => {
  const payload = '00020101021238540010A00000072701240006970436011001234567890208QRIBFTTA53037045405750005802VN63041A2B'
  const { size, cells } = buildRealQr(payload)
  expect(size).toBeGreaterThanOrEqual(21)
  expect(cells).toHaveLength(size * size)
  expect(cells.some(Boolean)).toBe(true)

  const svg = buildQrSvg(payload)
  expect(svg.startsWith('<svg')).toBe(true)
  expect(svg).toContain('<rect')
})
