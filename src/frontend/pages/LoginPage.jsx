import { useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle, ArrowRight, LockKeyhole, Mail } from 'lucide-react'
import AuthLayout from '../components/layout/AuthLayout.jsx'
import Button from '../components/ui/Button.jsx'
import Field from '../components/ui/Field.jsx'
import PasswordInput from '../components/ui/PasswordInput.jsx'
import { useAuth } from '../context/AuthContext.jsx'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
// Demo credential prefill is only meant for local development/staging.
// Disable it in production by setting VITE_DEMO_CREDENTIALS=false.
const SHOW_DEMO_CREDENTIALS = import.meta.env.VITE_DEMO_CREDENTIALS !== 'false'

function getRedirect(searchParams) {
  const redirect = searchParams.get('redirect')
  if (redirect && redirect.startsWith('/') && !redirect.startsWith('//')) return redirect
  return '/groups'
}

export default function LoginPage() {
  const { isAuthenticated, login } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const redirectTo = getRedirect(searchParams)
  const [values, setValues] = useState({
    identifier: SHOW_DEMO_CREDENTIALS ? 'minh.le@example.com' : '',
    password: SHOW_DEMO_CREDENTIALS ? 'password123' : '',
    remember: true,
  })
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (isAuthenticated) {
    return <Navigate to={redirectTo} replace />
  }

  const update = (event) => {
    const { name, value, checked, type } = event.target
    setValues((current) => ({ ...current, [name]: type === 'checkbox' ? checked : value }))
    setErrors((current) => ({ ...current, [name]: '' }))
    setFormError('')
  }

  const validate = () => {
    const nextErrors = {}
    if (!values.identifier.trim()) {
      nextErrors.identifier = 'Enter your email address.'
    } else if (!EMAIL_PATTERN.test(values.identifier.trim())) {
      nextErrors.identifier = 'Enter a valid email address, for example minh@example.com.'
    }
    if (!values.password) {
      nextErrors.password = 'Enter your password.'
    } else if (characterCount(values.password) < 6) {
      nextErrors.password = 'Password must be at least 6 characters.'
    }
    return nextErrors
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    const nextErrors = validate()
    setErrors(nextErrors)
    setFormError('')
    if (Object.keys(nextErrors).length > 0) return

    setSubmitting(true)
    try {
      await login({
        email: values.identifier.trim(),
        password: values.password,
        remember: values.remember,
      })
      navigate(redirectTo, { replace: true })
    } catch (error) {
      const fields = error.fields || {}
      if (fields.email || fields.password) {
        setErrors({
          identifier: fields.email || '',
          password: fields.password || '',
        })
      }
      setFormError(error.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout mode="login">
      <p className="auth-card__switch">
        New to SplitNest? <Link to={`/register?redirect=${encodeURIComponent(redirectTo)}`}>Create an account</Link>
      </p>

      <h2>Sign in to SplitNest</h2>
      <p className="auth-card__intro">Enter your account details to pick up where you left off.</p>

      {formError && (
        <div className="form-error-summary" role="alert">
          <AlertCircle size={17} aria-hidden="true" />
          <span>{formError}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate>
        <Field
          label="Email address"
          htmlFor="login-identifier"
          error={errors.identifier}
          hintId="login-identifier-help"
        >
          <div className="input-wrap">
            <input
              id="login-identifier"
              name="identifier"
              type="email"
              className={`input ${errors.identifier ? 'input--error' : ''}`}
              value={values.identifier}
              onChange={update}
              autoComplete="username"
              placeholder="you@example.com"
              aria-invalid={Boolean(errors.identifier) || undefined}
              aria-describedby={errors.identifier ? 'login-identifier-help' : undefined}
              style={{ paddingLeft: 42 }}
            />
            <span
              aria-hidden="true"
              style={{
                position: 'absolute',
                top: '50%',
                left: 14,
                transform: 'translateY(-50%)',
                color: 'var(--ink-3)',
                display: 'grid',
              }}
            >
              <Mail size={17} />
            </span>
          </div>
        </Field>

        <Field
          label="Password"
          htmlFor="login-password"
          error={errors.password}
          hintId="login-password-help"
        >
          <PasswordInput
            id="login-password"
            name="password"
            value={values.password}
            onChange={update}
            autoComplete="current-password"
            placeholder="Enter your password"
            error={Boolean(errors.password)}
            describedBy={errors.password ? 'login-password-help' : undefined}
          />
        </Field>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            marginBottom: 22,
          }}
        >
          <label className="checkbox-line">
            <input
              className="checkbox"
              type="checkbox"
              name="remember"
              checked={values.remember}
              onChange={update}
            />
            Remember me
          </label>
          <span className="help" style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
            <LockKeyhole size={13} aria-hidden="true" />
            Private by default
          </span>
        </div>

        <Button type="submit" block size="lg" iconRight={ArrowRight} loading={submitting} disabled={submitting}>
          {submitting ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>

      {SHOW_DEMO_CREDENTIALS && (
        <p className="auth-card__demo">
          Demo account: minh.le@example.com / password123
        </p>
      )}
      <p className="auth-card__foot">
        Signed-in users can create and join private groups. Your group information stays private to its members.
      </p>
    </AuthLayout>
  )
}
import { characterCount } from '../utils/inputValidation.js'
