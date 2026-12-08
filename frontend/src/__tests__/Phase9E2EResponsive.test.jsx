import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import { RegistrationPage } from '../pages/RegistrationPage';
import { AdminDashboardPage } from '../pages/admin/AdminDashboardPage';

const MOCK_ADMIN = {
  id: 1,
  username: 'coord',
  email: 'coord@example.com',
  full_name: 'Lead Coordinator',
  role: 'COORDINATOR',
  assigned_event_id: null,
};

describe('Phase 9 Frontend Responsiveness, Accessibility, and Integration Flows', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it.each([1440, 1280, 768, 375])(
    'renders registration page & chatbot cleanly at viewport width %ipx with accessible roles',
    async (width) => {
      Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: width });
      window.dispatchEvent(new Event('resize'));

      vi.spyOn(globalThis, 'fetch').mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          success: true,
          data: {
            event: {
              id: 1,
              event_code: 'AI-SYMP-2026',
              title: 'AI & Prompt Engineering Symposium 2026',
              description: 'Approved event overview.',
              start_time: '2026-12-20T09:30:00',
              end_time: '2026-12-20T17:00:00',
              timezone: 'Asia/Kolkata',
              venue_name: 'Main Auditorium A',
              status: 'OPEN',
              max_capacity: 200,
              seats_remaining: 150,
            },
            faqs: [],
          },
        }),
      });

      render(<RegistrationPage onNavigate={() => {}} />);

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /AI & Prompt Engineering Symposium 2026/i })).toBeInTheDocument();
      });

      expect(screen.getByLabelText(/Full Name/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Email Address/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Review Registration/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Open FAQ Assistant/i })).toBeInTheDocument();
    }
  );

  it('supports keyboard-accessible mobile sidebar toggle on AdminDashboardPage at 375px', async () => {
    Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 375 });
    window.dispatchEvent(new Event('resize'));

    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        success: true,
        data: {
          summary: {
            total_registrations: 12,
            total_capacity: 200,
            available_seats: 188,
            total_events: 1,
            pending_special_requests: 2,
            unassigned_requests: 1,
            open_escalations: 1,
            unread_alerts: 1,
          },
          events: [],
          recent_registrations: [],
          registration_trends: [],
        },
      }),
    });

    const user = userEvent.setup();
    render(
      <AdminDashboardPage
        admin={MOCK_ADMIN}
        currentPath="/admin/dashboard"
        onNavigate={() => {}}
        onLogout={() => {}}
        onUnauthorized={() => {}}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('12')).toBeInTheDocument();
    });

    const menuBtn = screen.getByRole('button', { name: /Menu/i });
    expect(menuBtn).toHaveAttribute('aria-expanded', 'false');
    await user.click(menuBtn);
    expect(menuBtn).toHaveAttribute('aria-expanded', 'true');
  });
});
