import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import DebtsTab from '../components/groups/DebtsTab'

jest.mock('../context/DataContext.jsx')

import { useData } from '../context/DataContext.jsx'

const mockUseData = jest.mocked(useData)

const group = {
  id: 'grp_1',
  name: 'Da Lat Trip',
  organizerId: 'usr_owner',
  members: [
    { id: 'usr_owner', name: 'Owner' },
    { id: 'usr_debtor', name: 'Debtor' },
  ],
}
const expenses = [{ id: 'exp_1', description: 'Dinner' }]
const pendingDebt = {
  id: 'obg_1',
  groupId: 'grp_1',
  expenseId: 'exp_1',
  from: 'usr_debtor',
  to: 'usr_owner',
  amount: 50000,
  status: 'pending',
  reportedAt: '2026-11-20T00:00:00Z',
}
const unpaidDebt = { ...pendingDebt, status: 'unpaid', reportedAt: undefined }

const renderTab = async () => {
  const container = document.createElement('div')
  document.body.appendChild(container)
  const root = createRoot(container)
  await act(async () => {
    root.render(
      <MemoryRouter>
        <DebtsTab
          group={group}
          expenses={expenses}
          debts={[pendingDebt]}
          currentUserId="usr_owner"
        />
      </MemoryRouter>,
    )
  })
  return {
    container,
    cleanup: () => act(() => { root.unmount(); document.body.removeChild(container) }),
  }
}

beforeEach(() => {
  jest.clearAllMocks()
  mockUseData.mockReturnValue({
    refreshApiGroups: jest.fn(),
  })
})

describe('DebtsTab pending repayment notification (creditor/owner view)', () => {
  test('highlights pending debt with red box instead of accept/reject, and refetches on open', async () => {
    const { container, cleanup } = await renderTab()
    const refresh = mockUseData.mock.results[0].value.refreshApiGroups
    expect(refresh).toHaveBeenCalled()

    // Pending debt row should have a red left border highlight
    const pendingRow = container.querySelector('tbody tr')
    expect(pendingRow).not.toBeNull()
    expect(pendingRow.style.borderLeft).toContain('4px solid')

    // No Confirm or Reject buttons
    const buttons = [...container.querySelectorAll('button, a')].map((n) => n.textContent.trim())
    expect(buttons.some((t) => t.includes('Confirm'))).toBe(false)
    expect(buttons.some((t) => t.includes('Reject'))).toBe(false)

    cleanup()
  })

  test('debtor sees red ! report button next to VietQR on unpaid debt', async () => {
    expect(unpaidDebt.status).toBe('unpaid')
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    await act(async () => {
      root.render(
        <MemoryRouter>
          <DebtsTab group={group} expenses={expenses} debts={[unpaidDebt]} currentUserId="usr_debtor" />
        </MemoryRouter>,
      )
    })
    const reportBtn = container.querySelector('[aria-label="Report repayment"]')
    expect(reportBtn).not.toBeNull()
    expect(reportBtn.textContent.trim()).toBe('!')
    expect(reportBtn.getAttribute('href')).toContain('view=report')
    expect(container.querySelector('[aria-label="Pending repayment reports"]')).toBeNull()
    act(() => { root.unmount(); document.body.removeChild(container) })
  })
})
