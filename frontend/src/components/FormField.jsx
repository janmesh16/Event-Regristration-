export function FormField({
  id,
  name,
  label,
  type = 'text',
  value,
  onChange,
  onBlur,
  error = '',
  hint = '',
  required = false,
  placeholder = '',
  autoComplete,
  inputMode,
  autoCorrect,
  autoCapitalize,
  spellCheck,
  maxLength,
  multiline = false,
  rows = 4,
  disabled = false,
  footerSlot = null,
}) {
  const hintId = hint ? `${id}-hint` : null;
  const errorId = `${id}-error`;
  const hasError = Boolean(error);

  const describedByIds = [];
  if (hintId) describedByIds.push(hintId);
  if (hasError) describedByIds.push(errorId);
  const ariaDescribedBy = describedByIds.length > 0 ? describedByIds.join(' ') : undefined;

  const sharedProps = {
    id,
    name,
    value,
    onChange: (e) => onChange(name, e.target.value),
    onBlur: () => onBlur(name),
    placeholder,
    required,
    maxLength,
    disabled,
    'aria-invalid': hasError ? 'true' : 'false',
    'aria-describedby': ariaDescribedBy,
    className: `field-control ${hasError ? 'field-control--invalid' : ''}`,
  };

  return (
    <div className={`form-field ${hasError ? 'form-field--invalid' : ''}`}>
      <div className="field-label-row">
        <label htmlFor={id} className="field-label">
          {label}
          {required ? (
            <span className="required-mark" aria-hidden="true">
              *
            </span>
          ) : (
            <span className="optional-tag">(Optional)</span>
          )}
        </label>
      </div>

      {hint && (
        <p id={hintId} className="field-hint">
          {hint}
        </p>
      )}

      {multiline ? (
        <textarea {...sharedProps} rows={rows} className={`${sharedProps.className} field-textarea`} />
      ) : (
        <input
          {...sharedProps}
          type={type}
          autoComplete={autoComplete}
          inputMode={inputMode}
          autoCorrect={autoCorrect}
          autoCapitalize={autoCapitalize}
          spellCheck={spellCheck}
        />
      )}

      {footerSlot}

      {hasError && (
        <p id={errorId} className="field-error">
          <span className="field-error-icon" role="img" aria-label="Error">
            !
          </span>
          <span>{error}</span>
        </p>
      )}
    </div>
  );
}
