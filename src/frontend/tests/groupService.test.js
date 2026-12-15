import { request } from '../services/httpClient.js'
import {
  removeMemberFromApi,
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
