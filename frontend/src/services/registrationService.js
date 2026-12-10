import { SAMPLE_EVENT_INFO } from '../data/sampleEventInfo';
import { DEMO_SCENARIOS, simulateRegistrationResponse } from './registrationMockAdapter';

const DEFAULT_TIMEOUT_MS = 10000;

export function getApiBaseUrl() {
  if (import.meta.env.VITE_USE_DEV_PROXY === 'true') {
    return '';
  }
  const configured = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:5001';
  if (configured === '/') return '';
  return configured.replace(/\/+$/, '');
}

export function isDemoModeDefault() {
  return import.meta.env.VITE_DEMO_MODE === 'true';
}

export function areDemoControlsEnabled() {
  return import.meta.env.VITE_ENABLE_DEMO_CONTROLS === 'true' || import.meta.env.DEV;
}

/**
 * Maps Phase 1 backend `details` array (`[{ field, issue }]`) into frontend field keys.
 */
function mapBackendFieldErrors(details) {
  if (!Array.isArray(details)) return {};

  const backendToFrontendField = {
    full_name: 'fullName',
    email: 'email',
    organization: 'organization',
    phone: 'phone',
    ticket_type: 'ticketType',
    accommodation_notes: 'accommodationNotes',
  };

  const mapped = {};
  for (const item of details) {
    if (!item || typeof item !== 'object') continue;
    const key = backendToFrontendField[item.field] || item.field;
    if (key && item.issue) {
      mapped[key] = item.issue;
    }
  }
  return mapped;
}

function buildRegistrationPayload(formValues, eventId) {
  const payload = {
    event_id: eventId,
    full_name: formValues.fullName.trim(),
    email: formValues.email.trim(),
    ticket_type: formValues.ticketType || 'GENERAL',
  };

  const organization = formValues.organization?.trim();
  if (organization) payload.organization = organization;

  const phone = formValues.phone?.trim();
  if (phone) payload.phone = phone;

  const notes = formValues.accommodationNotes?.trim();
  if (notes) payload.accommodation_notes = notes;

  return payload;
}

async function fetchWithTimeout(url, options = {}, timeoutMs = DEFAULT_TIMEOUT_MS) {
  const controller = new AbortController();
  const externalSignal = options.signal;
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  if (externalSignal) {
    if (externalSignal.aborted) {
      clearTimeout(timeoutId);
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', () => controller.abort(), { once: true });
    }
  }

  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timeoutId);
  }
}

/**
 * Fetches public event metadata from `GET /api/event-info`.
 * Falls back cleanly to labelled sample metadata when the backend is unavailable.
 */
export async function fetchEventInfo({ eventId, signal } = {}) {
  const baseUrl = getApiBaseUrl();
  const query = eventId ? `?event_id=${encodeURIComponent(eventId)}` : '';

  try {
    const response = await fetchWithTimeout(`${baseUrl}/api/event-info${query}`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
    });

    if (!response.ok) {
      return {
        ok: false,
        event: SAMPLE_EVENT_INFO,
        isSample: true,
        reason: 'BACKEND_ERROR',
      };
    }

    const body = await response.json();
    if (body?.success && body?.data?.event) {
      return {
        ok: true,
        event: { ...body.data.event, is_sample_data: false },
        faqs: Array.isArray(body.data.faqs) ? body.data.faqs : [],
        isSample: false,
      };
    }

    return {
      ok: false,
      event: SAMPLE_EVENT_INFO,
      faqs: [],
      isSample: true,
      reason: 'INVALID_RESPONSE',
    };
  } catch {
    return {
      ok: false,
      event: SAMPLE_EVENT_INFO,
      faqs: [],
      isSample: true,
      reason: 'BACKEND_UNREACHABLE',
    };
  }
}

/**
 * Submits attendee registration to `POST /api/registrations` per Phase 1 API contract.
 * Does NOT fabricate success responses in live mode; uses isolated mock adapter only
 * when explicitly running a DEMO MODE scenario.
 */
export async function submitRegistration(
  formValues,
  { eventId = 1, demoScenario = DEMO_SCENARIOS.LIVE } = {}
) {
  const payload = buildRegistrationPayload(formValues, eventId);

  if (demoScenario && demoScenario !== DEMO_SCENARIOS.LIVE) {
    return simulateRegistrationResponse(payload, demoScenario);
  }

  const baseUrl = getApiBaseUrl();

  try {
    const response = await fetchWithTimeout(`${baseUrl}/api/registrations`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(payload),
    });

    let body = null;
    try {
      body = await response.json();
    } catch {
      body = null;
    }

    if (response.status === 201 && body?.success && body?.data) {
      return {
        ok: true,
        state: 'SUCCESS',
        isDemo: false,
        data: body.data,
      };
    }

    const errorCode = body?.error?.code || '';
    const backendMessage = body?.error?.message;

    if (response.status === 400 || response.status === 422 || errorCode === 'VALIDATION_ERROR') {
      return {
        ok: false,
        state: 'VALIDATION_ERROR',
        isDemo: false,
        code: errorCode || 'VALIDATION_ERROR',
        message: backendMessage || 'Please review the highlighted fields and try again.',
        fieldErrors: mapBackendFieldErrors(body?.error?.details),
      };
    }

    if (response.status === 404 || errorCode === 'EVENT_NOT_FOUND') {
      return {
        ok: false,
        state: 'EVENT_UNAVAILABLE',
        isDemo: false,
        code: errorCode || 'EVENT_NOT_FOUND',
        message: backendMessage || 'The selected event could not be found.',
      };
    }

    if (response.status === 409) {
      if (errorCode === 'EVENT_CAPACITY_FULL') {
        return {
          ok: false,
          state: 'CAPACITY_FULL',
          isDemo: false,
          code: errorCode,
          message:
            backendMessage ||
            'Registration is closed because this event has reached its capacity.',
        };
      }

      if (errorCode === 'REGISTRATION_CLOSED') {
        return {
          ok: false,
          state: 'EVENT_UNAVAILABLE',
          isDemo: false,
          code: errorCode,
          message: backendMessage || 'This event is currently not accepting registrations.',
        };
      }

      return {
        ok: false,
        state: 'DUPLICATE_REGISTRATION',
        isDemo: false,
        code: errorCode || 'DUPLICATE_REGISTRATION',
        message:
          backendMessage ||
          'An attendee with this email address is already registered for this event.',
      };
    }

    if (response.status === 429) {
      return {
        ok: false,
        state: 'NETWORK_ERROR',
        isDemo: false,
        code: 'RATE_LIMIT_EXCEEDED',
        message: 'Too many registration attempts. Please wait a moment and try again.',
      };
    }

    return {
      ok: false,
      state: 'NETWORK_ERROR',
      isDemo: false,
      code: errorCode || 'SERVER_ERROR',
      message:
        'The registration service could not complete your request right now. Please try again shortly.',
    };
  } catch (err) {
    const isTimeout = err?.name === 'AbortError';
    return {
      ok: false,
      state: 'NETWORK_ERROR',
      isDemo: false,
      code: isTimeout ? 'REQUEST_TIMEOUT' : 'NETWORK_ERROR',
      message: isTimeout
        ? 'The registration request timed out. Please verify the backend service is running and try again.'
        : 'Unable to connect to the registration server. Please check your network or try again shortly.',
    };
  }
}
