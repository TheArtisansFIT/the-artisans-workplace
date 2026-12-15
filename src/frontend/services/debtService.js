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
    lastRejection:
      report?.status === 'rejected'
        ? { rejectedAt: report.decidedAt, reason: report.rejectionReason }
        : undefined,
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

export async function decideRepayment(debt, decision, options = {}) {
  if (debt.latestReport?.status !== 'pending') throw new Error('There is no pending report to review.')
  const trimmedReason = typeof options?.reason === 'string' ? options.reason.trim() : ''
  const requestOptions =
    decision === 'reject' && trimmedReason
      ? { method: 'POST', body: { reason: trimmedReason } }
      : { method: 'POST' }
  const result = await request(
    `${groupPath(debt.groupId)}/repayment-reports/${encodeURIComponent(debt.latestReport.id)}/${decision}`,
    requestOptions,
  )
  return { report: result.report, debt: normalizeDebt(result.debt) }
}

export async function generateVietQr(debt, description) {
  const trimmed = typeof description === 'string' ? description.trim() : ''
  const result = await request(
    `${groupPath(debt.groupId)}/debts/${encodeURIComponent(debt.id)}/vietqr`,
    trimmed ? { method: 'POST', body: { description: trimmed } } : { method: 'POST' },
  )
  return result.vietqr
}

export async function fetchSupportedBanks() {
  const result = await request('/vietqr/banks')
  return result.banks ?? []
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
