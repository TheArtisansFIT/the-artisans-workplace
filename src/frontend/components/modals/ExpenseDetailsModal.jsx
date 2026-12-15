import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Pencil, Trash2 } from 'lucide-react'
import Avatar from '../ui/Avatar.jsx'
import Badge from '../ui/Badge.jsx'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'
import Notice from '../ui/Notice.jsx'
import { useData } from '../../context/DataContext.jsx'
import { getMember } from '../../services/memberService.js'
import { fetchExpenseDetails } from '../../services/expenseService.js'
import { formatDate, formatVND } from '../../utils/format.js'
import { debtStatusMeta, userShare } from '../../utils/selectors.js'

export default function ExpenseDetailsModal() {
  const { groupId, expenseId } = useParams()
  const navigate = useNavigate()
  const { getGroup, expenses, debts, deleteExpense, currentUserId, profile, apiGroupIds } = useData()
  const currentMember = { id: currentUserId, name: profile?.displayName ?? currentUserId }
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleteError, setDeleteError] = useState('')
  const [isDeleting, setIsDeleting] = useState(false)
  const group = getGroup(groupId)
  const listed = expenses.find((item) => item.groupId === groupId && item.id === expenseId)
  const isApiGroup = apiGroupIds.has(groupId)
  const [detail, setDetail] = useState(null)
  useEffect(() => {
    if (!isApiGroup || !listed) return undefined
    let active = true
    fetchExpenseDetails(groupId, expenseId).then(
      (expense) => { if (active) setDetail({ listed, expense }) },
      (error) => { if (active) setDetail({ listed, error: error.message }) },
    )
    return () => { active = false }
  }, [isApiGroup, groupId, expenseId, listed])
  const expense = isApiGroup ? (detail?.listed === listed ? detail?.expense : null) : listed

  // Resolve member names the same way the members & invite pages do: prefer the
  // group's member list (real names from the API / seed data), then fall back to
  // the member service so unknown ids don't render as "Thành viên".
  const memberById = (memberId) =>
    group?.members?.find(({ id }) => id === memberId) ?? getMember(memberId, currentMember)

  const close = () => navigate(`/groups/${groupId}?tab=expenses`)

  if (!expense) {
    const loading = isApiGroup && listed && detail?.listed !== listed
    return (
      <Modal title={loading ? 'Loading expense…' : 'Expense unavailable'} onClose={close}>
        {!loading && <Notice tone="error">{detail?.listed === listed ? detail?.error ?? 'This expense is no longer available.' : 'This expense is no longer available.'}</Notice>}
      </Modal>
    )
  }

  const payer = memberById(expense.paidBy)
  const participantDebts = debts.filter(
    (debt) => debt.expenseId === expense.id && debt.to === expense.paidBy,
  )
  const isCreator = expense.createdBy === currentUserId
  const equalShare = Math.floor(expense.amount / expense.participantIds.length)
  const unpaidCount = participantDebts.filter((debt) => debt.status !== 'settled').length

  const handleDelete = async () => {
    setDeleteError('')
    setIsDeleting(true)
    try {
      await deleteExpense(expense.id)
      close()
    } catch (error) {
      setDeleteError(error.message || 'Could not delete this expense. Please try again.')
    } finally {
      setIsDeleting(false)
    }
  }

  if (confirmDelete) {
    return (
      <Modal
        title="Delete this expense?"
        description="This action cannot be undone."
        onClose={() => setConfirmDelete(false)}
        footer={
          <>
            <Button variant="outline" onClick={() => setConfirmDelete(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              icon={Trash2}
              onClick={handleDelete}
              loading={isDeleting}
              disabled={isDeleting}
            >
              Delete expense
            </Button>
          </>
        }
      >
        <p style={{ marginTop: 0, color: 'var(--ink-2)' }}>
          Deleting <strong>“{expense.description}”</strong> also removes the{' '}
          {participantDebts.length} linked debt{participantDebts.length === 1 ? '' : 's'} it created.
        </p>
        {deleteError && (
          <Notice tone="error" role="alert">
            {deleteError}
          </Notice>
        )}
        <Notice tone="warning">
          Delete is only available while the expense is unlocked and you are its creator.
        </Notice>
      </Modal>
    )
  }

  return (
    <Modal
      title="Expense details"
      description={`${group?.name ?? 'Group'} · ${formatDate(expense.date)}`}
      onClose={close}
      size="wide"
      footer={
        <Button variant="outline" onClick={close}>
          Close
        </Button>
      }
    >
      <div className="expense-detail__hero">
        <div>
          <h3>{expense.description}</h3>
          <p>
            Paid by {expense.paidBy === currentUserId ? 'you' : payer?.name ?? expense.paidBy} ·{' '}
            {expense.participantIds.length} participants
          </p>
        </div>
        <span className="expense-detail__amount">{formatVND(expense.amount)}</span>
      </div>

      {isCreator && (
        <div className="expense-detail__actions">
          {expense.locked ? (
            <Button variant="outline" icon={Pencil} disabled>
              Edit
            </Button>
          ) : (
            <Button
              variant="outline"
              icon={Pencil}
              onClick={() =>
                navigate(`/groups/${groupId}/expenses/${expense.id}/edit`)
              }
            >
              Edit
            </Button>
          )}
          <Button
            variant="danger-ghost"
            icon={Trash2}
            onClick={() => setConfirmDelete(true)}
            disabled={expense.locked}
          >
            Delete
          </Button>
        </div>
      )}

      <section className="table-wrap" aria-label="Participant shares">
        <table className="table">
          <thead>
            <tr>
              <th>Participant</th>
              <th>Share</th>
              <th>Repayment</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {expense.participantIds.map((memberId) => {
              const member = memberById(memberId)
              const debt = participantDebts.find((item) => item.from === memberId)
              const isPayer = memberId === expense.paidBy
              const meta = debt ? debtStatusMeta(debt.status) : null

              return (
                <tr key={memberId}>
                  <td>
                    <div className="person">
                      <Avatar member={member} size="sm" />
                      <span className="member-name">
                        {member?.name ?? memberId}
                        {memberId === currentUserId && <span className="you">(you)</span>}
                      </span>
                    </div>
                  </td>
                  <td className="amount">{formatVND(userShare(expense, memberId))}</td>
                  <td>
                    {isPayer ? 'Payer' : debt ? `Owes ${payer?.name ?? expense.paidBy}` : 'No debt recorded'}
                  </td>
                  <td>
                    {isPayer ? (
                      <Badge tone="primary">Payer</Badge>
                    ) : meta ? (
                      <Badge tone={meta.tone}>{meta.label}</Badge>
                    ) : (
                      <Badge>No debt</Badge>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </section>

      <div className="expense-detail__summary">
        {expense.locked ? (
          <Notice tone="warning">
            A repayment request exists. This expense is locked and cannot be edited or deleted, even if the request is rejected.
          </Notice>
        ) : isCreator ? (
          <Notice tone="info">
            Edit and delete are available because you created this expense and no repayment request exists.
          </Notice>
        ) : (
          <Notice tone="neutral">
            Only the expense creator can edit or delete it. You can still review everyone’s share here.
          </Notice>
        )}

        <div className="panel" style={{ marginTop: 14 }}>
          <div className="summary-row">
            <span>Participants</span>
            <strong>{expense.participantIds.length} people</strong>
          </div>
          <div className="summary-row">
            <span>Equal share</span>
            <strong>{formatVND(equalShare)}</strong>
          </div>
          <div className="summary-row">
            <span>Unsettled debts</span>
            <strong>{unpaidCount}</strong>
          </div>
        </div>
      </div>
    </Modal>
  )
}
