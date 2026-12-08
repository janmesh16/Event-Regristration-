import { getApiBaseUrl } from './registrationService';

export async function sendAssistantMessage({ eventId, sessionId, message }) {
  const baseUrl = getApiBaseUrl();

  let response;
  try {
    response = await fetch(`${baseUrl}/api/assistant/message`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        event_id: eventId,
        session_id: sessionId,
        message: message.trim(),
      }),
    });
  } catch {
    return {
      ok: false,
      status: 0,
      code: 'NETWORK_ERROR',
      message: 'Unable to reach the FAQ assistant service. Please check your connection and retry.',
    };
  }

  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  if (response.ok && body?.success && body?.data) {
    return {
      ok: true,
      status: response.status,
      data: body.data,
    };
  }

  return {
    ok: false,
    status: response.status,
    code: body?.error?.code || 'ASSISTANT_ERROR',
    message:
      body?.error?.message ||
      'The AI FAQ assistant could not process your question right now.',
  };
}
