import { createId } from '../utils/id.js'

describe('createId', () => {
  test('generates prefixed non-empty unique identifiers', () => {
    const first = createId('exp')
    const second = createId('exp')

    expect(first).toMatch(/^exp-[a-z0-9]+-[a-z0-9]+$/)
    expect(second).toMatch(/^exp-[a-z0-9]+-[a-z0-9]+$/)
    expect(first).not.toBe(second)
  })
})
