import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, QrCode, Wallet } from 'lucide-react'
import Avatar from '../ui/Avatar.jsx'
import Badge from '../ui/Badge.jsx'
import Button from '../ui/Button.jsx'
import EmptyState from '../ui/EmptyState.jsx'
import Notice from '../ui/Notice.jsx'
import StatCard from '../ui/StatCard.jsx'
import { useData } from '../../context/DataContext.jsx'
import { getMember } from '../../services/memberService.js'
import { formatDate, formatVND } from '../../utils/format.js'
import { debtStatusMeta, visibleDebts } from '../../utils/selectors.js'

function actionForDebt(debt, group, currentUserId) {
  const base = `/groups/${group.id}/debts/${debt.id}`
  const isDebtor = debt.from === currentUserId

  if (debt.status === 'unpaid' && isDebtor) {
    return { label: 'Pay debt', to: `${base}?view=report`, variant: 'primary', icon: ArrowRight }
  }
  if (debt.status === 'unpaid' && !isDebtor) {
    return { label: 'VietQR', to: `${base}?view=vietqr`, variant: 'outline', icon: QrCode }
  }
  return { label: 'View', to: base, variant: 'outline' }
}

export default function DebtsTab({ group, expenses, debts, currentUserId }) {
  const { refreshApiGroups } = useData()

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
