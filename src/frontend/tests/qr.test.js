import { buildQrMatrix } from '../utils/qr.js'

describe('buildQrMatrix', () => {
  test('produces a 21x21 (441-cell) boolean matrix deterministically', () => {
    const first = buildQrMatrix('SPLITNEST-INVITE-123')
    const second = buildQrMatrix('SPLITNEST-INVITE-123')

    expect(first).toHaveLength(441)
    expect(first.every((cell) => typeof cell === 'boolean')).toBe(true)
    expect(first).toEqual(second)
  })

  test('includes dark outer border in the top-left 7x7 finder pattern', () => {
    const matrix = buildQrMatrix('SPLITNEST-INVITE-123')
    // Top-left corner (row 0, col 0) and center of finder (row 3, col 3) must be dark.
    expect(matrix[0]).toBe(true)
    expect(matrix[3 * 21 + 3]).toBe(true)
  })
})
