import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus } from 'lucide-react'
import Button from '../ui/Button.jsx'
import Field from '../ui/Field.jsx'
import Modal from '../ui/Modal.jsx'
import Notice from '../ui/Notice.jsx'
import { useData } from '../../context/DataContext.jsx'

export default function CreateGroupModal() {
  const navigate = useNavigate()
  const { createGroup } = useData()
  const [values, setValues] = useState({ name: '', description: '' })
  const [errors, setErrors] = useState({})
  const [submitError, setSubmitError] = useState('')
  const [isCreating, setIsCreating] = useState(false)

  const close = () => navigate('/groups')

  const update = (event) => {
    const { name, value } = event.target
    setValues((current) => ({ ...current, [name]: value }))
    setErrors((current) => ({ ...current, [name]: '' }))
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setSubmitError('')
    const nextErrors = {}
    if (!values.name.trim()) {
      nextErrors.name = 'Give your group a name.'
    } else if (characterCount(values.name.trim()) < 2) {
      nextErrors.name = 'Use at least 2 characters.'
    } else if (characterCount(values.name.trim()) > 100) {
      nextErrors.name = 'Use 100 characters or fewer.'
    }
    if (characterCount(values.description.trim()) > 200) {
      nextErrors.description = 'Use 200 characters or fewer.'
    }
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    setIsCreating(true)
    try {
      const group = await createGroup(values)
      navigate(`/groups/${group.id}?tab=members`, { replace: true })
    } catch (error) {
      setSubmitError(error.message || 'Could not create this group. Please try again.')
    } finally {
      setIsCreating(false)
    }
  }

  return (
    <Modal
      title="Create a private group"
      description="Set up one shared space for a trip, your home or any activity."
      onClose={close}
      footer={
        <>
          <Button variant="ghost" onClick={close}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="create-group-form"
            icon={Plus}
            loading={isCreating}
            disabled={isCreating}
          >
            Create group
          </Button>
        </>
      }
    >
      <form id="create-group-form" onSubmit={handleSubmit} noValidate>
        {submitError && (
          <Notice tone="error" role="alert" style={{ marginBottom: 18 }}>
            {submitError}
          </Notice>
        )}
        <Field
          label="Group name"
          htmlFor="group-name"
          error={errors.name}
          hint="Only members of this group can see its information."
          hintId="group-name-help"
        >
          <input
            id="group-name"
            name="name"
            className={`input ${errors.name ? 'input--error' : ''}`}
            value={values.name}
            onChange={update}
            placeholder="e.g. Đà Lạt trip 2026"
            autoFocus
            aria-invalid={Boolean(errors.name) || undefined}
            aria-describedby="group-name-help"
            maxLength={100}
          />
        </Field>

        <Field
          label="Description"
          htmlFor="group-description"
          error={errors.description}
          hint={`${characterCount(values.description.trim())}/200 characters`}
          hintId="group-description-help"
        >
          <textarea
            id="group-description"
            name="description"
            className={`textarea ${errors.description ? 'textarea--error' : ''}`}
            value={values.description}
            onChange={update}
            placeholder="A short note about what this group is for."
            aria-invalid={Boolean(errors.description) || undefined}
            aria-describedby="group-description-help"
          />
        </Field>

        <Field label="Currency" htmlFor="group-currency">
          <select className="select" id="group-currency" name="currency" defaultValue="VND" disabled>
            <option value="VND">VND — Vietnamese đồng</option>
          </select>
        </Field>

        <Notice tone="lavender">
          You will become the organizer and the first member. You can invite other people after creating the group.
        </Notice>
      </form>
    </Modal>
  )
}
import { characterCount } from '../../utils/inputValidation.js'
