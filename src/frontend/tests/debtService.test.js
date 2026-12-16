import { request } from '../services/httpClient.js'
import {
  confirmRepayment,
  decideRepayment,
  fetchGroupDebts,
  fetchSupportedBanks,
  generateVietQr,
  listInitialDebts,
  rejectRepayment,
  reportRepayment,
  submitRepayment,
} from '../services/debtService.js'

jest.mock('../services/httpClient.js', () => ({ request: jest.fn() }))

const row = {
  id: 'obg_1',
  groupId: 'grp_1',
  debtorId: 'usr_1',
  creditorId: 'usr_2',
  expenseId: 'exp_1',
  amount: 12,
}

beforeEach(() => request.mockReset())

describe('debtService API calls', () => {
  test('loads authoritative debts and maps paid rows to settled UI state', async () => {
    request.mockResolvedValue({
      debts: [
        { ...row, status: 'paid', latestReport: { id: 'rpt_1', status: 'confirmed' } },
      ],
    })
    const [debt] = await fetchGroupDebts('grp_1')
    expect(request).toHaveBeenCalledWith('/groups/grp_1/debts')
    expect(debt).toMatchObject({
      id: 'obg_1',
      from: 'usr_1',
      to: 'usr_2',
      status: 'settled',
      latestReport: { status: 'confirmed' },
    })
  })

  test('submits the stored obligation without any request body', async () => {
    const report = { id: 'rpt_1', status: 'pending', createdAt: '2026-11-20T00:00:00Z' }
    request.mockResolvedValue({
      report,
      debt: { ...row, status: 'pending', latestReport: report },
    })
    await expect(submitRepayment(row)).resolves.toMatchObject({
      report,
      debt: { reportedAt: report.createdAt },
    })
    expect(request).toHaveBeenCalledWith(
      '/groups/grp_1/debts/obg_1/repayment-reports',
      { method: 'POST' },
    )
  })

  test.each(['confirm', 'reject'])('uses the pending report ID to %s', async (decision) => {
    request.mockResolvedValue({
      debt: { ...row, status: decision === 'confirm' ? 'paid' : 'unpaid' },
    })
    await decideRepayment(
      { ...row, latestReport: { id: 'rpt_1', status: 'pending' } },
      decision,
    )
    expect(request).toHaveBeenCalledWith(
      `/groups/grp_1/repayment-reports/rpt_1/${decision}`,
      { method: 'POST' },
    )
  })

  test('sends trimmed rejection reason when rejecting a pending report', async () => {
    request.mockResolvedValue({
      debt: { ...row, status: 'unpaid' },
    })
    await decideRepayment(
      { ...row, latestReport: { id: 'rpt_1', status: 'pending' } },
      'reject',
      { reason: '  Not received yet  ' },
    )
    expect(request).toHaveBeenCalledWith('/groups/grp_1/repayment-reports/rpt_1/reject', {
      method: 'POST',
      body: { reason: 'Not received yet' },
    })
  })

  test('throws when deciding a debt with no pending report', async () => {
    await expect(
      decideRepayment({ ...row, latestReport: null }, 'confirm'),
    ).rejects.toThrow('There is no pending report to review.')
  })

  test('generates VietQR payload with optional trimmed description (UC-17)', async () => {
    const vietqr = { payload: '000201...', bankBin: '970436' }
    request.mockResolvedValue({ vietqr })

    await expect(generateVietQr(row, '  Dinner repayment  ')).resolves.toEqual(vietqr)
    expect(request).toHaveBeenCalledWith('/groups/grp_1/debts/obg_1/vietqr', {
      method: 'POST',
      body: { description: 'Dinner repayment' },
    })

    request.mockClear()
    await expect(generateVietQr(row, '   ')).resolves.toEqual(vietqr)
    expect(request).toHaveBeenCalledWith('/groups/grp_1/debts/obg_1/vietqr', {
      method: 'POST',
    })
  })

  test('fetches supported VietQR banks list', async () => {
    const banks = [{ code: 'VCB', shortName: 'Vietcombank', bin: '970436' }]
    request.mockResolvedValue({ banks })
    await expect(fetchSupportedBanks()).resolves.toEqual(banks)
    expect(request).toHaveBeenCalledWith('/vietqr/banks')
  })
})

describe('debtService local helpers (UC-12, UC-13, UC-14)', () => {
  const baseDebt = {
    id: 'debt-1',
    groupId: 'grp-1',
    expenseId: 'exp-1',
    from: 'u2',
    to: 'u1',
    amount: 150000,
    status: 'unpaid',
  }

  test('listInitialDebts returns an array of seed debt records', () => {
    const debts = listInitialDebts()
    expect(Array.isArray(debts)).toBe(true)
    expect(debts.length).toBeGreaterThan(0)
  })

  test('reportRepayment transitions debt to pending and trims reference', () => {
    const updated = reportRepayment(baseDebt, {
      method: 'Bank transfer',
      date: '2026-12-14',
      reference: '  VCB-998877  ',
    })

    expect(updated.status).toBe('pending')
    expect(updated.method).toBe('Bank transfer')
    expect(updated.paymentDate).toBe('2026-12-14')
    expect(updated.reference).toBe('VCB-998877')
    expect(typeof updated.reportedAt).toBe('string')
  })

  test('reportRepayment defaults missing reference to empty string', () => {
    const updated = reportRepayment(baseDebt, {
      method: 'Cash',
      date: '2026-12-14',
    })

    expect(updated.status).toBe('pending')
    expect(updated.reference).toBe('')
  })

  test('confirmRepayment transitions debt to settled with confirmedAt timestamp', () => {
    const pendingDebt = { ...baseDebt, status: 'pending' }
    const settled = confirmRepayment(pendingDebt)

    expect(settled.status).toBe('settled')
    expect(typeof settled.confirmedAt).toBe('string')
  })

  test('rejectRepayment resets debt to unpaid and stores trimmed rejection reason', () => {
    const pendingDebt = { ...baseDebt, status: 'pending' }
    const rejected = rejectRepayment(pendingDebt, '  Wrong transfer amount  ')

    expect(rejected.status).toBe('unpaid')
    expect(rejected.lastRejection.reason).toBe('Wrong transfer amount')
    expect(typeof rejected.lastRejection.rejectedAt).toBe('string')
  })

  test('rejectRepayment falls back to default message when reason is blank', () => {
    const rejected = rejectRepayment({ ...baseDebt, status: 'pending' }, '   ')

    expect(rejected.status).toBe('unpaid')
    expect(rejected.lastRejection.reason).toBe('No matching transfer was found.')
  })
})
