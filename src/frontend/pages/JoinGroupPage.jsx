import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { AlertTriangle, ArrowRight, Check, Loader2, UsersRound } from 'lucide-react'
import Brand from '../components/layout/Brand.jsx'
import Avatar from '../components/ui/Avatar.jsx'
import Button from '../components/ui/Button.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { useData } from '../context/DataContext.jsx'
import { joinInvitation, previewInvitation } from '../services/groupService.js'

export default function JoinGroupPage() {
  const { inviteToken } = useParams()
  const { isAuthenticated, user } = useAuth()
  const { currentUserId, groups, addGroup } = useData()
  const navigate = useNavigate()

  const [group, setGroup] = useState(null)
  const [alreadyMember, setAlreadyMember] = useState(false)
  const [loading, setLoading] = useState(isAuthenticated)
  const [error, setError] = useState(null)

  const currentPath = `/join/${inviteToken}`
  const authLink = `/login?redirect=${encodeURIComponent(currentPath)}`

  // Keep the joined group in local state so its workspace opens and its
  // expenses are loaded from the API (like any other API-backed group).
  const ensureGroup = useCallback(
    (groupData) => {
      if (!groupData) return
      const exists = groups.some((item) => item.id === groupData.id)
      if (exists) return
      addGroup({
        id: groupData.id,
        name: groupData.name,
        description: groupData.description ?? '',
        currency: 'VND',
        organizerId: groupData.creatorId,
        memberIds: [currentUserId],
        createdAt: new Date().toISOString().slice(0, 10),
        inviteToken,
      })
    },
    [groups, currentUserId, addGroup, inviteToken],
  )

  useEffect(() => {
    let active = true

    const load = async () => {
      setLoading(true)
      setError(null)
      if (!isAuthenticated) {
        setLoading(false)
        return
      }

      try {
        const data = await previewInvitation(inviteToken)
        if (!active) return
        setGroup(data.group ?? null)
        setAlreadyMember(Boolean(data.alreadyMember))
        if (data.alreadyMember && data.group) {
          ensureGroup(data.group)
        }
      } catch (err) {
        if (!active) return
        if (err.status === 404) {
          setGroup(null)
          setError("This invite link is not valid or has expired.")
        } else {
          setError(err.message || "Couldn't load this invitation.")
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    load()
    return () => {
      active = false
    }
  }, [inviteToken, isAuthenticated, ensureGroup])

  const handleJoin = async () => {
    if (!group) return
    setError(null)
    setLoading(true)
    try {
      const data = await joinInvitation(inviteToken)
      if (data.group) {
        ensureGroup(data.group)
      }
      navigate(`/groups/${data.group.id}?tab=expenses`, { replace: true })
    } catch (err) {
      setLoading(false)
      if (err.status === 404) {
        setGroup(null)
        setError("This invite link is not valid or has expired.")
      } else {
        setError(err.message || "Couldn't join the group. Try again.")
      }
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
        ) : loading ? (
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
            <p>{error}</p>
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
                <span>{group.description} · {group.memberCount} members</span>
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

            <Button
              block
              size="lg"
              onClick={handleJoin}
              loading={loading}
              disabled={loading}
              iconRight={ArrowRight}
            >
              Join group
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
