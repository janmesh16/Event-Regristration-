import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import { AdminNotificationsPage } from '../pages/admin/AdminNotificationsPage';

const MOCK_ADMIN = {
  id: 1,
  username: 'coord',
  email: 'coord@example.com',
  full_name: 'Lead Coordinator',
  role: 'COORDINATOR',
  assigned_event_id: null,
};

describe('AdminNotificationsPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders notification metrics, table, detail modal with attempts, and triggers retry', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      const method = (opts?.method || 'GET').toUpperCase();
      if (url.includes('/api/admin/notifications/5/retry') && method === 'POST') {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              notification: {
                id: 5,
                notification_reference: 'NTF-00005',
                notification_type: 'REGISTRATION_ACK',
                recipient_masked: 'ra***@example.com',
                event_title: 'AI Summit 2026',
                related_reference: 'REG-2026-005',
                subject: 'Your Registration is Confirmed – AI Summit 2026',
                delivery_status: 'sent',
                provider_name: 'test_adapter',
                provider_message_id: '<msg-5@test-adapter.local>',
                retry_count: 1,
                max_retries: 3,
              },
              attempts: [
                {
                  id: 1,
                  attempt_number: 1,
                  provider_name: 'smtp',
                  attempt_status: 'failed',
                  error_code: 'SMTP_CONNECTION_ERROR',
                  error_message: 'Temporary connection error',
                  attempted_at: '2026-12-08T10:00:00Z',
                },
                {
                  id: 2,
                  attempt_number: 2,
                  provider_name: 'test_adapter',
                  attempt_status: 'sent',
                  provider_message_id: '<msg-5@test-adapter.local>',
                  attempted_at: '2026-12-08T10:05:00Z',
                },
              ],
            },
          }),
        };
      }
      if (url.includes('/api/admin/notifications/5') && method === 'GET') {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              notification: {
                id: 5,
                notification_reference: 'NTF-00005',
                notification_type: 'REGISTRATION_ACK',
                recipient_masked: 'ra***@example.com',
                event_title: 'AI Summit 2026',
                related_reference: 'REG-2026-005',
                subject: 'Your Registration is Confirmed – AI Summit 2026',
                delivery_status: 'failed',
                provider_name: 'smtp',
                last_error_code: 'SMTP_CONNECTION_ERROR',
                error_message: 'Temporary connection error',
                retry_count: 1,
                max_retries: 3,
              },
              attempts: [
                {
                  id: 1,
                  attempt_number: 1,
                  provider_name: 'smtp',
                  attempt_status: 'failed',
                  error_code: 'SMTP_CONNECTION_ERROR',
                  error_message: 'Temporary connection error',
                  attempted_at: '2026-12-08T10:00:00Z',
                },
              ],
            },
          }),
        };
      }
      if (url.includes('/api/admin/notifications?') && method === 'GET') {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              notifications: [
                {
                  id: 5,
                  notification_reference: 'NTF-00005',
                  notification_type: 'REGISTRATION_ACK',
                  recipient_masked: 'ra***@example.com',
                  event_title: 'AI Summit 2026',
                  related_reference: 'REG-2026-005',
                  subject: 'Your Registration is Confirmed – AI Summit 2026',
                  delivery_status: 'failed',
                  retry_count: 1,
                  max_retries: 3,
                  created_at: '2026-12-08T10:00:00Z',
                  last_attempt_at: '2026-12-08T10:00:00Z',
                },
              ],
              pagination: { page: 1, total_pages: 1, total_items: 1 },
              summary: {
                total_notifications: 1,
                pending_notifications: 0,
                sent_notifications: 0,
                failed_notifications: 1,
                retry_scheduled_notifications: 0,
              },
            },
          }),
        };
      }
      return { ok: true, status: 200, json: async () => ({ success: true, data: {} }) };
    });

    const user = userEvent.setup();
    render(
      <AdminNotificationsPage
        admin={MOCK_ADMIN}
        currentPath="/admin/notifications"
        onNavigate={() => {}}
        onLogout={() => {}}
        onUnauthorized={() => {}}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('NTF-00005')).toBeInTheDocument();
      expect(screen.getByText('ra***@example.com')).toBeInTheDocument();
      expect(screen.getByText('Failed Notifications')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: 'Details' }));
    await waitFor(() => {
      expect(screen.getAllByText(/Temporary connection error/).length).toBeGreaterThanOrEqual(1);
    });

    await user.click(screen.getByRole('button', { name: 'Retry Delivery Now' }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining('/api/admin/notifications/5/retry'),
        expect.objectContaining({ method: 'POST' })
      );
      expect(screen.getByText('<msg-5@test-adapter.local>')).toBeInTheDocument();
    });
  });
});
