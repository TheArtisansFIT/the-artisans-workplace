import React from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'

/**
 * React error boundary.
 *
 * Catches rendering errors anywhere in its child tree so a single faulty
 * component doesn't unmount the whole application. Renders a fallback UI
 * instead, with a "Try again" button that remounts the children.
 *
 * @see https://react.dev/reference/react-component/componentdidcatch
 */
class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null, errorInfo: null }
    this.handleReset = this.handleReset.bind(this)
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }

  componentDidCatch(error, errorInfo) {
    this.setState({ errorInfo })
    console.error('ErrorBoundary caught an error:', error, errorInfo)
  }

  handleReset() {
    this.setState({ hasError: false, error: null, errorInfo: null })
  }

  render() {
    const { hasError, error, errorInfo } = this.state

    if (hasError) {
      return (
        <div className="error-boundary">
          <div className="error-boundary__icon">
            <AlertTriangle size={28} aria-hidden="true" />
          </div>
          <h2 className="error-boundary__title">Something went wrong</h2>
          <p className="error-boundary__message">
            {error?.message || 'An unexpected error occurred.'}
          </p>
          <button type="button" className="btn btn--primary" onClick={this.handleReset}>
            <RefreshCw size={16} aria-hidden="true" />
            Try again
          </button>
          {process.env.NODE_ENV === 'development' && errorInfo && (
            <details className="error-boundary__details">
              <summary>Technical details</summary>
              <pre>{errorInfo.componentStack}</pre>
            </details>
          )}
        </div>
      )
    }

    return this.props.children
  }
}

export default ErrorBoundary
