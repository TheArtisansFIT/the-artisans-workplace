import { act } from 'react'
import { createRoot } from 'react-dom/client'

jest.mock('../context/AuthContext.jsx')
jest.mock('../services/httpClient.js')
jest.mock('../services/storage.js')

import { DataProvider, useData } from '../context/DataContext.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { request } from '../services/httpClient.js'
import { readStoredData } from '../services/storage.js'

const mockUseAuth = jest.mocked(useAuth)
const mockRequest = jest.mocked(request)
const mockReadStoredData = jest.mocked(readStoredData)

const apiGroup = { id: 'grp_1', source: 'api', name: 'Trip', organizerId: 'usr_1', memberIds: ['usr_1'] }

let captured
function Probe() {
  captured = useData()
  return null
}

function renderProvider() {
  const container = document.createElement('div')
  document.body.appendChild(container)
  const root = createRoot(container)
  act(() => {
    root.render(
      <DataProvider>
        <Probe />
      </DataProvider>,
    )
  })
  return {
    container,
    cleanup: () => act(() => {
      root.unmount()
      document.body.removeChild(container)
    }),
  }
}

const paths = () => mockRequest.mock.calls.map(([p]) => p)

beforeEach(() => {
  jest.useFakeTimers()
  jest.clearAllMocks()
  mockUseAuth.mockReturnValue({
    user: { id: 'usr_1', name: 'Me' },
    isAuthenticated: true,
  })
  mockReadStoredData.mockReturnValue({ groups: [apiGroup], expenses: [], debts: [] })
  captured = undefined
})

afterEach(() => {
  jest.useRealTimers()
})

test('fetches the full group payload on mount, then polls debts only without a refetch loop', async () => {
  const { cleanup } = renderProvider()
  // Flush mount effects and the async group fetches.
  await act(async () => {})

  expect(paths()).toContain('/groups/grp_1/expenses')
  expect(paths()).toContain('/groups/grp_1/debts')
  expect(paths()).toContain('/groups/grp_1/members')

  // Advance one polling interval: only debts should be refetched.
  mockRequest.mockClear()
  act(() => {
    jest.advanceTimersByTime(15000)
  })
  await act(async () => {})

  const pollPaths = paths()
  expect(pollPaths).toContain('/groups/grp_1/debts')
  expect(pollPaths).not.toContain('/groups/grp_1/expenses')
  expect(pollPaths).not.toContain('/groups/grp_1/members')

  // Completing the debt poll must not trigger another fetch immediately
  // (that would be the refetch loop). Only the scheduled interval may poll.
  mockRequest.mockClear()
  act(() => {
    jest.advanceTimersByTime(100)
  })
  await act(async () => {})
  expect(mockRequest).not.toHaveBeenCalled()

  // The next scheduled poll still happens and remains debts-only.
  mockRequest.mockClear()
  act(() => {
    jest.advanceTimersByTime(15000)
  })
  await act(async () => {})
  const nextPollPaths = paths()
  expect(nextPollPaths).toContain('/groups/grp_1/debts')
  expect(nextPollPaths).not.toContain('/groups/grp_1/expenses')
  expect(nextPollPaths).not.toContain('/groups/grp_1/members')
  expect(nextPollPaths.length).toBe(1)

  cleanup()
})

test('refreshes debts on window focus without refetching expenses or members', async () => {
  const { cleanup } = renderProvider()
  await act(async () => {})
  mockRequest.mockClear()

  act(() => {
    window.dispatchEvent(new window.FocusEvent('focus'))
  })
  await act(async () => {})

  const focusPaths = paths()
  expect(focusPaths).toContain('/groups/grp_1/debts')
  expect(focusPaths).not.toContain('/groups/grp_1/expenses')
  expect(focusPaths).not.toContain('/groups/grp_1/members')
  cleanup()
})

test('clears the polling interval on unmount so no further requests are made', async () => {
  const { cleanup } = renderProvider()
  await act(async () => {})
  mockRequest.mockClear()

  cleanup()

  act(() => {
    jest.advanceTimersByTime(100000)
  })
  await act(async () => {})
  expect(mockRequest).not.toHaveBeenCalled()
})

