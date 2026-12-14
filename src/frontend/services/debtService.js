import { initialDebts } from '../data/seedData.js'
import { request } from './httpClient.js'

const groupPath = (id) => `/groups/${encodeURIComponent(id)}`

export function normalizeDebt(debt) {
  const report = debt.latestReport
  return {
    ...debt,
    from: debt.debtorId,
    to: debt.creditorId,
    status: debt.status === 'paid' ? 'settled' : debt.status,
    reportedAt: report?.createdAt,
    confirmedAt: report?.status === 'confirmed' ? report.decidedAt : undefined,
    lastRejection: report?.status === 'rejected' ? { rejectedAt: report.decidedAt } : undefined,
  }
}

export async function fetchGroupDebts(groupId) {
  const result = await request(`${groupPath(groupId)}/debts`)
  return result.debts.map(normalizeDebt)
}

export async function submitRepayment(debt) {
  const result = await request(
    `${groupPath(debt.groupId)}/debts/${encodeURIComponent(debt.id)}/repayment-reports`,
    { method: 'POST' },
  )
  return { report: result.report, debt: normalizeDebt(result.debt) }
}

export async function decideRepayment(debt, decision) {
  if (debt.latestReport?.status !== 'pending') throw new Error('There is no pending report to review.')
  const result = await request(
    `${groupPath(debt.groupId)}/repayment-reports/${encodeURIComponent(debt.latestReport.id)}/${decision}`,
    { method: 'POST' },
  )
  return { report: result.report, debt: normalizeDebt(result.debt) }
}

export function listInitialDebts() {
  return initialDebts
}

export function reportRepayment(debt, values) {
  return {
    ...debt,
    status: 'pending',
    method: values.method,
    paymentDate: values.date,
    reference: values.reference?.trim() ?? '',
    reportedAt: new Date().toISOString(),
  }
}

export function confirmRepayment(debt) {
  return { ...debt, status: 'settled', confirmedAt: new Date().toISOString() }
}

export function rejectRepayment(debt, reason) {
  return {
    ...debt,
    status: 'unpaid',
    lastRejection: {
      reason: reason?.trim() || 'No matching transfer was found.',
      rejectedAt: new Date().toISOString(),
    },
  }
}
