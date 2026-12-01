import { splitEqually, sumShares } from '../utils/split.js'

describe('splitEqually', () => {
  test('splits an evenly divisible VND amount equally across participants', () => {
    expect(splitEqually(300000, ['u1', 'u2', 'u3'])).toEqual({
      u1: 100000,
      u2: 100000,
      u3: 100000,
    })
  })

  test('distributes leftover dong one by one in participant order', () => {
    const shares = splitEqually(100000, ['u1', 'u2', 'u3'])
    expect(shares).toEqual({
      u1: 33334,
      u2: 33333,
      u3: 33333,
    })
    // Ensure total shares always match the original expense amount.
    expect(sumShares(shares)).toBe(100000)
  })

  test('deduplicates repeated participant IDs', () => {
    expect(splitEqually(200000, ['u1', 'u1', 'u2'])).toEqual({
      u1: 100000,
      u2: 100000,
    })
  })

  test('returns an empty object when there are no participants', () => {
    expect(splitEqually(150000, [])).toEqual({})
  })

  test('clamps negative or invalid amounts to 0', () => {
    expect(splitEqually(-50000, ['u1', 'u2'])).toEqual({ u1: 0, u2: 0 })
    expect(splitEqually('not-a-number', ['u1'])).toEqual({ u1: 0 })
  })
})

describe('sumShares', () => {
  test('sums all share values and handles nullish input', () => {
    expect(sumShares({ u1: 40000, u2: 60000 })).toBe(100000)
    expect(sumShares(null)).toBe(0)
    expect(sumShares(undefined)).toBe(0)
  })
})
