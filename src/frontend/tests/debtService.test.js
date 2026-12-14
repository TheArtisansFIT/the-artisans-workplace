import {
  confirmRepayment,
  listInitialDebts,
  rejectRepayment,
  reportRepayment,
} from '../services/debtService.js'

describe('debtService (UC-12, UC-13, UC-14)', () => {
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
