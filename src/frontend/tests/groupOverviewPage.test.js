import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { StaticRouter } from 'react-router-dom'
import GroupOverviewPage from '../pages/GroupOverviewPage.jsx'

const mockNavigate = jest.fn()
jest.mock('react-router-dom', () => ({
  ...jest.requireActual('react-router-dom'),
  useNavigate: () => mockNavigate,
  useParams: () => ({ groupId: 'grp_1' }),
  useLocation: () => ({ pathname: '/groups/grp_1/expenses' }),
  useSearchParams: () => [new URLSearchParams()],
}))
jest.mock('../context/AuthContext.jsx')
jest.mock('../context/DataContext.jsx')
// Tab panels are not relevant to the header invite-button visibility.
jest.mock('../components/groups/ExpensesTab.jsx', () => () => null)
jest.mock('../components/groups/DebtsTab.jsx', () => () => null)
jest.mock('../components/groups/MembersTab.jsx', () => () => null)

import { useAuth } from '../context/AuthContext.jsx'
import { useData } from '../context/DataContext.jsx'

const mockUseAuth = jest.mocked(useAuth)
const mockUseData = jest.mocked(useData)

const baseUser = { id: 'usr_1', name: 'Test User', email: 'test@example.com' }
const baseGroup = {
  id: 'grp_1',
  name: 'Test Group',
  description: 'A test group',
  organizerId: 'usr_1',
  memberIds: ['usr_1', 'usr_2'],
  inviteToken: 'test-token',
  createdAt: '2026-10-20',
}

const setupMocks = (overrides = {}) => {
  mockUseAuth.mockReturnValue({
    isAuthenticated: true,
    user: baseUser,
    ...overrides.auth,
  })

  mockUseData.mockReturnValue({
    getGroup: () => baseGroup,
    expenses: [],
    debts: [],
    currentUserId: 'usr_1',
    apiGroupIds: new Set(),
    apiGroups: {},
    refreshApiGroups: jest.fn(),
    ...overrides.data,
  })
}

const renderPage = async () => {
  const container = document.createElement('div')
  document.body.appendChild(container)
  const root = createRoot(container)
  await act(async () => {
    root.render(
      <StaticRouter location="/groups/grp_1/expenses">
        <GroupOverviewPage />
      </StaticRouter>
    )
    await Promise.resolve()
  })
  return {
    container,
    cleanup: () => {
      act(() => {
        root.unmount()
        document.body.removeChild(container)
      })
    },
  }
}

const renderAndWait = async () => {
  const { container, cleanup } = await renderPage()
  const html = container.innerHTML
  cleanup()
  return html
}

beforeEach(() => {
  jest.clearAllMocks()
  setupMocks()
})

describe('GroupOverviewPage invite button visibility', () => {
  describe('organizer', () => {
    test('renders the Invite members button', async () => {
      const html = await renderAndWait()
      expect(html).toContain('Invite members')
    })
  })

  describe('regular member', () => {
    beforeEach(() => {
      setupMocks({
        data: { currentUserId: 'usr_2' },
      })
    })

    test('hides the Invite members button', async () => {
      const html = await renderAndWait()
      expect(html).not.toContain('Invite members')
    })
  })
})
