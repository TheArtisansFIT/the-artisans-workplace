import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, Copy, Link2, LogOut, Share2, Trash2, UsersRound } from 'lucide-react'
import Avatar from '../ui/Avatar.jsx'
import Badge from '../ui/Badge.jsx'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'
import Notice from '../ui/Notice.jsx'
import QrPlaceholder from '../ui/QrPlaceholder.jsx'
import { getMember, getMembers } from '../../services/memberService.js'
import { formatDate, formatVND } from '../../utils/format.js'
import { groupExpenses } from '../../utils/selectors.js'
import { useData } from '../../context/DataContext.jsx'

export default function MembersTab({ group, expenses, currentUserId }) {
  const navigate = useNavigate()
  const { removeMemberFromGroup, profile, debts } = useData()
  const [copied, setCopied] = useState(false)
  const [shared, setShared] = useState('')
  const [removing, setRemoving] = useState(null)
  const [removeError, setRemoveError] = useState('')
  const [leaveModalOpen, setLeaveModalOpen] = useState(false)
  const [leaveError, setLeaveError] = useState('')
  const [leaving, setLeaving] = useState(false)
  const currentMember = { id: currentUserId, name: profile?.displayName ?? currentUserId }
  const inviteUrl = `${window.location.origin}/join/${group.inviteToken}`
  const groupMembers = group.members ?? getMembers(group.memberIds, currentMember)
  const list = groupExpenses(expenses, group.id)
  const total = list.reduce((sum, expense) => sum + expense.amount, 0)
  const isOrganizer = group.organizerId === currentUserId
  const userGroupDebts = debts.filter(
    (debt) => debt.groupId === group.id && (debt.from === currentUserId || debt.to === currentUserId),
  )
  // Only pending debts the current user still owes block leaving; a pending
  // repayment reported to them (they are the creditor) does not trap them.
  const hasPendingDebts = userGroupDebts.some(
    (debt) => debt.from === currentUserId && debt.status === 'pending',
  )
  // Only debts the current user still owes block leaving; money owed TO
  // them (e.g. the organizer waiting for members to pay back) does not.
  const hasUnsettledDebts = userGroupDebts.some(
    (debt) => debt.from === currentUserId && debt.status !== 'settled',
  )

  // The organizer may leave their own group only when they are the only
  // active member; otherwise the group would be left with members but no
  // organizer (an orphaned group).
  const isSoloOrganizer = isOrganizer && groupMembers.length === 1
  const leaveBlocker = isOrganizer && !isSoloOrganizer
    ? 'The group organizer cannot leave while other members are present.'
    : hasPendingDebts
      ? 'You cannot leave the group while you have pending repayment confirmations.'
      : hasUnsettledDebts
        ? 'You cannot leave the group while you have unsettled debts.'
        : ''

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(inviteUrl)
      setCopied(true)
      setShared('Link copied to the clipboard.')
      window.setTimeout(() => setCopied(false), 2200)
    } catch {
      setShared('Copy the link from the field above.')
    }
  }

  const shareLink = async () => {
    if (navigator.share) {
      try {
        await navigator.share({
          title: `Join ${group.name} on SplitNest`,
          text: `You are invited to ${group.name} on SplitNest.`,
          url: inviteUrl,
        })
        setShared('Invitation shared.')
      } catch {
        // The user closed the share sheet; no error message is needed.
      }
      return
    }
    await copyLink()
  }

  const handleRemove = async (memberId) => {
    setRemoveError('')
    setRemoving(memberId)
    try {
      await removeMemberFromGroup(group.id, memberId)
      setRemoving(null)
    } catch (error) {
      setRemoving(null)
      setRemoveError(error.message || 'Could not remove this member. Please try again.')
    }
  }

  const handleLeave = async () => {
    if (leaving) return
    setLeaveError('')
    setLeaving(true)
    try {
      await removeMemberFromGroup(group.id, currentUserId)
      setLeaveModalOpen(false)
      navigate('/groups')
    } catch (error) {
      setLeaveError(error.message || 'Could not leave this group. Please try again.')
    } finally {
      setLeaving(false)
    }
  }

  const memberHasUnsettledDebts = (memberId) =>
    debts.some(
      (debt) =>
        debt.groupId === group.id &&
        (debt.from === memberId || debt.to === memberId) &&
        debt.status !== 'settled',
    )

  const canRemove = (memberId) => {
    if (memberId === currentUserId) return !leaveBlocker
    if (!isOrganizer) return false
    if (memberId === group.organizerId) return false
    if (groupMembers.length <= 1) return false
    if (memberHasUnsettledDebts(memberId)) return false
    return true
  }

  return (
    <>
      {removeError && (
        <Notice tone="error" role="alert" style={{ marginBottom: 14 }}>
          {removeError}
        </Notice>
      )}
      <div className="group-panels">
        <section className="table-wrap" aria-label="Group members">
          <table className="table">
            <thead>
              <tr>
                <th>Member</th>
                <th>Email</th>
                <th>Role</th>
                <th>Joined</th>
                <th style={{ width: 130 }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {groupMembers.map((member) => (
                <tr key={member.id}>
                  <td>
                    <div className="person">
                      <Avatar member={member} size="sm" />
                      <span className="member-name">
                        {member.name}
                        {member.id === currentUserId && <span className="you">(you)</span>}
                      </span>
                    </div>
                  </td>
                  <td>{member.email}</td>
                  <td>
                    <Badge tone={member.id === group.organizerId ? 'primary' : 'neutral'}>
                      {member.id === group.organizerId ? 'Organizer' : 'Member'}
                    </Badge>
                  </td>
                  <td>{formatDate(member.joinedAt ?? group.createdAt)}</td>
                  <td>
                    <div className="table__actions">
                      {member.id === currentUserId ? (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setLeaveError('')
                            setLeaveModalOpen(true)
                          }}
                          icon={LogOut}
                        >
                          Leave
                        </Button>
                      ) : isOrganizer ? (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleRemove(member.id)}
                          disabled={!canRemove(member.id) || removing === member.id}
                          loading={removing === member.id}
                          icon={Trash2}
                          title={
                            memberHasUnsettledDebts(member.id)
                              ? 'Settle this member’s debts before removing them'
                              : undefined
                          }
                        >
                          Remove
                        </Button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <aside className="group-side">
          <section className="panel">
            <div className="panel__head">
              <div>
                <h2 className="panel__title">Group overview</h2>
              </div>
            </div>
            <span className="muted small">Total recorded</span>
            <div className="group-side__amount">{formatVND(total)}</div>
            <div className="summary-row">
              <span>Shared expenses</span>
              <strong>{list.length}</strong>
            </div>
            <div className="summary-row">
              <span>Created by</span>
              <strong>{groupMembers.find((member) => member.id === group.organizerId)?.name ?? getMember(group.organizerId)?.name ?? group.organizerId}</strong>
            </div>
            <div className="summary-row">
              <span>Created on</span>
              <strong>{formatDate(group.createdAt)}</strong>
            </div>
            <Notice tone="neutral">
              Only group members can view this information.
            </Notice>
            <Button
              variant="danger-ghost"
              icon={LogOut}
              onClick={() => {
                setLeaveError('')
                setLeaveModalOpen(true)
              }}
              style={{ marginTop: 12, width: '100%' }}
            >
              Leave group
            </Button>
          </section>
        </aside>
      </div>

      {leaveModalOpen && (
        <Modal
          title="Leave group"
          description={`Are you sure you want to leave ${group.name}?`}
          onClose={() => !leaving && setLeaveModalOpen(false)}
          footer={
            <>
              <Button variant="ghost" onClick={() => setLeaveModalOpen(false)} disabled={leaving}>
                Cancel
              </Button>
              <Button
                variant="danger"
                icon={LogOut}
                onClick={handleLeave}
                loading={leaving}
                disabled={Boolean(leaveBlocker) || leaving}
              >
                Leave group
              </Button>
            </>
          }
        >
          {leaveError && (
            <Notice tone="error" role="alert" style={{ marginBottom: 12 }}>
              {leaveError}
            </Notice>
          )}
          {leaveBlocker ? (
            <Notice tone="warning" role="alert">
              {leaveBlocker}
            </Notice>
          ) : (
            <Notice tone="info">
              {isOrganizer
                ? 'You are the organizer of this group. Leaving will remove this group from your active groups.'
                : 'Leaving will remove this group from your active groups and revoke your access to its expenses and debts.'}
            </Notice>
          )}
        </Modal>
      )}

      {isOrganizer ? (
        <section className="panel" id="invite" style={{ marginTop: 20 }}>
        <div className="panel__head">
          <div>
            <h2 className="panel__title">Invite members</h2>
            <p className="panel__subtitle">
              Share a join link or let friends scan its QR code. The QR opens the same web invitation.
            </p>
          </div>
          <Badge tone="primary">Private invite</Badge>
        </div>

        <div className="invite-layout">
          <div>
            <QrPlaceholder
              value={inviteUrl}
              label={`Invitation QR code for ${group.name}`}
            />
            <p className="qr-caption">Scan with a phone camera to open the web join page.</p>
          </div>

          <div className="invite-copy">
            <span className="label">Invite link</span>
            <div className="link-box">
              <Link2 size={15} aria-hidden="true" className="muted" />
              <span>{inviteUrl}</span>
            </div>

            <div className="invite-actions">
              <Button variant="outline" icon={copied ? Check : Copy} onClick={copyLink}>
                {copied ? 'Copied' : 'Copy link'}
              </Button>
              <Button icon={Share2} onClick={shareLink}>
                Share
              </Button>
            </div>

            {shared && (
              <p className="help" role="status">
                {shared}
              </p>
            )}

            <Notice tone="warning">
              Anyone who signs in with this link can join. Share it only with people you trust.
            </Notice>

            <div className="inline" style={{ gap: 7 }}>
              <UsersRound size={14} aria-hidden="true" className="muted" />
              <span className="muted small">{groupMembers.length} people already in this group</span>
            </div>
          </div>
        </div>
      </section>
      ) : (
        <></>
      )}
    </>
  )
}
