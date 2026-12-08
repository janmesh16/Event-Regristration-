import { FIELD_LIMITS, TICKET_TYPES } from '../utils/validation';
import { ErrorMessage } from './ErrorMessage';
import { FormField } from './FormField';
import { LoadingIndicator } from './LoadingIndicator';

export function RegistrationForm({
  values,
  fieldErrors,
  step,
  status,
  bannerMessage,
  isDemoMode,
  onFieldChange,
  onFieldBlur,
  onReviewSubmit,
  onReturnToEdit,
  onConfirmSubmit,
}) {
  const isSubmitting = status === 'SUBMITTING';
  const notesLength = values.accommodationNotes?.length || 0;
  const selectedTicket =
    TICKET_TYPES.find((item) => item.value === values.ticketType)?.label || 'General Attendee';

  if (step === 'REVIEW') {
    return (
      <section className="registration-card" aria-labelledby="review-heading">
        <div className="card-header">
          <p className="step-eyebrow">Step 2 of 2 &middot; Review &amp; Confirm</p>
          <h2 id="review-heading" className="card-title">
            Review Your Registration Details
          </h2>
          <p className="card-subtitle">
            Confirm that your contact information and any accommodation notes are accurate before
            submitting.
          </p>
        </div>

        <ErrorMessage
          status={status}
          message={bannerMessage}
          isDemo={isDemoMode}
          onRetry={onConfirmSubmit}
          onEditForm={onReturnToEdit}
        />

        <dl className="review-summary">
          <div className="review-row">
            <dt>Full Name</dt>
            <dd>{values.fullName.trim()}</dd>
          </div>
          <div className="review-row">
            <dt>Email Address</dt>
            <dd>{values.email.trim()}</dd>
          </div>
          <div className="review-row">
            <dt>College / Organization</dt>
            <dd>{values.organization.trim() || 'Not provided'}</dd>
          </div>
          <div className="review-row">
            <dt>Contact Number</dt>
            <dd>{values.phone.trim() || 'Not provided'}</dd>
          </div>
          <div className="review-row">
            <dt>Registration Category</dt>
            <dd>{selectedTicket}</dd>
          </div>
          <div className="review-row review-row--full">
            <dt>Special Requirements / Accommodation Needs</dt>
            <dd>
              {values.accommodationNotes.trim() ? (
                <div>
                  <p className="review-notes-text">{values.accommodationNotes.trim()}</p>
                  <p className="review-notes-status">
                    Status upon submission: Recorded for coordinator review (not automatically
                    approved).
                  </p>
                </div>
              ) : (
                'None specified'
              )}
            </dd>
          </div>
        </dl>

        <div className="privacy-notice">
          <p>
            <strong>Privacy Notice:</strong> Your registration details are transmitted securely to
            the event backend solely for event administration and attendance coordination.
            Accommodation notes are kept confidential and reviewed only by authorized coordinators.
          </p>
        </div>

        <div className="review-actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onReturnToEdit}
            disabled={isSubmitting}
          >
            Edit Details
          </button>

          <button
            type="button"
            className="btn btn-primary"
            onClick={onConfirmSubmit}
            disabled={isSubmitting}
            aria-busy={isSubmitting}
          >
            {isSubmitting ? (
              <LoadingIndicator label="Submitting Registration..." />
            ) : isDemoMode ? (
              'Submit Registration (Demo Mode)'
            ) : (
              'Confirm & Submit Registration'
            )}
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="registration-card" aria-labelledby="form-heading">
      <div className="card-header">
        <p className="step-eyebrow">Step 1 of 2 &middot; Attendee Details</p>
        <h2 id="form-heading" className="card-title">
          Register for This Event
        </h2>
        <p className="card-subtitle">
          Complete your registration information below. Fields marked with{' '}
          <span className="required-mark" aria-hidden="true">
            *
          </span>{' '}
          are required.
        </p>
      </div>

      <ErrorMessage status={status} message={bannerMessage} isDemo={isDemoMode} />

      <form onSubmit={onReviewSubmit} noValidate aria-labelledby="form-heading" className="reg-form">
        <FormField
          id="reg-full-name"
          name="fullName"
          label="Full Name"
          type="text"
          value={values.fullName}
          onChange={onFieldChange}
          onBlur={onFieldBlur}
          error={fieldErrors.fullName}
          hint="Enter your name as it should appear on your event badge (2–150 characters)."
          placeholder="e.g., Aarav Sharma"
          autoComplete="name"
          maxLength={FIELD_LIMITS.fullNameMax}
          required
        />

        <FormField
          id="reg-email"
          name="email"
          label="Email Address"
          type="email"
          value={values.email}
          onChange={onFieldChange}
          onBlur={onFieldBlur}
          error={fieldErrors.email}
          hint="Format: you@example.com. Used for your registration confirmation."
          placeholder="you@example.com"
          autoComplete="email"
          inputMode="email"
          autoCorrect="off"
          autoCapitalize="none"
          spellCheck={false}
          maxLength={FIELD_LIMITS.emailMax}
          required
        />

        <div className="form-row-two">
          <FormField
            id="reg-organization"
            name="organization"
            label="College / Organization"
            type="text"
            value={values.organization}
            onChange={onFieldChange}
            onBlur={onFieldBlur}
            error={fieldErrors.organization}
            hint="University, department, or company name."
            placeholder="e.g., Department of Computer Science"
            autoComplete="organization"
            maxLength={FIELD_LIMITS.organizationMax}
          />

          <FormField
            id="reg-phone"
            name="phone"
            label="Contact Number"
            type="tel"
            value={values.phone}
            onChange={onFieldChange}
            onBlur={onFieldBlur}
            error={fieldErrors.phone}
            hint="Optional phone number for urgent event updates."
            placeholder="e.g., +91 98765 43210"
            autoComplete="tel"
            inputMode="tel"
            maxLength={FIELD_LIMITS.phoneMax}
          />
        </div>

        <fieldset className="ticket-fieldset">
          <legend className="field-label">
            Registration Category <span className="optional-tag">(Defaults to General)</span>
          </legend>
          <div className="ticket-grid">
            {TICKET_TYPES.map((option) => {
              const inputId = `reg-ticket-${option.value.toLowerCase()}`;
              const checked = values.ticketType === option.value;
              return (
                <label
                  key={option.value}
                  htmlFor={inputId}
                  className={`ticket-option ${checked ? 'ticket-option--selected' : ''}`}
                >
                  <input
                    id={inputId}
                    type="radio"
                    name="ticketType"
                    value={option.value}
                    checked={checked}
                    onChange={(e) => onFieldChange('ticketType', e.target.value)}
                  />
                  <span className="ticket-option-title">{option.label}</span>
                  <span className="ticket-option-desc">{option.description}</span>
                </label>
              );
            })}
          </div>
        </fieldset>

        <FormField
          id="reg-accommodation-notes"
          name="accommodationNotes"
          label="Special Requirements / Accommodation Needs"
          value={values.accommodationNotes}
          onChange={onFieldChange}
          onBlur={onFieldBlur}
          error={fieldErrors.accommodationNotes}
          hint="Describe any wheelchair access, hearing/visual support, dietary restrictions, or seating assistance needed. Requests are reviewed by coordinators and are not auto-approved."
          placeholder="Example: I require wheelchair accessibility at the event venue."
          maxLength={FIELD_LIMITS.accommodationMax}
          multiline
          rows={4}
          footerSlot={
            <div className="char-counter" aria-live="off">
              {notesLength} / {FIELD_LIMITS.accommodationMax} characters
            </div>
          }
        />

        <div className="privacy-notice">
          <p>
            <strong>Privacy Protection:</strong> Personal details are never shared publicly or
            visible to other attendees. We collect only the information required for event
            registration and accommodation coordination.
          </p>
        </div>

        <div className="form-submit-row">
          <button type="submit" className="btn btn-primary btn-full">
            Review Registration
          </button>
        </div>
      </form>
    </section>
  );
}
