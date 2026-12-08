import { getApiBaseUrl } from './registrationService';

// CSRF token is held strictly in JS memory (never in localStorage or sessionStorage).
let inMemoryCsrfToken = '';

export function setCsrfToken(token) {
  inMemoryCsrfToken = typeof token === 'string' ? token : '';
}

export function clearCsrfToken() {
  inMemoryCsrfToken = '';
}

async function adminFetch(path, options = {}) {
  const baseUrl = getApiBaseUrl();
  const method = (options.method || 'GET').toUpperCase();
  const headers = {
    Accept: 'application/json',
    ...(options.headers || {}),
  };

  if (options.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  if (method !== 'GET' && method !== 'HEAD' && inMemoryCsrfToken) {
    headers['X-CSRF-Token'] = inMemoryCsrfToken;
  }

  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...options,
      method,
      headers,
      credentials: 'include',
    });
  } catch {
    return {
      ok: false,
      status: 0,
      code: 'NETWORK_ERROR',
      message: 'Unable to reach the server. Please verify the backend is running.',
    };
  }

  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  if (response.ok && body?.success) {
    return {
      ok: true,
      status: response.status,
      data: body.data ?? null,
      message: body.message ?? '',
    };
  }

  return {
    ok: false,
    status: response.status,
    code: body?.error?.code || 'REQUEST_FAILED',
    message: body?.error?.message || 'Unable to complete the administrative request.',
    fields: body?.error?.fields || {},
  };
}

export async function loginAdmin({ email, password }) {
  const res = await adminFetch('/api/admin/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email: email.trim(), password }),
  });

  if (res.ok && res.data?.csrf_token) {
    setCsrfToken(res.data.csrf_token);
  }
  return res;
}

export async function logoutAdmin() {
  const res = await adminFetch('/api/admin/auth/logout', {
    method: 'POST',
  });
  clearCsrfToken();
  return res;
}

export async function fetchCurrentAdmin() {
  const res = await adminFetch('/api/admin/auth/me', { method: 'GET' });
  if (res.ok && res.data?.csrf_token) {
    setCsrfToken(res.data.csrf_token);
  } else if (!res.ok) {
    clearCsrfToken();
  }
  return res;
}

export async function fetchDashboardSummary() {
  return adminFetch('/api/admin/dashboard/summary', { method: 'GET' });
}

export async function fetchAttendees({
  page = 1,
  limit = 20,
  search = '',
  eventId = '',
  status = '',
  dateFrom = '',
  dateTo = '',
} = {}) {
  const params = new URLSearchParams();
  params.set('page', String(page));
  params.set('limit', String(limit));
  if (search?.trim()) params.set('search', search.trim());
  if (eventId) params.set('event_id', String(eventId));
  if (status) params.set('status', status);
  if (dateFrom) params.set('date_from', dateFrom);
  if (dateTo) params.set('date_to', dateTo);

  return adminFetch(`/api/admin/attendees?${params.toString()}`, { method: 'GET' });
}

export async function fetchAttendeeDetail(attendeeId) {
  return adminFetch(`/api/admin/attendees/${encodeURIComponent(attendeeId)}`, {
    method: 'GET',
  });
}

export async function fetchSpecialRequests({
  page = 1,
  limit = 20,
  eventId = '',
  status = '',
  requestType = '',
  priority = '',
  assignedStaffId = '',
  search = '',
} = {}) {
  const params = new URLSearchParams();
  params.set('page', String(page));
  params.set('limit', String(limit));
  if (eventId) params.set('event_id', String(eventId));
  if (status) params.set('status', status);
  if (requestType) params.set('request_type', requestType);
  if (priority) params.set('priority', priority);
  if (assignedStaffId) params.set('assigned_staff_id', String(assignedStaffId));
  if (search?.trim()) params.set('search', search.trim());
  return adminFetch(`/api/admin/requests?${params.toString()}`, { method: 'GET' });
}

export async function fetchSpecialRequestDetail(requestId) {
  return adminFetch(`/api/admin/requests/${encodeURIComponent(requestId)}`, {
    method: 'GET',
  });
}

export async function assignSpecialRequest(requestId, assignedStaffId) {
  return adminFetch(`/api/admin/requests/${encodeURIComponent(requestId)}/assign`, {
    method: 'PATCH',
    body: JSON.stringify({ assigned_staff_id: Number(assignedStaffId) }),
  });
}

export async function updateSpecialRequestStatus(requestId, { status, notes } = {}) {
  return adminFetch(`/api/admin/requests/${encodeURIComponent(requestId)}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status, ...(notes ? { notes } : {}) }),
  });
}

export async function addSpecialRequestNote(requestId, noteText) {
  return adminFetch(`/api/admin/requests/${encodeURIComponent(requestId)}/notes`, {
    method: 'POST',
    body: JSON.stringify({ note_text: noteText }),
  });
}

export async function fetchEscalations({
  page = 1,
  limit = 20,
  eventId = '',
  status = '',
  questionCategory = '',
  assignedTo = '',
  search = '',
} = {}) {
  const params = new URLSearchParams();
  params.set('page', String(page));
  params.set('limit', String(limit));
  if (eventId) params.set('event_id', String(eventId));
  if (status) params.set('status', status);
  if (questionCategory) params.set('question_category', questionCategory);
  if (assignedTo) params.set('assigned_to', String(assignedTo));
  if (search?.trim()) params.set('search', search.trim());
  return adminFetch(`/api/admin/escalations?${params.toString()}`, { method: 'GET' });
}

export async function fetchEscalationDetail(escalationId) {
  return adminFetch(`/api/admin/escalations/${encodeURIComponent(escalationId)}`, {
    method: 'GET',
  });
}

export async function assignEscalation(escalationId, assignedStaffId) {
  return adminFetch(`/api/admin/escalations/${encodeURIComponent(escalationId)}/assign`, {
    method: 'PATCH',
    body: JSON.stringify({ assigned_staff_id: Number(assignedStaffId) }),
  });
}

export async function updateEscalationStatus(escalationId, { status, notes } = {}) {
  return adminFetch(`/api/admin/escalations/${encodeURIComponent(escalationId)}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status, ...(notes ? { notes } : {}) }),
  });
}

export async function addEscalationNote(escalationId, noteText) {
  return adminFetch(`/api/admin/escalations/${encodeURIComponent(escalationId)}/notes`, {
    method: 'POST',
    body: JSON.stringify({ note_text: noteText }),
  });
}

export async function fetchStaffUsers(eventId = '') {
  const query = eventId ? `?event_id=${encodeURIComponent(eventId)}` : '';
  return adminFetch(`/api/admin/staff${query}`, { method: 'GET' });
}

export async function fetchInternalAlerts({ eventId = '', isRead = '' } = {}) {
  const params = new URLSearchParams();
  if (eventId) params.set('event_id', String(eventId));
  if (isRead !== '') params.set('is_read', String(isRead));
  const q = params.toString();
  return adminFetch(`/api/admin/alerts${q ? `?${q}` : ''}`, { method: 'GET' });
}

export async function markInternalAlertRead(alertId) {
  return adminFetch(`/api/admin/alerts/${encodeURIComponent(alertId)}/read`, {
    method: 'PATCH',
  });
}

export async function retryFailedAnalysis(analysisId) {
  return adminFetch(`/api/admin/analyses/${encodeURIComponent(analysisId)}/retry`, {
    method: 'POST',
  });
}

export async function fetchAdminFaqs(eventId = '') {
  const query = eventId ? `?event_id=${encodeURIComponent(eventId)}` : '';
  return adminFetch(`/api/admin/faqs${query}`, { method: 'GET' });
}

export async function createAdminFaq(payload) {
  return adminFetch('/api/admin/faqs', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateAdminFaq(faqId, payload) {
  return adminFetch(`/api/admin/faqs/${encodeURIComponent(faqId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function fetchAdminNotifications({
  page = 1,
  limit = 20,
  eventId = '',
  notificationType = '',
  deliveryStatus = '',
  dateFrom = '',
  dateTo = '',
  search = '',
} = {}) {
  const params = new URLSearchParams();
  params.set('page', String(page));
  params.set('limit', String(limit));
  if (eventId) params.set('event_id', String(eventId));
  if (notificationType) params.set('notification_type', notificationType);
  if (deliveryStatus) params.set('delivery_status', deliveryStatus);
  if (dateFrom) params.set('date_from', dateFrom);
  if (dateTo) params.set('date_to', dateTo);
  if (search?.trim()) params.set('search', search.trim());
  return adminFetch(`/api/admin/notifications?${params.toString()}`, { method: 'GET' });
}

export async function fetchNotificationSummary() {
  return adminFetch('/api/admin/notifications/summary', { method: 'GET' });
}

export async function fetchNotificationDetail(notificationId) {
  return adminFetch(`/api/admin/notifications/${encodeURIComponent(notificationId)}`, {
    method: 'GET',
  });
}

export async function retryAdminNotification(notificationId) {
  return adminFetch(`/api/admin/notifications/${encodeURIComponent(notificationId)}/retry`, {
    method: 'POST',
  });
}

export async function processDueNotifications() {
  return adminFetch('/api/admin/notifications/process-due', {
    method: 'POST',
  });
}
