export const characterCount = (value) => [...value].length

export const EXPENSE_DESCRIPTION_MAX = 255
export const EXPENSE_AMOUNT_MAX = 1_000_000_000

export function parseExpenseAmount(value) {
  if (!['string', 'number'].includes(typeof value) || !/^\d+$/.test(String(value))) return null
  const amount = Number(value)
  return amount >= 1 && amount <= EXPENSE_AMOUNT_MAX && Number.isSafeInteger(amount) ? amount : null
}
