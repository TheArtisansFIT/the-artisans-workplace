import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Check, QrCode, ShieldCheck, Wallet, X } from 'lucide-react'
import Avatar from '../ui/Avatar.jsx'
import Badge from '../ui/Badge.jsx'
import Button from '../ui/Button.jsx'
import EmptyState from '../ui/EmptyState.jsx'
import Notice from '../ui/Notice.jsx'
import StatCard from '../ui/StatCard.jsx'
import { useData } from '../../context/DataContext.jsx'
import { getMember } from '../../services/memberService.js'
import { formatDate, formatDateTime, formatVND } from '../../utils/format.js'
import { debtStatusMeta, visibleDebts } from '../../utils/selectors.js'

function actionForDebt(debt, group, currentUserId) {
  const base = `/groups/${group.id}/debts/${debt.id}`
  const isDebtor = debt.from === currentUserId
  if (debt.status === 'pending' && !isDebtor) {
    return { label: 'Review repayment', to: `${base}?view=review`, variant: 'primary', icon: ShieldCheck }
  }
  if (debt.status === 'unpaid' && isDebtor) {
    return { label: 'Pay debt', to: `${base}?view=report`, variant: 'primary', icon: ArrowRight }
  }
  if (debt.status === 'unpaid' && !isDebtor) {
    return { label: 'VietQR', to: `${base}?view=vietqr`, variant: 'outline', icon: QrCode }
  }
  if (debt.status === 'settled') {
    return { label: 'View', to: base, variant: 'outline' }
  }
  return { label: 'View status', to: base, variant: 'outline' }
}

export default function DebtsTab({ group, expenses, debts, currentUserId }) {
  const { confirmRepayment, refreshApiGroups } = useData()
  const [busyId, setBusyId] = useState(null)

  // Refetch on open so reports submitted by debtors since login are shown.
  useEffect(() => {
    refreshApiGroups?.()
  }, [refreshApiGroups])
  const [actionError, setActionError] = useState('')
  const [actionSuccess, setActionSuccess] = useState('')

  const list = visibleDebts(debts, group.id, currentUserId)
  const youOwe = list
    .filter((debt) => debt.from === currentUserId && debt.status !== 'settled')
    .reduce((sum, debt) => sum + debt.amount, 0)
  const owedToYou = list
    .filter((debt) => debt.to === currentUserId && debt.status !== 'settled')
    .reduce((sum, debt) => sum + debt.amount, 0)
  const pending = list.filter((debt) => debt.status === 'pending').length
  const pendingReviews = list.filter(
    (debt) => debt.status === 'pending' && debt.to === currentUserId,
  )

  const handleQuickConfirm = async (debt) => {
    if (busyId) return
    setBusyId(debt.id)
    setActionError('')
    setActionSuccess('')
    try {
      await confirmRepayment(debt.id)
      setActionSuccess(`Confirmed repayment of ${formatVND(debt.amount)}.`)
    } catch (error) {
      setActionError(error.message || 'Could not confirm repayment.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <>
      <div className="stat-grid">
        <StatCard label="You owe" value={formatVND(youOwe)} tone="peach" hint="Unsettled debts" />
        <StatCard label="Owed to you" value={formatVND(owedToYou)} tone="success" hint="Waiting to settle" />
        <StatCard label="Pending confirmation" value={pending} tone="lavender" hint="Reports to review" />
      </div>

      <Notice tone="info" className="debts-notice">
        Repayments happen outside SplitNest. A debt is settled only after the receiver confirms the payment.
      </Notice>

      {actionError && (
        <Notice tone="error" role="alert" style={{ marginTop: 12 }}>
          {actionError}
        </Notice>
      )}
      {actionSuccess && (
        <Notice tone="success" style={{ marginTop: 12 }}>
          {actionSuccess}
        </Notice>
      )}

      {pendingReviews.length > 0 && (
        <section
          className="panel"
          aria-label="Pending repayment reports"
          aria-live="polite"
          style={{ marginTop: 18 }}
        >
          <div className="panel__head">
            <div>
              <h2 className="panel__title">Pending repayment reports ({pendingReviews.length})</h2>
              <p className="panel__subtitle">
                Review each reported payment and confirm only after verifying the funds in your account.
              </p>
            </div>
          </div>
          <div style={{ display: 'grid', gap: 12 }}>
            {pendingReviews.map((debt) => {
              const expense = expenses.find((item) => item.id === debt.expenseId)
              const from =
                group.members?.find(({ id }) => id === debt.from) ??
                getMember(debt.from, debt.debtorName ? { id: debt.debtorId, name: debt.debtorName } : undefined)
              const base = `/groups/${group.id}/debts/${debt.id}`

              return (
                <div
                  key={debt.id}
                  style={{
                    display: 'flex',
                    flexWrap: 'wrap',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 12,
                    padding: '12px 14px',
                    borderRadius: 12,
                    border: '1px solid var(--border, #e5e0f0)',
                    background: 'var(--surface-soft, #faf9fc)',
                  }}
                >
                  <div className="person">
                    <Avatar member={from} size="sm" />
                    <div>
                      <strong>
                        {from?.name} reported {formatVND(debt.amount)}
                      </strong>
                      <div className="table__sub">
                        {expense?.description ?? 'Shared expense'}
                        {debt.reportedAt ? ` · Reported ${formatDateTime(debt.reportedAt)}` : ''}
                      </div>
                    </div>
                  </div>
                  <div className="table__actions">
                    <Button
                      size="sm"
                      icon={Check}
                      onClick={() => handleQuickConfirm(debt)}
                      loading={busyId === debt.id}
                      disabled={Boolean(busyId)}
                    >
                      Confirm
                    </Button>
                    <Button
                      as={Link}
                      to={`${base}?view=review`}
                      size="sm"
                      variant="danger-ghost"
                      icon={X}
                    >
                      Reject
                    </Button>
                    <Button
                      as={Link}
                      to={`${base}?view=review`}
                      size="sm"
                      variant="outline"
                    >
                      Details
                    </Button>
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}
      <div className="group-panels" style={{ marginTop: 18 }}>
        <div>
          {list.length === 0 ? (
            <EmptyState
              icon={Wallet}
              title="Nothing to settle right now"
              description="When you record expenses, SplitNest will show the debts that involve you."
            />
          ) : (
            <section className="table-wrap" aria-label="Debts and settlements">
              <table className="table">
                <thead>
                  <tr>
                    <th>Expense</th>
                    <th>Debt direction</th>
                    <th>Amount</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {list.map((debt) => {
                    const expense = expenses.find((item) => item.id === debt.expenseId)
                    const from =
                      group.members?.find(({ id }) => id === debt.from) ??
                      getMember(debt.from, debt.debtorName ? { id: debt.debtorId, name: debt.debtorName } : undefined)
                    const to =
                      group.members?.find(({ id }) => id === debt.to) ??
                      getMember(debt.to, debt.creditorName ? { id: debt.creditorId, name: debt.creditorName } : undefined)
                    const meta = debtStatusMeta(debt.status)
                    const action = actionForDebt(debt, group, currentUserId)
                    const youAreDebtor = debt.from === currentUserId
                    const base = `/groups/${group.id}/debts/${debt.id}`

                    return (
                      <tr
                        key={debt.id}
                        style={{
                          borderLeft: debt.status === 'pending'
                            ? '4px solid var(--danger, #b42318)'
                            : undefined,
                          backgroundColor: debt.status === 'pending'
                            ? 'var(--danger-soft, #fdecea)'
                            : undefined,
                        }}
                      >
                        <td>
                          {expense ? (
                            <Link
                              className="table__link"
                              to={`/groups/${group.id}/expenses/${expense.id}`}
                            >
                              {expense.description}
                            </Link>
                          ) : (
                            <span className="table__link">Expense removed</span>
                          )}
                          <div className="table__sub">{formatDate(expense?.date)}</div>
                        </td>
                        <td>
                          <div className="debt-direction">
                            <Avatar member={from} size="sm" />
                            <span>{youAreDebtor ? 'You' : from?.name}</span>
                            <ArrowRight size={14} aria-hidden="true" />
                            <Avatar member={to} size="sm" />
                            <span>{debt.to === currentUserId ? 'You' : to?.name}</span>
                          </div>
                        </td>
                        <td>
                          <span
                            className={`debt-amount ${
                              youAreDebtor ? 'is-owed' : 'is-receivable'
                            }`}
                          >
                            {youAreDebtor
                              ? `You owe ${formatVND(debt.amount)}`
                              : `${from?.name} owes you ${formatVND(debt.amount)}`}
                            <small>{youAreDebtor ? `to ${to?.name}` : 'Receivable'}</small>
                          </span>
                        </td>
                        <td>
                          <Badge tone={meta.tone}>{meta.label}</Badge>
                          {debt.status === 'unpaid' && debt.lastRejection && (
                            <div className="table__sub" style={{ color: 'var(--danger, #b42318)' }}>
                              Last report rejected{debt.lastRejection.reason ? `: ${debt.lastRejection.reason}` : ''}
                            </div>
                          )}
                        </td>
                        <td>
                          <div className="table__actions">
                            <Button
                              as={Link}
                              to={action.to}
                              size="sm"
                              variant={action.variant}
                              icon={action.icon}
                            >
                              {action.label}
                            </Button>
                            {youAreDebtor && debt.status === 'unpaid' && (
                              <>
                                <Button
                                  as={Link}
                                  to={`${base}?view=vietqr`}
                                  size="sm"
                                  variant="outline"
                                  icon={QrCode}
                                >
                                  VietQR
                                </Button>
                                <Button
                                  as={Link}
                                  to={`${base}?view=report`}
                                  size="sm"
                                  variant="danger"
                                  aria-label="Report repayment"
                                  title="Report repayment"
                                  style={{
                                    width: 28,
                                    height: 28,
                                    minWidth: 28,
                                    minHeight: 28,
                                    padding: 0,
                                    borderRadius: '50%',
                                    fontWeight: 800,
                                    fontSize: 15,
                                    lineHeight: 1,
                                  }}
                                >
                                  !
                                </Button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </section>
          )}
        </div>

        <aside className="group-side">
          <section className="panel">
            <div className="panel__head">
              <div>
                <h2 className="panel__title">How settling works</h2>
              </div>
            </div>
            <ol className="steps">
              <li className="step">
                <span className="step__number">1</span>
                <div>
                  <strong>The debtor pays</strong>
                  <p>Bank transfer (or VietQR) or cash, outside SplitNest.</p>
                </div>
              </li>
              <li className="step">
                <span className="step__number">2</span>
                <div>
                  <strong>The debtor reports it</strong>
                  <p>The debt becomes Pending confirmation.</p>
                </div>
              </li>
              <li className="step">
                <span className="step__number">3</span>
                <div>
                  <strong>The receiver confirms</strong>
                  <p>Only then is the debt marked Settled.</p>
                </div>
              </li>
            </ol>
          </section>

          <Notice tone="neutral">
            Pending reports are separate from confirmed payments so the decision trail stays clear.
          </Notice>
        </aside>
      </div>
    </>
  )
}
