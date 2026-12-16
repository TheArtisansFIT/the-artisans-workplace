import { readStoredData, writeStoredData } from '../services/storage.js'

describe('storage service', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  test('returns null when localStorage has no SplitNest records', () => {
    expect(readStoredData()).toBeNull()
  })

  test('writes and reads v2 collections and skips corrupt JSON entries', () => {
    const initial = {
      groups: [{ id: 'g1', name: 'Dalat Trip' }],
      expenses: [{ id: 'e1', groupId: 'g1', amount: 120000 }],
      debts: [{ id: 'd1', groupId: 'g1', amount: 60000, status: 'unpaid' }],
    }

    writeStoredData(initial)
    // Inject a corrupt record to verify resilience against bad localStorage data.
    localStorage.setItem('splitnest.data.v2.expense.corrupt', '{bad-json')

    const restored = readStoredData()
    expect(restored.groups).toEqual(initial.groups)
    expect(restored.expenses).toEqual(initial.expenses)
    expect(restored.debts).toEqual(initial.debts)
  })

  test('syncs updates and deletes removed records incrementally', () => {
    const groupA = { id: 'g1', name: 'Trip A' }
    const groupB = { id: 'g2', name: 'Trip B' }
    const prev = { groups: [groupA, groupB], expenses: [], debts: [] }

    writeStoredData(prev)

    const updatedGroupA = { id: 'g1', name: 'Trip A Updated' }
    writeStoredData({ groups: [updatedGroupA], expenses: [], debts: [] }, prev)

    const restored = readStoredData()
    expect(restored.groups).toEqual([updatedGroupA])
    expect(localStorage.getItem('splitnest.data.v2.group.g2')).toBeNull()
  })

  test('migrates legacy v1 blob into v2 keys and removes the legacy key', () => {
    const legacyPayload = {
      groups: [{ id: 'g_legacy', name: 'Legacy Group' }],
      expenses: [{ id: 'e_legacy', amount: 50000 }],
      debts: [],
    }
    localStorage.setItem('splitnest.data.v1', JSON.stringify(legacyPayload))

    const migrated = readStoredData()
    expect(migrated).toEqual(legacyPayload)
    expect(localStorage.getItem('splitnest.data.v1')).toBeNull()
    expect(localStorage.getItem('splitnest.data.v2.group.g_legacy')).not.toBeNull()
  })
})
