import { characterCount, parseExpenseAmount } from '../utils/inputValidation.js'

test('counts Unicode code points rather than UTF-16 units', () => {
  expect(characterCount(' ế😀 '.trim())).toBe(2)
})

test.each(['1', '999999999', '1000000000'])('accepts whole VND input %s', (value) => {
  expect(parseExpenseAmount(value)).toBe(Number(value))
})

test.each(['', '0', '-1', '1000000001', '2e3', '1.00000000000000001', ' 10 ', true])(
  'rejects invalid whole VND input %p', (value) => {
    expect(parseExpenseAmount(value)).toBeNull()
  },
)
