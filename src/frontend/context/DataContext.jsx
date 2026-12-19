import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { useAuth } from './AuthContext.jsx'
import {
  addMember,
  createGroupInApi,
  fetchGroupMembers,
  findGroup,
  isApiGroup,
  joinApiInvitation,
  listInitialGroups,
  removeMember,
  removeMemberFromApi,
} from '../services/groupService.js'
import { buildProfile } from '../services/profileService.js'
import {
  debtsFromExpense,
  fetchGroupExpenses,
  listInitialExpenses,
  removeExpense as deleteExpenseFromApi,
  saveExpense,
  saveExpenseChanges,
  createExpense,
  applyUpdate,
} from '../services/expenseService.js'
import {
  confirmRepayment as confirmDebtRepayment,
  decideRepayment,
  fetchGroupDebts,
  listInitialDebts,
  rejectRepayment as rejectDebtRepayment,
  reportRepayment as reportDebtRepayment,
  submitRepayment,
} from '../services/debtService.js'
import { CURRENT_USER_ID } from '../services/memberService.js'
import { readStoredData, writeStoredData } from '../services/storage.js'

const DataContext = createContext(null)
const EMPTY_GROUPS = {}

export function DataProvider({ children }) {
  const { user } = useAuth()
  const stored = useMemo(readStoredData, [])
  const [storedGroups, setGroups] = useState(() => stored?.groups ?? listInitialGroups())
  const [apiData, setApiData] = useState({})
  // Derived before groups below, which reads apiGroups during render.
  const apiGroups = apiData[user?.id] ?? EMPTY_GROUPS
  const groups = useMemo(() => storedGroups.map((group) => {
    const data = apiGroups[group.id]
    if (data?.memberIds) {
      // API-backed groups expose their authoritative, active member list through
      // GET /groups/:id/members (the same source the group detail page uses).
      // Sync it here so the group list and dashboard count match the detail
      // page instead of showing the stale snapshot stored at creation time.
      return {
        ...group,
        memberIds: [...new Set(data.memberIds)],
        members: data.members,
      }
    }
    return group
  }).filter((group) => (
    !isApiGroup(group) || (user?.id && group.memberIds.includes(user.id))
  )), [storedGroups, apiGroups, user?.id])
  // Group IDs derived from storedGroups (the source of truth for which groups the
  // user belongs to), not from the per-group API data cache. This reference only
  // changes when a group is joined, created, or left -- not whenever expenses,
  // debts, or members are refetched -- so effects keyed on it do not re-run on
  // every polling response and cause a refetch loop.
  const apiGroupIdList = useMemo(
    () => storedGroups.filter(isApiGroup).map((group) => group.id).sort(),
    [storedGroups],
  )
  const apiGroupIds = useMemo(() => new Set(apiGroupIdList), [apiGroupIdList])
  const isLocalRow = (row) => !isApiGroup(findGroup(storedGroups, row.groupId) ?? { id: row.groupId })
  const [localExpenses, setExpenses] = useState(() => (stored?.expenses ?? listInitialExpenses()).filter(isLocalRow))
  const [localDebts, setDebts] = useState(() => (stored?.debts ?? listInitialDebts()).filter(isLocalRow))
  const profile = useMemo(() => buildProfile(user), [user])
  const currentUserId = user?.id ?? CURRENT_USER_ID
  const [refreshVersion, setRefreshVersion] = useState(0)
  const requestVersion = useRef(0)
  const refreshApiGroups = useCallback(() => {
    requestVersion.current += 1
    setRefreshVersion((version) => version + 1)
  }, [])

  const expenses = useMemo(() => [...localExpenses, ...Object.values(apiGroups).flatMap((group) => group.expenses ?? [])], [localExpenses, apiGroups])
  const debts = useMemo(() => [...localDebts, ...Object.values(apiGroups).flatMap((group) => group.debts ?? [])], [localDebts, apiGroups])

  // Remember what is already in storage so mounting the provider does not
  // rewrite the same payload (for example on every page reload).
  const lastSaved = useRef(
    stored
      ? { groups: stored.groups, expenses: stored.expenses, debts: stored.debts }
      : { groups: [], expenses: [], debts: [] },
  )

  useEffect(() => {
    const previous = lastSaved.current
    if (
      previous.groups === storedGroups &&
      previous.expenses === localExpenses &&
      previous.debts === localDebts
    ) {
      return
    }

    // Only changed/new records are written; removed records are deleted.
    const payload = { groups: storedGroups, expenses: localExpenses, debts: localDebts }
    writeStoredData(payload, previous)
    lastSaved.current = payload
  }, [storedGroups, localExpenses, localDebts])

  const setApiGroupData = useCallback((userId, groupId, update) => {
    setApiData((current) => {
      const userGroups = current[userId] ?? {}
      return { ...current, [userId]: { ...userGroups, [groupId]: update(userGroups[groupId] ?? {}) } }
    })
  }, [])

  // Refresh the full API-backed group payload (expenses, debts, members) for every
  // group the user belongs to. Runs on mount and whenever the group set changes
  // (a group is joined, created, or left). Also re-runs after user-initiated
  // mutations via refreshApiGroups() so the UI reflects the latest data immediately.
  // Keyed on apiGroupIdList (stable across data refreshes) rather than apiGroupIds
  // so completing a fetch cannot trigger another fetch -- that was the refetch loop.
  useEffect(() => {
    if (!user?.id) return undefined
    const userId = user.id
    const version = requestVersion.current
    let active = true
    const isCurrent = () => active && version === requestVersion.current
    for (const groupId of apiGroupIdList) {
      Promise.all([fetchGroupExpenses(groupId), fetchGroupDebts(groupId), fetchGroupMembers(groupId)])
        .then(([groupExpenses, groupDebts, members]) => {
          if (isCurrent()) setApiGroupData(userId, groupId, () => ({ expenses: groupExpenses, debts: groupDebts, members, memberIds: members.map((member) => member.id) }))
        })
        .catch((error) => {
          if (isCurrent()) setApiGroupData(userId, groupId, (current) => (
            error.status === 401 || error.status === 403 || error.status === 404
              ? { error: error.message }
              : { ...current, error: error.message }
          ))
        })
    }
    return () => {
      active = false
    }
  }, [user?.id, apiGroupIdList, refreshVersion, setApiGroupData])

  // Keep API debts fresh so a repayment report submitted by another member
  // appears (pending panel + badge) without a manual reload. Only debts are
  // refetched here; expenses and members are refreshed by the full reload above
  // (on mount, group changes, and user-initiated mutations), so polling does not
  // issue unnecessary requests. Keyed on apiGroupIdList so it is not restarted on
  // every polling response.
  useEffect(() => {
    if (!user?.id || apiGroupIdList.length === 0) return undefined
    const userId = user.id
    let active = true
    const isCurrent = () => active

    const refreshDebts = () => {
      for (const groupId of apiGroupIdList) {
        fetchGroupDebts(groupId)
          .then((debts) => {
            if (isCurrent()) {
              setApiGroupData(userId, groupId, (current) => ({
                ...current,
                debts,
              }))
            }
          })
          // A failed poll is not fatal; the next poll retries. Access errors
          // (401/403/404) mean the user lost access and are surfaced as an error.
          .catch((error) => {
            if (isCurrent() && (error.status === 401 || error.status === 403 || error.status === 404)) {
              setApiGroupData(userId, groupId, (current) => ({
                ...current,
                error: error.message,
              }))
            }
          })
      }
    }

    const onFocus = () => refreshDebts()
    const onVisible = () => {
      if (document.visibilityState === 'visible') refreshDebts()
    }

    const timer = window.setInterval(refreshDebts, 15000)
    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      active = false
      window.clearInterval(timer)
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [user?.id, apiGroupIdList, setApiGroupData])

  const getGroup = useCallback(
    (groupId) => {
      const group = findGroup(groups, groupId)
      const data = apiGroups[groupId]
      return group && data?.memberIds ? { ...group, memberIds: data.memberIds, members: data.members } : group
    },
    [groups, apiGroups],
  )

  const getGroupMembers = useCallback(
    (groupId) => getGroup(groupId)?.memberIds ?? [],
    [getGroup],
  )

  const createGroup = useCallback(
    async ({ name, description }) => {
      const group = await createGroupInApi({ name, description })
      setGroups((current) => [...current, group])
      return group
    },
    [],
  )

  // Add a group that already exists on the backend (for example after joining
  // through an invitation link) so the group workspace opens and its expenses
  // are fetched from the API like any other API-backed group.
  const addGroup = useCallback(
    (group) => {
      setGroups((current) => [...current, group])
    },
    [],
  )

  const addExpense = useCallback(
    async (groupId, values) => {
      const isApiGroup = apiGroupIds.has(groupId)
      if (isApiGroup) {
        const expense = await saveExpense(groupId, values)
        setApiGroupData(currentUserId, groupId, (current) => ({
          ...current,
          expenses: [...(current.expenses ?? []), expense],
        }))
        refreshApiGroups()
        return expense
      }
      // Nhóm cục bộ/seed: lưu trực tiếp vào state, không gọi API
      const expense = createExpense({ groupId, values, createdBy: currentUserId })
      setExpenses((current) => [expense, ...current])
      setDebts((current) => [...debtsFromExpense(expense), ...current])
      return expense
    },
    [apiGroupIds, currentUserId, refreshApiGroups, setApiGroupData],
  )

  const updateExpense = useCallback(
    async (expenseId, values) => {
      const existing = expenses.find((expense) => expense.id === expenseId)
      if (!existing) return

      const isApiGroup = apiGroupIds.has(existing.groupId)
      if (isApiGroup) {
        const updated = await saveExpenseChanges(existing.groupId, expenseId, values)
        setApiGroupData(currentUserId, existing.groupId, (current) => ({
          ...current,
          expenses: (current.expenses ?? []).map((e) =>
            e.id === expenseId ? updated : e,
          ),
        }))
        refreshApiGroups()
        return
      }
      const updated = applyUpdate(existing, values)
      setExpenses((current) =>
        current.map((expense) => (expense.id === expenseId ? updated : expense)),
      )
      setDebts((current) => [
        ...debtsFromExpense(updated),
        ...current.filter((debt) => debt.expenseId !== expenseId),
      ])
    },
    [expenses, apiGroupIds, currentUserId, refreshApiGroups, setApiGroupData],
  )

  const deleteExpense = useCallback(async (expenseId) => {
    const existing = expenses.find((expense) => expense.id === expenseId)
    if (!existing) return

    const isApiGroup = apiGroupIds.has(existing.groupId)
    if (isApiGroup) {
      await deleteExpenseFromApi(existing.groupId, expenseId)
      setApiGroupData(currentUserId, existing.groupId, (current) => ({
        ...current,
        expenses: (current.expenses ?? []).filter((e) => e.id !== expenseId),
      }))
      refreshApiGroups()
      return
    }
    setExpenses((current) => current.filter((expense) => expense.id !== expenseId))
    setDebts((current) => current.filter((debt) => debt.expenseId !== expenseId))
  }, [expenses, apiGroupIds, currentUserId, refreshApiGroups, setApiGroupData])

  const applyRepayment = useCallback(async (debt, operation) => {
    try {
      const result = await operation()
      setApiGroupData(user.id, debt.groupId, (current) => ({
        ...current,
        debts: (current.debts ?? []).map((row) => row.id === debt.id ? result.debt : row),
        expenses: (current.expenses ?? []).map((expense) => expense.id === debt.expenseId ? { ...expense, locked: true } : expense),
      }))
      return result.report
    } finally {
      refreshApiGroups()
    }
  }, [user, setApiGroupData, refreshApiGroups])

  const reportRepayment = useCallback(
    async (debtId, values) => {
      const debt = debts.find((item) => item.id === debtId)
      if (!debt) return
      if (apiGroupIds.has(debt.groupId)) return applyRepayment(debt, () => submitRepayment(debt))
      setDebts((current) =>
        current.map((item) =>
          item.id === debtId ? reportDebtRepayment(item, values) : item,
        ),
      )
      setExpenses((current) =>
        current.map((expense) =>
          expense.id === debt.expenseId ? { ...expense, locked: true } : expense,
        ),
      )
    },
    [debts, apiGroupIds, applyRepayment],
  )

  const confirmRepayment = useCallback(async (debtId) => {
    const debt = debts.find((item) => item.id === debtId)
    if (!debt) return
    if (apiGroupIds.has(debt.groupId)) return applyRepayment(debt, () => decideRepayment(debt, 'confirm'))
    setDebts((current) =>
      current.map((debt) =>
        debt.id === debtId ? confirmDebtRepayment(debt) : debt,
      ),
    )
  }, [debts, apiGroupIds, applyRepayment])

  const rejectRepayment = useCallback(async (debtId, reason) => {
    const debt = debts.find((item) => item.id === debtId)
    if (!debt) return
    if (apiGroupIds.has(debt.groupId)) return applyRepayment(debt, () => decideRepayment(debt, 'reject', { reason }))
    setDebts((current) =>
      current.map((debt) =>
        debt.id === debtId ? rejectDebtRepayment(debt, reason) : debt,
      ),
    )
  }, [debts, apiGroupIds, applyRepayment])

  const joinGroup = useCallback(
    (groupId) => {
      setGroups((current) =>
        current.map((group) =>
          group.id === groupId ? addMember(group, currentUserId) : group,
        ),
      )
    },
    [currentUserId],
  )

  const joinServerGroup = useCallback(async (code) => {
    const group = await joinApiInvitation(code)
    setGroups((current) => {
      const previous = findGroup(current, group.id)
      return [...current.filter((item) => item.id !== group.id), {
        ...previous,
        ...group,
        memberIds: [...new Set([...(previous?.memberIds ?? []), ...group.memberIds])],
      }]
    })
    return group
  }, [])

  const removeMemberFromGroup = useCallback(
    async (groupId, memberId) => {
      if (apiGroupIds.has(groupId)) {
        await removeMemberFromApi(groupId, memberId)
        if (memberId === currentUserId) {
          setGroups((current) => current.filter((group) => group.id !== groupId))
          setApiData((current) => {
            const userGroups = current[currentUserId]
            if (!userGroups || !(groupId in userGroups)) return current
            const nextUserGroups = { ...userGroups }
            delete nextUserGroups[groupId]
            return { ...current, [currentUserId]: nextUserGroups }
          })
        } else {
          refreshApiGroups()
        }
        return
      }
      setGroups((current) =>
        current.map((group) =>
          group.id === groupId ? removeMember(group, memberId) : group,
        ),
      )
    },
    [apiGroupIds, currentUserId, refreshApiGroups],
  )

  const value = useMemo(
    () => ({
      currentUserId,
      groups,
      expenses,
      debts,
      profile,
      getGroup,
      getGroupMembers,
      createGroup,
      addGroup,
      addExpense,
      updateExpense,
      deleteExpense,
      apiGroupIds,
      apiGroups,
      refreshApiGroups,
      joinServerGroup,
      reportRepayment,
      confirmRepayment,
      rejectRepayment,
      joinGroup,
      removeMemberFromGroup,
    }),
    [
      currentUserId,
      groups,
      expenses,
      debts,
      profile,
      getGroup,
      getGroupMembers,
      createGroup,
      addGroup,
      addExpense,
      updateExpense,
      deleteExpense,
      apiGroupIds,
      apiGroups,
      refreshApiGroups,
      joinServerGroup,
      reportRepayment,
      confirmRepayment,
      rejectRepayment,
      joinGroup,
      removeMemberFromGroup,
    ],
  )

  return <DataContext.Provider value={value}>{children}</DataContext.Provider>
}

export function useData() {
  const context = useContext(DataContext)
  if (!context) throw new Error('useData must be used inside DataProvider')
  return context
}
