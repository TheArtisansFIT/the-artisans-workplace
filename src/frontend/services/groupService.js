
import { initialGroups, invitedGroups } from '../data/seedData.js'
import { request } from './httpClient.js'

function slugify(value) {
  return value
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/(^-|-$)/g, '')
    .slice(0, 40)
}

export function listInitialGroups() {
  return [...initialGroups, ...invitedGroups]
}

export function findGroup(groups, groupId) {
  return groups.find((group) => group.id === groupId) ?? null
}

// Identify groups backed by the API instead of local seed data.
export function isApiGroup(group) {
  return group?.source === 'api' ||
    (typeof group?.id === 'string' && group.id.startsWith('grp_'))
}

// Find a group using its invitation token.
export function findGroupByInviteToken(groups, inviteToken) {
  return (
    groups.find((group) => group.inviteToken === inviteToken) ?? null
  )
}

// Preview an invitation without joining.
export function previewApiInvitation(code) {
  return request(`/invitations/${encodeURIComponent(code)}`)
}

// Join an API-backed group.
export async function joinApiInvitation(code) {
  const { group, membership } = await request(
    `/invitations/${encodeURIComponent(code)}/join`,
    { method: 'POST' },
  )

  return {
    ...group,
    source: 'api',
    organizerId: group.creatorId,
    memberIds: group.memberIds ?? [membership.userId],
    memberCount: group.memberCount,
    inviteToken: code,
  }
}

// Backward-compatible aliases for existing imports.
export const previewInvitation = previewApiInvitation
export const joinInvitation = joinApiInvitation

// Fetch members of an API-backed group.
export async function fetchGroupMembers(groupId) {
  const { members } = await request(
    `/groups/${encodeURIComponent(groupId)}/members`,
  )

  return members.map(
    ({ userId, displayName, email, role, joinedAt }) => ({
      id: userId,
      name: displayName || 'Member',
      email: email ?? '',
      role,
      joinedAt,
      color: '#5a4a87',
    }),
  )
}

export function createGroup({ name, description, organizerId }) {
  const base = slugify(name) || 'group'

  return {
    id: `${base}-${Math.random().toString(36).slice(2, 6)}`,
    name: name.trim(),
    description: description.trim(),
    currency: 'VND',
    organizerId,
    memberIds: [organizerId],
    createdAt: new Date().toISOString().slice(0, 10),
    inviteToken: Math.random().toString(36).slice(2, 10),
  }
}

export async function createGroupInApi({ name, description }) {
  const result = await request('/groups', {
    method: 'POST',
    body: {
      name: name.trim(),
      description: description.trim(),
    },
  })

  const group = result.group

  return {
    id: group.id,
    source: 'api',
    name: group.name,
    description: group.description,
    currency: 'VND',
    organizerId: group.creatorId,
    memberIds: group.memberIds,
    memberCount: group.memberCount ?? group.memberIds?.length ?? 1,
    createdAt: group.createdAt,
    inviteToken: group.invitation?.joinCode ?? '',
  }
}

export function addMember(group, memberId) {
  if (group.memberIds.includes(memberId)) return group

  return {
    ...group,
    memberIds: [...group.memberIds, memberId],
  }
}

export function removeMember(group, memberId) {
  if (!group.memberIds.includes(memberId)) return group

  return {
    ...group,
    memberIds: group.memberIds.filter((id) => id !== memberId),
  }
}

// Remove a member from an API-backed group.
export async function removeMemberFromApi(groupId, memberId) {
  await request(
    `/groups/${encodeURIComponent(groupId)}/members/${encodeURIComponent(memberId)}`,
    { method: 'DELETE' },
  )
}

export function setMemberRole(group, memberId, role) {
  // Role is informational in the local mock.
  // organizerId remains the source of truth.
  if (role === 'Organizer') {
    return { ...group, organizerId: memberId }
  }

  return group
}
