export const DEMO_SCENARIOS = {
  LIVE: 'LIVE',
  SUCCESS: 'DEMO_SUCCESS',
  DUPLICATE: 'DEMO_DUPLICATE',
  CAPACITY_FULL: 'DEMO_CAPACITY_FULL',
  VALIDATION_ERROR: 'DEMO_VALIDATION_ERROR',
  NETWORK_ERROR: 'DEMO_NETWORK_ERROR',
};

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Isolated development mock adapter for testing UI states before Phase 3 backend exists.
 * Every mocked success payload explicitly carries `isDemo: true` so it can NEVER be
 * represented as a real persisted registration.
 */
export async function simulateRegistrationResponse(payload, scenario) {
  await wait(450);

  switch (scenario) {
    case DEMO_SCENARIOS.SUCCESS: {
      const hasNotes = Boolean(payload.accommodation_notes?.trim());
      return {
        ok: true,
        state: 'SUCCESS',
        isDemo: true,
        data: {
          registration_code: 'DEMO-PREVIEW-001',
          event_id: payload.event_id,
          event_title: 'AI & Prompt Engineering Symposium 2026 (Sample Event)',
          full_name: payload.full_name,
          email: payload.email.trim().toLowerCase(),
          registration_status: 'SIMULATED_PREVIEW',
          special_request_recorded: hasNotes,
          special_request_notice: hasNotes
            ? 'Demo preview: In production, your accommodation note is logged for coordinator review and remains pending approval.'
            : null,
          acknowledgement_status: 'SIMULATED_DEMO',
          registered_at: new Date().toISOString(),
        },
      };
    }

    case DEMO_SCENARIOS.DUPLICATE:
      return {
        ok: false,
        state: 'DUPLICATE_REGISTRATION',
        isDemo: true,
        code: 'DUPLICATE_REGISTRATION',
        message:
          'This email address is already registered for the event. Please use a different email or contact the event coordinator if you need assistance.',
      };

    case DEMO_SCENARIOS.CAPACITY_FULL:
      return {
        ok: false,
        state: 'CAPACITY_FULL',
        isDemo: true,
        code: 'EVENT_CAPACITY_FULL',
        message:
          'Registration is currently closed because the event has reached its maximum capacity.',
      };

    case DEMO_SCENARIOS.VALIDATION_ERROR:
      return {
        ok: false,
        state: 'VALIDATION_ERROR',
        isDemo: true,
        code: 'VALIDATION_ERROR',
        message: 'Please correct the highlighted fields and try again.',
        fieldErrors: {
          email: 'Simulated backend check: Please provide a valid academic or personal email.',
        },
      };

    case DEMO_SCENARIOS.NETWORK_ERROR:
    default:
      return {
        ok: false,
        state: 'NETWORK_ERROR',
        isDemo: true,
        code: 'NETWORK_ERROR',
        message:
          'Unable to reach the registration server right now. Please check your connection and try again.',
      };
  }
}
