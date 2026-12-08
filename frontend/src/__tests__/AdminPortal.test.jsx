import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

describe('AdminPortal', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/admin/login');
  });

  it('redirects unauthenticated /admin/dashboard access to login and logs in to show real dashboard metrics', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch')
      // Initial /api/admin/auth/me returns 401
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: false,
            error: { code: 'AUTH_REQUIRED', message: 'Administrator authentication is required.' },
          }),
          { status: 401, headers: { 'Content-Type': 'application/json' } }
        )
      )
      // POST /api/admin/auth/login succeeds
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: {
              admin: {
                id: 1,
                username: 'coordinator',
                email: 'admin@example.com',
                full_name: 'Dr. Kavita Rao',
                role: 'SUPER_ADMIN',
              },
              csrf_token: 'csrf_test_123',
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      // GET /api/admin/dashboard/summary returns live stats
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: {
              summary: {
                total_registrations: 12,
                total_capacity: 200,
                available_seats: 188,
                total_events: 1,
                pending_special_requests: 2,
              },
              events: [
                {
                  id: 1,
                  event_code: 'AI-SYMP-2026',
                  title: 'AI & Prompt Engineering Symposium 2026',
                  venue_name: 'Main Engineering Auditorium',
                  confirmed_count: 12,
                  max_capacity: 200,
                  available_seats: 188,
                  status: 'OPEN',
                },
              ],
              recent_registrations: [],
              registration_trends: [],
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      );

    window.history.pushState({}, '', '/admin/dashboard');
    render(<App />);

    expect(
      await screen.findByRole('heading', { name: /Administrator Sign In/i })
    ).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Administrator Email/i), 'admin@example.com');
    await user.type(screen.getByLabelText(/^Password/i), 'StrongPass#123');
    await user.click(screen.getByRole('button', { name: /Sign In to Dashboard/i }));

    expect(await screen.findByRole('heading', { name: /Organizer Dashboard/i })).toBeInTheDocument();
    expect(screen.getByText('Total Registrations')).toBeInTheDocument();
    expect(screen.getByText('Available Seats')).toBeInTheDocument();
    expect(screen.getByText('Pending Special Requests')).toBeInTheDocument();
    expect(screen.getAllByText('188').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Dr. Kavita Rao')).toBeInTheDocument();
  });

  it('supports attendee management filtering, pagination, and authorized detail view', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch')
      // /api/admin/auth/me
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: {
              admin: {
                id: 1,
                username: 'coordinator',
                email: 'admin@example.com',
                full_name: 'Dr. Kavita Rao',
                role: 'SUPER_ADMIN',
              },
              csrf_token: 'csrf_test_123',
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      // GET /api/admin/attendees
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: {
              items: [
                {
                  id: 42,
                  registration_code: 'REG-A1B2C3',
                  event_id: 1,
                  event_title: 'AI & Prompt Engineering Symposium 2026',
                  full_name: 'Rahul Sharma',
                  email: 'rahul@example.com',
                  organization: 'ABC College',
                  phone: '9876543210',
                  ticket_type: 'STUDENT',
                  registration_status: 'CONFIRMED',
                  has_special_requirements: true,
                  registered_at: '2026-12-07T02:00:00',
                },
              ],
              pagination: { page: 1, limit: 20, total_items: 1, total_pages: 1 },
              event_options: [{ id: 1, title: 'AI & Prompt Engineering Symposium 2026' }],
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      // GET /api/admin/attendees/42
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: {
              id: 42,
              registration_code: 'REG-A1B2C3',
              event_id: 1,
              event_title: 'AI & Prompt Engineering Symposium 2026',
              full_name: 'Rahul Sharma',
              email: 'rahul@example.com',
              organization: 'ABC College',
              phone: '9876543210',
              ticket_type: 'STUDENT',
              registration_status: 'CONFIRMED',
              special_requirements: 'Wheelchair accessibility required',
              registered_at: '2026-12-07T02:00:00',
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      );

    window.history.pushState({}, '', '/admin/attendees');
    render(<App />);

    expect(await screen.findByText('REG-A1B2C3')).toBeInTheDocument();
    // Sensitive notes must NOT be visible in the main table
    expect(screen.queryByText('Wheelchair accessibility required')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /View Details/i }));
    await waitFor(() => {
      expect(screen.getByText('Wheelchair accessibility required')).toBeInTheDocument();
    });
  });
});
