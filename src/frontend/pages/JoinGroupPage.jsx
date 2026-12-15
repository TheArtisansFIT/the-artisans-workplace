import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { AlertTriangle, ArrowRight, Check, Loader2, UsersRound } from 'lucide-react'
import Brand from '../components/layout/Brand.jsx'
import Avatar from '../components/ui/Avatar.jsx'
import Button from '../components/ui/Button.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { useData } from '../context/DataContext.jsx'
import { findGroupByInviteToken, isApiGroup, previewApiInvitation } from '../services/groupService.js'
import { getMember } from '../services/memberService.js'

export default function JoinGroupPage() {
  const { inviteToken } = useParams()
  const { isAuthenticated, user } = useAuth()
  const { groups, currentUserId, joinGroup, joinServerGroup } = useData()
  const navigate = useNavigate()

  const knownGroup = findGroupByInviteToken(groups, inviteToken)
  const localGroup = knownGroup && !isApiGroup(knownGroup) ? knownGroup : null
  const [preview, setPreview] = useState(null)
  const [previewing, setPreviewing] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submittingRef = useRef(false)
  useEffect(() => {
    if (localGroup || !isAuthenticated) return undefined
    let active = true
    setPreviewing(true)
    previewApiInvitation(inviteToken).then(
      (result) => {
        if (active) {
          setPreview({ inviteToken, ...result })
          setPreviewing(false)
        }
      },
      (failure) => {
        if (active) {
          setPreview({ inviteToken, error: failure.message })
          setPreviewing(false)
        }
      },
    )
    return () => {
      active = false
      setPreviewing(false)
    }
  }, [inviteToken, isAuthenticated, localGroup, user?.id])
  const currentPreview = preview?.inviteToken === inviteToken ? preview : null
  const isLoadingPreview = isAuthenticated && !localGroup && (previewing || !currentPreview)
  const group = localGroup ?? currentPreview?.group
  const isMember = localGroup?.memberIds.includes(currentUserId) ?? false
  const alreadyMember = localGroup ? isMember : (currentPreview?.alreadyMember ?? false)
  const currentPath = `/join/${inviteToken}`
  const authLink = `/login?redirect=${encodeURIComponent(currentPath)}`

  const handleJoin = async () => {
    if (!group || busy || submittingRef.current) return
    submittingRef.current = true
    setBusy(true)
    setError('')
    try {
      if (localGroup) joinGroup(group.id)
      else await joinServerGroup(inviteToken)
      navigate(`/groups/${group.id}?tab=expenses`, { replace: true })
    } catch (failure) {
      setError(failure.message)
    } finally {
      submittingRef.current = false
      setBusy(false)
    }
  }

  return (
    <main className="join-page">
      <div className="join-page__brand">
        <Brand to={isAuthenticated ? '/groups' : '/login'} />
      </div>

      <div className="join-page__wrap">
        {!isAuthenticated ? (
          <section className="join-card">
            <span className="join-card__icon" aria-hidden="true">
              <UsersRound size={30} />
            </span>
            <h1>Sign in to join</h1>
            <p>
              You need a SplitNest account to join this group. After signing
              in, you will return to this invitation.
            </p>

            {group && <div className="join-card__group">
              <Avatar name={group.name} group size="lg" />
              <div>
                <strong>{group.name}</strong>
                <span>
                  Private group · {group.memberIds.length} members · Invited by{' '}
                  {getMember(group.organizerId)?.name ?? group.organizerId}
                </span>
              </div>
            </div>}

            <Button as={Link} to={authLink} block size="lg" iconRight={ArrowRight}>
              Sign in to continue
            </Button>
            <Button
              as={Link}
              to={`/register?redirect=${encodeURIComponent(currentPath)}`}
              variant="outline"
              block
            >
              Create an account
            </Button>
            <p className="join-card__foot">
              Your invite link is kept as the return address.
            </p>
          </section>
        ) : isLoadingPreview ? (
          <section className="join-card">
            <span className="join-card__icon" aria-hidden="true">
              <Loader2 size={30} />
            </span>
            <h1>Loading invitation…</h1>
            <p>Checking the invite link.</p>
          </section>
        ) : !group ? (
          <section className="join-card">
            <span className="join-card__icon join-card__icon--warning" aria-hidden="true">
              <AlertTriangle size={30} />
            </span>
            <h1>This invite link is not valid</h1>
            {(currentPreview?.error || error) && <p>{currentPreview?.error || error}</p>}
            <p>
              The link may be mistyped or no longer exist. Ask a group member
              to send you a new invitation.
            </p>
            <Button
              as={Link}
              to={isAuthenticated ? '/groups' : '/login'}
              block
              size="lg"
            >
              {isAuthenticated ? 'Go to my groups' : 'Go to sign in'}
            </Button>
            <p className="join-card__foot">
              No group information is shown for invalid links.
            </p>
          </section>
        ) : alreadyMember ? (
          <section className="join-card">
            <span className="join-card__icon" aria-hidden="true">
              <Check size={30} />
            </span>
            <h1>You are already in this group</h1>
            <p>
              You can open it now and continue to its shared expenses and
              balances.
            </p>

            <div className="join-card__group">
              <Avatar name={group.name} group size="lg" />
              <div>
                <strong>{group.name}</strong>
                <span>{group.description}</span>
              </div>
            </div>

            <Button
              as={Link}
              to={`/groups/${group.id}?tab=expenses`}
              block
              size="lg"
              iconRight={ArrowRight}
            >
              Open group
            </Button>
            <Button as={Link} to="/groups" variant="ghost" block>
              Not now
            </Button>
          </section>
        ) : (
          <section className="join-card">
            <span className="join-card__icon" aria-hidden="true">
              <UsersRound size={30} />
            </span>
            <h1>Join this group?</h1>
            <p>
              You have been invited to a private SplitNest group. After
              joining, you can view its members, expenses and balances.
            </p>

            <div className="join-card__group">
              <Avatar name={group.name} group size="lg" />
              <div>
                <strong>{group.name}</strong>
                <span>
                  {group.description} · {group.memberCount ?? group.memberIds?.length ?? 0} members
                </span>
              </div>
            </div>

            <span className="join-card__label">Signed in as</span>
            <div className="join-card__signed">
              <Avatar name={user?.name ?? 'Minh'} size="sm" />
              <div className="person__copy">
                <span className="person__name">{user?.name ?? 'Minh'}</span>
                <span className="person__meta">
                  {user?.email ?? 'minh.le@example.com'}
                </span>
              </div>
            </div>

            {error && <p role="alert">{error}</p>}
            <Button block size="lg" disabled={busy} onClick={handleJoin} iconRight={ArrowRight}>
              {busy ? 'Joining…' : 'Join group'}
            </Button>
            <Button as={Link} to="/groups" variant="ghost" block>
              Not now
            </Button>
            <p className="join-card__foot">
              Group details become fully available after you join.
            </p>
          </section>
        )}
      </div>
    </main>
  )
}
