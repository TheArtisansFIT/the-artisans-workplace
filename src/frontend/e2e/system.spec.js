import { expect, test } from '@playwright/test'

/**
 * Generate a unique email per test run so repeated local executions
 * never collide in the in-memory backend store.
 */
function uniqueEmail(prefix) {
  const suffix = `${Date.now()}-${Math.floor(Math.random() * 100000)}`
  return `${prefix}.${suffix}@example.com`
}

/**
 * Helper to register a user through the UI and confirm landing on /groups.
 */
async function registerViaUi(page, { displayName, email, password }) {
  await page.goto('/register')
  await page.fill('#register-name', displayName)
  await page.fill('#register-email', email)
  await page.fill('#register-password', password)
  await page.fill('#register-confirm', password)
  await page.getByRole('button', { name: /create account/i }).click()
  await expect(page).toHaveURL(/\/groups$/)
}

test.describe('PA5 Automated System Tests (Playwright E2E)', () => {
  test('UC-01 Main Flow: Register a new account and enter /groups', async ({ page }) => {
    const email = uniqueEmail('uc01.main')
    await registerViaUi(page, {
      displayName: 'Khang Tester',
      email,
      password: 'Password123!',
    })

    // Authenticated user should see the Groups workspace rather than /login
    await expect(page).toHaveURL(/\/groups$/)
    await expect(page.getByText(/khang tester/i).first()).toBeVisible()
  })

  test('UC-01 Exception Flow: Reject registration with duplicate email', async ({ page }) => {
    const email = uniqueEmail('uc01.dup')
    await registerViaUi(page, {
      displayName: 'Original User',
      email,
      password: 'Password123!',
    })

    // Clear session storage/local storage to simulate a fresh visitor registering again
    await page.evaluate(() => {
      window.localStorage.clear()
      window.sessionStorage.clear()
    })

    await page.goto('/register')
    await page.fill('#register-name', 'Duplicate User')
    await page.fill('#register-email', email)
    await page.fill('#register-password', 'Password123!')
    await page.fill('#register-confirm', 'Password123!')
    await page.getByRole('button', { name: /create account/i }).click()

    await expect(page).toHaveURL(/\/register/)
    await expect(page.locator('.form-error-summary')).toBeVisible()
    await expect(page.getByText(/already registered/i)).toBeVisible()
  })

  test('UC-02 Main Flow: Sign in with valid credentials', async ({ page }) => {
    const email = uniqueEmail('uc02.main')
    const password = 'Password123!'

    await registerViaUi(page, {
      displayName: 'Login Main User',
      email,
      password,
    })

    await page.evaluate(() => {
      window.localStorage.clear()
      window.sessionStorage.clear()
    })

    await page.goto('/login')
    await page.fill('#login-identifier', email)
    await page.fill('#login-password', password)
    await page.getByRole('button', { name: /sign in/i }).click()

    await expect(page).toHaveURL(/\/groups$/)
  })

  test('UC-02 Exception Flow: Reject sign in with invalid password', async ({ page }) => {
    const email = uniqueEmail('uc02.invalid')
    await registerViaUi(page, {
      displayName: 'Login Fail User',
      email,
      password: 'Password123!',
    })

    await page.evaluate(() => {
      window.localStorage.clear()
      window.sessionStorage.clear()
    })

    await page.goto('/login')
    await page.fill('#login-identifier', email)
    await page.fill('#login-password', 'WrongPass999!')
    await page.getByRole('button', { name: /sign in/i }).click()

    await expect(page).toHaveURL(/\/login/)
    await expect(page.getByRole('alert')).toBeVisible()
  })

  test('UC-05 Main Flow: Create a private group and view group dashboard', async ({ page }) => {
    const email = uniqueEmail('uc05.main')
    await registerViaUi(page, {
      displayName: 'Group Organizer',
      email,
      password: 'Password123!',
    })

    await page.goto('/groups/new')
    await expect(page.getByRole('heading', { name: /create a private group/i })).toBeVisible()

    const groupName = 'Da Lat Trip E2E 2026'
    await page.fill('#group-name', groupName)
    await page.fill('#group-description', 'Automated Playwright system test group')
    await page.getByRole('button', { name: /create group/i }).click()

    await expect(page).toHaveURL(/\/groups\/[^/]+\?tab=members$/)
    await expect(page.getByText(groupName).first()).toBeVisible()
  })

  test('UC-05 Exception Flow: Reject creating a group with an empty name', async ({ page }) => {
    const email = uniqueEmail('uc05.empty')
    await registerViaUi(page, {
      displayName: 'Group Validation User',
      email,
      password: 'Password123!',
    })

    await page.goto('/groups/new')
    await page.fill('#group-name', '   ')
    await page.getByRole('button', { name: /create group/i }).click()

    await expect(page).toHaveURL(/\/groups\/new$/)
    await expect(page.getByText('Give your group a name.')).toBeVisible()
  })
})
