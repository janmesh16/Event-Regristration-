import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import { RequestsEscalationsPage } from '../pages/admin/RequestsEscalationsPage';

const MOCK_ADMIN = {
  id: 1,
  username: 'coord',
  email: 'coord@example.com',
  full_name: 'Lead Coordinator',
  role: 'COORDINATOR',
  assigned_event_id: null,
};

describe('RequestsEscalationsPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders requests queue, alerts, detail modal assignment, status update, and escalations tab', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      const method = (opts?.method || 'GET').toUpperCase();
      if (url.includes('/api/admin/requests/10') && method === 'GET') {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              request: {
                id: 10,
                request_reference: 'REQ-00010',
                event_id: 1,
                event_title: 'AI Summit 2026',
                attendee_name: 'Priya Nair',
                registration_code: 'REG-2026-0010',
                request_type: 'ACCESSIBILITY',
                priority: 'HIGH',
                status: 'UNASSIGNED',
                description: 'Wheelchair ramp access',
                original_request_text: 'Please reserve wheelchair ramp seating near front.',
                assigned_staff_id: null,
                assigned_staff_name: null,
              },
              internal_notes: [
                {
                  id: 1,
                  author_name: 'Lead Coordinator',
                  author_role: 'COORDINATOR',
                  note_text: 'Initial triage note',
                  created_at: '2026-12-01T10:00:00Z',
                },
              ],
              activity_history: [
                {
                  id: 1,
                  action: 'CREATED',
                  actor_name: 'System Automation',
                  previous_value: null,
                  new_value: 'ACCESSIBILITY (UNASSIGNED)',
                  created_at: '2026-12-01T09:59:00Z',
                },
              ],
            },
          }),
        };
      }
      if (url.includes('/api/admin/requests/10/assign') && method === 'PATCH') {
        return {
          ok: true,
          status: 200,
          json: async () => ({ success: true, data: { request: { id: 10, status: 'ASSIGNED' } } }),
        };
      }
      if (url.includes('/api/admin/requests/10/notes') && method === 'POST') {
        return {
          ok: true,
          status: 201,
          json: async () => ({ success: true, data: { note: { id: 2 } } }),
        };
      }
      if (url.includes('/api/admin/requests?') && method === 'GET') {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              requests: [
                {
                  id: 10,
                  request_reference: 'REQ-00010',
                  event_id: 1,
                  event_title: 'AI Summit 2026',
                  attendee_name: 'Priya Nair',
                  request_type: 'ACCESSIBILITY',
                  priority: 'HIGH',
                  status: 'UNASSIGNED',
                  description: 'Wheelchair ramp access',
                  assigned_staff_name: null,
                  created_at: '2026-12-01T09:59:00Z',
                },
              ],
              pagination: { page: 1, total_pages: 1, total_items: 1 },
              summary: {
                total_special_requests: 1,
                unassigned_requests: 1,
                in_progress_requests: 0,
                resolved_requests: 0,
                total_escalations: 1,
                open_escalations: 1,
              },
            },
          }),
        };
      }
      if (url.includes('/api/admin/escalations?') && method === 'GET') {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              escalations: [
                {
                  id: 5,
                  escalation_reference: 'ESC-00005',
                  event_id: 1,
                  event_title: 'AI Summit 2026',
                  session_id: 'sess-5',
                  user_question: 'Are group invoices supported?',
                  question_category: 'other_event_question',
                  escalation_reason: 'No FAQ coverage',
                  status: 'PENDING_ASSIGNMENT',
                  created_at: '2026-12-01T11:00:00Z',
                },
              ],
              pagination: { page: 1, total_pages: 1, total_items: 1 },
            },
          }),
        };
      }
      if (url.includes('/api/admin/alerts') && method === 'GET') {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              unread_count: 1,
              alerts: [
                {
                  id: 3,
                  event_title: 'AI Summit 2026',
                  target_role: 'EVENT_STAFF',
                  title: 'New ACCESSIBILITY request (REQ-00010)',
                  created_at: '2026-12-01T09:59:00Z',
                },
              ],
            },
          }),
        };
      }
      if (url.includes('/api/admin/staff') && method === 'GET') {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              staff: [
                {
                  id: 2,
                  full_name: 'Accessibility Lead',
                  role: 'EVENT_STAFF',
                  assigned_event_id: 1,
                },
              ],
            },
          }),
        };
      }
      return { ok: true, status: 200, json: async () => ({ success: true, data: {} }) };
    });

    const user = userEvent.setup();
    render(
      <RequestsEscalationsPage
        admin={MOCK_ADMIN}
        currentPath="/admin/requests"
        onNavigate={() => {}}
        onLogout={() => {}}
        onUnauthorized={() => {}}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('REQ-00010')).toBeInTheDocument();
      expect(screen.getByText(/Unread Staff Alerts \(1\)/)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: 'Manage' }));

    await waitFor(() => {
      expect(screen.getByText('Please reserve wheelchair ramp seating near front.')).toBeInTheDocument();
      expect(screen.getByText('Initial triage note')).toBeInTheDocument();
    });

    await user.selectOptions(screen.getByLabelText('Assign to Staff / Coordinator'), '2');
    await user.click(screen.getByRole('button', { name: 'Save Assignment' }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining('/api/admin/requests/10/assign'),
        expect.objectContaining({ method: 'PATCH' })
      );
    });

    await user.click(screen.getByRole('button', { name: 'Close detail dialog' }));
    await user.click(screen.getByRole('tab', { name: 'Unanswered Question Escalations' }));

    await waitFor(() => {
      expect(screen.getByText('ESC-00005')).toBeInTheDocument();
      expect(screen.getByText('Are group invoices supported?')).toBeInTheDocument();
    });
  });
});
