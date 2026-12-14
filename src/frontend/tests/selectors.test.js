import {
  debtStatusMeta,
  groupExpenses,
  groupTotal,
  personalBalance,
  userShare,
  visibleDebts,
} from '../utils/selectors.js'

describe('groupExpenses and groupTotal', () => {
  const sampleExpenses = [
    { id: 'e1', groupId: 'g1', amount: 120000, date: '2026-11-10' },
    { id: 'e2', groupId: 'g1', amount: 80000, date: '2026-11-15' },
    { id: 'e3', groupId: 'g2', amount: 50000, date: '2026-11-18' },
  ]

  test('filters expenses by groupId and sorts descending by date', () => {
    const result = groupExpenses(sampleExpenses, 'g1')
    expect(result.map((e) => e.id)).toEqual(['e2', 'e1'])
  })

  test('sums total expense amount for the given group', () => {
    expect(groupTotal(sampleExpenses, 'g1')).toBe(200000)
    expect(groupTotal(sampleExpenses, 'g_missing')).toBe(0)
  })
})

describe('personalBalance and visibleDebts', () => {
  const sampleDebts = [
    { id: 'd1', groupId: 'g1', from: 'u2', to: 'u1', amount: 100000, status: 'unpaid' },
    { id: 'd2', groupId: 'g1', from: 'u1', to: 'u3', amount: 40000, status: 'pending' },
    { id: 'd3', groupId: 'g1', from: 'u1', to: 'u2', amount: 50000, status: 'settled' },
    { id: 'd4', groupId: 'g1', from: 'u2', to: 'u3', amount: 70000, status: 'unpaid' },
    { id: 'd5', groupId: 'g2', from: 'u2', to: 'u1', amount: 90000, status: 'unpaid' },
  ]

  test('computes owed, owe, and net excluding settled debts', () => {
    expect(personalBalance(sampleDebts, 'g1', 'u1')).toEqual({
      owed: 100000,
      owe: 40000,
      net: 60000,
    })
  })

  test('returns only debts involving the user within the target group', () => {
    const visible = visibleDebts(sampleDebts, 'g1', 'u1')
    expect(visible.map((d) => d.id)).toEqual(['d1', 'd2', 'd3'])
  })
})

describe('userShare', () => {
  test('returns 0 when user is not a participant', () => {
    const expense = { amount: 100000, participantIds: ['u1', 'u2'] }
    expect(userShare(expense, 'u3')).toBe(0)
  })

  test('computes exact shares in fixed member-ID order', () => {
    const expense = { amount: 100000, participantIds: ['u3', 'u2', 'u1'] }
    expect(userShare(expense, 'u1')).toBe(33334)
    expect(userShare(expense, 'u2')).toBe(33333)
    expect(userShare(expense, 'u3')).toBe(33333)
  })

  test('uses persisted obligation amounts for previously recorded splits', () => {
    const expense = {
      amount: 3, paidBy: 'u2', participantIds: ['u2', 'u1'],
      obligations: [{ debtorId: 'u1', amount: 1 }],
    }
    expect(userShare(expense, 'u1')).toBe(1)
    expect(userShare(expense, 'u2')).toBe(2)
  })
})

describe('debtStatusMeta', () => {
  test('maps debt status codes to display labels and tones', () => {
    expect(debtStatusMeta('settled')).toEqual({ label: 'Settled', tone: 'settled' })
    expect(debtStatusMeta('pending')).toEqual({
      label: 'Pending confirmation',
      tone: 'pending',
    })
    expect(debtStatusMeta('unpaid')).toEqual({ label: 'Unpaid', tone: 'unpaid' })
  })
})
test('stored allocations override recomputation, including zero and absent shares', () => {
  const expense = {
    amount: 3, paidBy: 'a', participantIds: ['a', 'b', 'z'],
    shares: [{ participantId: 'a', amount: 1 }, { participantId: 'b', amount: 0 }, { participantId: 'z', amount: 2 }],
  }
  expect(userShare(expense, 'z')).toBe(2)
  expect(userShare(expense, 'b')).toBe(0)
  expect(userShare(expense, 'other')).toBe(0)
})
