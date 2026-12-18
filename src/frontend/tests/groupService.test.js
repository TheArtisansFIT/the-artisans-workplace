import { request } from '../services/httpClient.js'
import {
  removeMemberFromApi,
  fetchGroupMembers,
  isApiGroup,
  findGroupByInviteToken,
} from '../services/groupService.js'

jest.mock('../services/httpClient.js', () => ({ request: jest.fn() }))

describe('groupService', () => {
  beforeEach(() => {
    request.mockReset()
  })

  test('removeMemberFromApi calls the group member DELETE endpoint', async () => {
    request.mockResolvedValue({ status: 'ok' })
    await removeMemberFromApi('grp_1', 'usr_2')
    expect(request).toHaveBeenCalledWith('/groups/grp_1/members/usr_2', {
      method: 'DELETE',
    })
  })

  test('fetchGroupMembers calls the members endpoint and maps userId to id', async () => {
    request.mockResolvedValue({
      members: [
        {
          userId: 'usr_a',
          displayName: 'Alice',
          email: 'alice@example.com',
          role: 'Organizer',
          joinedAt: '2026-01-01',
        },
        {
          userId: 'usr_b',
          displayName: 'Bob',
          email: 'bob@example.com',
          role: 'Member',
          joinedAt: '2026-01-02',
        },
      ],
    })

    const members = await fetchGroupMembers('grp_1')

    expect(request).toHaveBeenCalledWith('/groups/grp_1/members')
    expect(members).toEqual([
      {
        id: 'usr_a',
        name: 'Alice',
        email: 'alice@example.com',
        role: 'Organizer',
        joinedAt: '2026-01-01',
        color: '#5a4a87',
      },
      {
        id: 'usr_b',
        name: 'Bob',
        email: 'bob@example.com',
        role: 'Member',
        joinedAt: '2026-01-02',
        color: '#5a4a87',
      },
    ])
  })

  test('isApiGroup flags api-backed groups', () => {
    expect(isApiGroup({ source: 'api', id: 'grp_1' })).toBe(true)
    expect(isApiGroup({ id: 'grp_1' })).toBe(true)
    expect(isApiGroup({ id: 'dalat-2026', source: 'seed' })).toBe(false)
    expect(isApiGroup(null)).toBe(false)
  })

  test('findGroupByInviteToken matches a group by invite token', () => {
    const groups = [{ id: 'dalat-2026', inviteToken: 'Xk3p9Qa2' }]
    expect(findGroupByInviteToken(groups, 'Xk3p9Qa2')).toEqual(groups[0])
    expect(findGroupByInviteToken(groups, 'unknown')).toBeNull()
  })
})
