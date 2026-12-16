import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { StaticRouter } from 'react-router-dom'
import JoinGroupPage from '../pages/JoinGroupPage'

const mockNavigate = jest.fn()
jest.mock('react-router-dom', () => ({
  ...jest.requireActual('react-router-dom'),
  useNavigate: () => mockNavigate,
  useParams: () => ({ inviteToken: 'test-code' }),
}))
jest.mock('../context/AuthContext.jsx')
jest.mock('../context/DataContext.jsx')
jest.mock('../services/groupService.js')
jest.mock('../services/memberService.js')

import { useAuth } from '../context/AuthContext.jsx'
import { useData } from '../context/DataContext.jsx'
import {
  previewApiInvitation,
  findGroupByInviteToken,
  isApiGroup,
} from '../services/groupService.js'
import { getMember } from '../services/memberService.js'

const mockUseAuth = jest.mocked(useAuth)
const mockUseData = jest.mocked(useData)
const mockPreviewApiInvitation = jest.mocked(previewApiInvitation)
const mockFindGroupByInviteToken = jest.mocked(findGroupByInviteToken)
const mockIsApiGroup = jest.mocked(isApiGroup)
const mockGetMember = jest.mocked(getMember)

const baseUser = { id: 'usr_1', name: 'Test User', email: 'test@example.com' }
const baseGroup = {
  id: 'grp_1',
  name: 'Test Group',
  description: 'A test group',
  memberIds: ['usr_1', 'usr_2'],
  organizerId: 'usr_1',
  createdAt: '2026-10-20',
}

const setupMocks = (overrides = {}) => {
  mockUseAuth.mockReturnValue({
    isAuthenticated: true,
    user: baseUser,
    ...overrides.auth,
  })

  mockUseData.mockReturnValue({
    groups: [],
    currentUserId: 'usr_1',
    joinGroup: jest.fn(),
    joinServerGroup: jest.fn().mockResolvedValue({}),
    ...overrides.data,
  })

  mockPreviewApiInvitation.mockResolvedValue({
    invitation: { joinCode: 'test-code', groupId: 'grp_1' },
    group: { id: 'grp_1', name: 'Test Group', memberCount: 1 },
    alreadyMember: false,
    myRole: null,
    ...overrides.preview,
  })

  mockFindGroupByInviteToken.mockReturnValue(
    overrides.findGroupByInviteToken ?? null
  )
  mockIsApiGroup.mockReturnValue(overrides.isApiGroup ?? false)
  mockGetMember.mockImplementation((member) => ({
    id: member?.id ?? 'usr_1',
    name: member?.name ?? 'Test User',
    color: '#5a4a87',
    ...overrides.getMember,
  }))
}

const renderPage = async () => {
  const container = document.createElement('div')
  document.body.appendChild(container)
  const root = createRoot(container)
  await act(async () => {
    root.render(
      <StaticRouter location="/join/test-code">
        <JoinGroupPage />
      </StaticRouter>
    )
    // Allow the useEffect (previewApiInvitation) to resolve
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

describe('JoinGroupPage', () => {
  describe('not authenticated', () => {
    beforeEach(() => {
      mockUseAuth.mockReturnValue({ isAuthenticated: false, user: null })
    })

    test('renders sign-in prompt', async () => {
      const html = await renderAndWait()
      expect(html).toContain('Sign in to join')
      expect(html).not.toContain('Join this group')
      expect(html).not.toContain('You are already in this group')
    })
  })

  describe('loading invitation', () => {
    test('renders loading state while previewing', async () => {
      mockPreviewApiInvitation.mockReturnValue(new Promise(() => {}))
      const html = await renderAndWait()
      expect(html).toContain('Loading invitation…')
      expect(html).not.toContain('This invite link is not valid')
    })
  })

  describe('invalid or expired invitation', () => {
    beforeEach(() => {
      mockPreviewApiInvitation.mockRejectedValue(
        new Error('Invitation not found or has expired.')
      )
    })

    test('renders invalid invitation message and API error', async () => {
      const html = await renderAndWait()
      expect(html).toContain('This invite link is not valid')
      expect(html).toContain('Invitation not found or has expired.')
      expect(html).not.toContain('Join this group')
      expect(html).not.toContain('You are already in this group')
    })
  })

  describe('already a member (local group)', () => {
    beforeEach(() => {
      mockFindGroupByInviteToken.mockReturnValue(baseGroup)
      mockIsApiGroup.mockReturnValue(false)
    })

    test('renders already-member view when user is a member', async () => {
      const html = await renderAndWait()
      expect(html).toContain('You are already in this group')
      expect(html).toContain('Open group')
      expect(html).not.toContain('Join this group')
    })

    test('renders join view when user is not a member', async () => {
      mockUseData.mockReturnValue({
        groups: [baseGroup],
        currentUserId: 'usr_999', // not a member
        joinGroup: jest.fn(),
        joinServerGroup: jest.fn().mockResolvedValue({}),
      })
      const html = await renderAndWait()
      expect(html).toContain('Join this group?')
      expect(html).not.toContain('You are already in this group')
    })
  })

  describe('can join (API group, not yet a member)', () => {
    beforeEach(() => {
      mockFindGroupByInviteToken.mockReturnValue(null)
      mockIsApiGroup.mockReturnValue(false)
      // preview alreadyMember defaults to false from setupMocks
    })

    test('renders join view', async () => {
      const html = await renderAndWait()
      expect(html).toContain('Join this group?')
      expect(html).not.toContain('You are already in this group')
    })
  })

  describe('already a member (API group via preview)', () => {
    beforeEach(() => {
      mockFindGroupByInviteToken.mockReturnValue(null)
      mockIsApiGroup.mockReturnValue(false)
      mockPreviewApiInvitation.mockResolvedValue({
        invitation: { joinCode: 'test-code', groupId: 'grp_1' },
        group: { id: 'grp_1', name: 'Test Group', memberCount: 2 },
        alreadyMember: true,
        myRole: 'Member',
      })
    })

    test('renders already-member view', async () => {
      const html = await renderAndWait()
      expect(html).toContain('You are already in this group')
      expect(html).not.toContain('Join this group')
    })
  })

  test('does not throw ReferenceError for alreadyMember', async () => {
    // Regression test for the original bug:
    // ReferenceError: alreadyMember is not defined at JoinGroupPage.jsx:143
    await expect(renderAndWait()).resolves.toBeDefined()
  })

  describe('confirm join flow', () => {
    test('submits join request, prevents duplicate submissions, and redirects on success', async () => {
      let resolveJoin
      const joinPromise = new Promise((resolve) => {
        resolveJoin = resolve
      })
      const joinServerGroup = jest.fn().mockReturnValue(joinPromise)
      setupMocks({ data: { joinServerGroup } })

      const { container, cleanup } = await renderPage()
      const button = container.querySelector('button')
      expect(button.textContent).toContain('Join group')

      await act(async () => {
        button.click()
        button.click()
      })

      expect(joinServerGroup).toHaveBeenCalledTimes(1)
      expect(joinServerGroup).toHaveBeenCalledWith('test-code')
      expect(button.disabled).toBe(true)
      expect(button.textContent).toContain('Joining…')

      await act(async () => {
        resolveJoin({ id: 'grp_1' })
        await Promise.resolve()
      })

      expect(mockNavigate).toHaveBeenCalledWith('/groups/grp_1?tab=expenses', {
        replace: true,
      })
      cleanup()
    })

    test('displays error and stays on page when join fails', async () => {
      const joinServerGroup = jest
        .fn()
        .mockRejectedValue(new Error('This group has reached its member capacity.'))
      setupMocks({ data: { joinServerGroup } })

      const { container, cleanup } = await renderPage()
      const button = container.querySelector('button')

      await act(async () => {
        button.click()
        await Promise.resolve()
      })

      const alert = container.querySelector('[role="alert"]')
      expect(alert).not.toBeNull()
      expect(alert.textContent).toBe('This group has reached its member capacity.')
      expect(button.disabled).toBe(false)
      expect(mockNavigate).not.toHaveBeenCalled()
      cleanup()
    })

    test('joins local group and redirects to group workspace', async () => {
      const joinGroup = jest.fn()
      setupMocks({
        data: { groups: [baseGroup], currentUserId: 'usr_999', joinGroup },
        findGroupByInviteToken: baseGroup,
        isApiGroup: false,
      })

      const { container, cleanup } = await renderPage()
      const button = container.querySelector('button')

      await act(async () => {
        button.click()
        await Promise.resolve()
      })

      expect(joinGroup).toHaveBeenCalledWith('grp_1')
      expect(mockNavigate).toHaveBeenCalledWith('/groups/grp_1?tab=expenses', {
        replace: true,
      })
      cleanup()
    })
  })
})
