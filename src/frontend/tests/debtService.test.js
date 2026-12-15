import { request } from '../services/httpClient.js'
import { decideRepayment, fetchGroupDebts, submitRepayment } from '../services/debtService.js'

jest.mock('../services/httpClient.js', () => ({ request: jest.fn() }))

const row = {
  id: 'obg_1', groupId: 'grp_1', debtorId: 'usr_1', creditorId: 'usr_2',
  expenseId: 'exp_1', amount: 12,
}

beforeEach(() => request.mockReset())

test('loads authoritative debts and excludes paid rows from unsettled UI state', async () => {
  request.mockResolvedValue({ debts: [{ ...row, status: 'paid', latestReport: { id: 'rpt_1', status: 'confirmed' } }] })
  const [debt] = await fetchGroupDebts('grp_1')
  expect(request).toHaveBeenCalledWith('/groups/grp_1/debts')
  expect(debt).toMatchObject({ id: 'obg_1', from: 'usr_1', to: 'usr_2', status: 'settled', latestReport: { status: 'confirmed' } })
})

test('submits the stored obligation without any request body', async () => {
  const report = { id: 'rpt_1', status: 'pending', createdAt: '2026-11-20T00:00:00Z' }
  request.mockResolvedValue({ report, debt: { ...row, status: 'pending', latestReport: report } })
  await expect(submitRepayment(row)).resolves.toMatchObject({ report, debt: { reportedAt: report.createdAt } })
  expect(request).toHaveBeenCalledWith('/groups/grp_1/debts/obg_1/repayment-reports', { method: 'POST' })
})

test.each(['confirm', 'reject'])('uses the pending report ID to %s', async (decision) => {
  request.mockResolvedValue({ debt: { ...row, status: decision === 'confirm' ? 'paid' : 'unpaid' } })
  await decideRepayment({ ...row, latestReport: { id: 'rpt_1', status: 'pending' } }, decision)
  expect(request).toHaveBeenCalledWith(`/groups/grp_1/repayment-reports/rpt_1/${decision}`, { method: 'POST' })
})
