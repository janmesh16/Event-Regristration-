const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const PHONE_PATTERN = /^[+\d][\d\s\-()]{5,28}\d$/;

export const TICKET_TYPES = [
  { value: 'GENERAL', label: 'General Attendee', description: 'Standard symposium pass' },
  { value: 'STUDENT', label: 'Student', description: 'Academic / university participant' },
  { value: 'SPEAKER', label: 'Speaker / Panelist', description: 'Invited presenter or guest' },
];

export const FIELD_LIMITS = {
  fullNameMin: 2,
  fullNameMax: 150,
  emailMax: 255,
  organizationMax: 150,
  phoneMax: 30,
  accommodationMax: 1000,
};

/**
 * Validates a single registration form field for immediate UX feedback.
 * Authoritative business validation remains on the Flask backend.
 */
export function validateField(name, rawValue) {
  const value = typeof rawValue === 'string' ? rawValue.trim() : '';

  switch (name) {
    case 'fullName': {
      if (!value) {
        return 'Enter your full name to register.';
      }
      if (value.length < FIELD_LIMITS.fullNameMin) {
        return `Full name must be at least ${FIELD_LIMITS.fullNameMin} characters.`;
      }
      if (value.length > FIELD_LIMITS.fullNameMax) {
        return `Full name must be ${FIELD_LIMITS.fullNameMax} characters or fewer.`;
      }
      return '';
    }

    case 'email': {
      if (!value) {
        return 'Enter your email address.';
      }
      if (value.length > FIELD_LIMITS.emailMax) {
        return `Email address must be ${FIELD_LIMITS.emailMax} characters or fewer.`;
      }
      if (!EMAIL_PATTERN.test(value)) {
        return 'Enter an email address in the format you@example.com.';
      }
      return '';
    }

    case 'organization': {
      if (value.length > FIELD_LIMITS.organizationMax) {
        return `College or organization must be ${FIELD_LIMITS.organizationMax} characters or fewer.`;
      }
      return '';
    }

    case 'phone': {
      if (!value) {
        return '';
      }
      if (value.length > FIELD_LIMITS.phoneMax || !PHONE_PATTERN.test(value)) {
        return 'Enter a valid contact number (7–30 digits, +, spaces, or hyphens).';
      }
      return '';
    }

    case 'ticketType': {
      const allowed = TICKET_TYPES.map((item) => item.value);
      if (!allowed.includes(rawValue)) {
        return 'Select a valid registration category.';
      }
      return '';
    }

    case 'accommodationNotes': {
      if (value.length > FIELD_LIMITS.accommodationMax) {
        return `Special requirements must be ${FIELD_LIMITS.accommodationMax} characters or fewer.`;
      }
      return '';
    }

    default:
      return '';
  }
}

/**
 * Validates all registration form fields and returns an errors map keyed by field name.
 */
export function validateRegistrationForm(values) {
  const fields = ['fullName', 'email', 'organization', 'phone', 'ticketType', 'accommodationNotes'];
  const errors = {};

  for (const field of fields) {
    const message = validateField(field, values[field]);
    if (message) {
      errors[field] = message;
    }
  }

  return errors;
}
