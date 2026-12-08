import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

function mockEventInfoSuccess() {
  return new Response(
    JSON.stringify({
      success: true,
      data: {
        event: {
          id: 1,
          event_code: 'AI-SYMP-2026',
          title: 'AI & Prompt Engineering Symposium 2026',
          description: 'Annual academic symposium covering applied LLMs and prompt architecture.',
          start_time: '2026-12-20T09:30:00Z',
          end_time: '2026-12-20T17:00:00Z',
          timezone: 'Asia/Kolkata',
          venue_name: 'Main Engineering Auditorium, Block C',
          status: 'OPEN',
          max_capacity: 200,
          seats_remaining: 42,
        },
        faqs: [],
      },
    }),
    { status: 200, headers: { 'Content-Type': 'application/json' } }
  );
}

describe('RegistrationPage', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/');
  });
  it('1. renders event info header and registration form cleanly', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(mockEventInfoSuccess());
    render(<App />);

    expect(
      await screen.findByRole('heading', { name: 'AI & Prompt Engineering Symposium 2026' })
    ).toBeInTheDocument();
    expect(screen.getByText(/42 of 200 seats remaining/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Full Name/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Email Address/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/College \/ Organization/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Contact Number/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Special Requirements \/ Accommodation Needs/i)).toBeInTheDocument();
  });

  it('2. shows field validation errors and focuses first invalid field on empty submit', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(mockEventInfoSuccess());
    render(<App />);

    await screen.findByRole('button', { name: /Review Registration/i });
    await user.click(screen.getByRole('button', { name: /Review Registration/i }));

    expect(screen.getByText('Enter your full name to register.')).toBeInTheDocument();
    expect(screen.getByText('Enter your email address.')).toBeInTheDocument();
    expect(screen.getByLabelText(/Full Name/i)).toHaveFocus();
  });

  it('4 & 5. validates invalid email format and missing mandatory field', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(mockEventInfoSuccess());
    render(<App />);

    const nameInput = await screen.findByLabelText(/Full Name/i);
    const emailInput = screen.getByLabelText(/Email Address/i);

    await user.type(emailInput, 'not-an-email');
    await user.tab();
    expect(
      screen.getByText('Enter an email address in the format you@example.com.')
    ).toBeInTheDocument();

    await user.clear(emailInput);
    await user.type(emailInput, 'aarav@example.com');
    await user.click(screen.getByRole('button', { name: /Review Registration/i }));

    expect(screen.getByText('Enter your full name to register.')).toBeInTheDocument();
    expect(nameInput).toHaveFocus();
  });

  it('3, 6 & 7. reviews valid data + special requirement and displays backend 201 acknowledgement', async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(mockEventInfoSuccess())
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: {
              registration_code: 'REG-7C4E19',
              event_id: 1,
              event_title: 'AI & Prompt Engineering Symposium 2026',
              full_name: 'Aarav Sharma',
              email: 'aarav.sharma@example.com',
              registration_status: 'CONFIRMED',
              special_request_recorded: true,
              special_request_notice:
                'Your accommodation note has been recorded for coordinator review and is pending approval.',
              acknowledgement_status: 'RECORDED',
              registered_at: '2026-12-07T01:15:00Z',
            },
          }),
          { status: 201, headers: { 'Content-Type': 'application/json' } }
        )
      );

    render(<App />);

    await user.type(await screen.findByLabelText(/Full Name/i), 'Aarav Sharma');
    await user.type(screen.getByLabelText(/Email Address/i), 'Aarav.Sharma@Example.com');
    await user.type(screen.getByLabelText(/College \/ Organization/i), 'Dept of CS');
    await user.type(screen.getByLabelText(/Contact Number/i), '+91 98765 43210');
    await user.click(screen.getByLabelText(/Student/i));
    await user.type(
      screen.getByLabelText(/Special Requirements \/ Accommodation Needs/i),
      'I require wheelchair accessibility at the event venue.'
    );

    await user.click(screen.getByRole('button', { name: /Review Registration/i }));
    expect(
      screen.getByRole('heading', { name: /Review Your Registration Details/i })
    ).toBeInTheDocument();
    expect(
      screen.getByText('I require wheelchair accessibility at the event venue.')
    ).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Confirm & Submit Registration/i }));

    expect(await screen.findByText('REG-7C4E19')).toBeInTheDocument();
    expect(screen.getByText(/recorded for coordinator review and is pending approval/i)).toBeInTheDocument();

    const postCall = fetchMock.mock.calls[1];
    expect(postCall[0]).toMatch(/\/api\/registrations$/);
    expect(JSON.parse(postCall[1].body)).toEqual({
      event_id: 1,
      full_name: 'Aarav Sharma',
      email: 'Aarav.Sharma@Example.com',
      organization: 'Dept of CS',
      phone: '+91 98765 43210',
      ticket_type: 'STUDENT',
      accommodation_notes: 'I require wheelchair accessibility at the event venue.',
    });
  });

  it('8. handles duplicate registration (409 DUPLICATE_REGISTRATION)', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(mockEventInfoSuccess())
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: false,
            error: {
              code: 'DUPLICATE_REGISTRATION',
              message: 'An attendee with this email address is already registered for the event.',
            },
          }),
          { status: 409, headers: { 'Content-Type': 'application/json' } }
        )
      );

    render(<App />);
    await user.type(await screen.findByLabelText(/Full Name/i), 'Aarav Sharma');
    await user.type(screen.getByLabelText(/Email Address/i), 'aarav@example.com');
    await user.click(screen.getByRole('button', { name: /Review Registration/i }));
    await user.click(screen.getByRole('button', { name: /Confirm & Submit Registration/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/Already registered for this event/i);
    expect(screen.getByRole('button', { name: /Change Email Address/i })).toBeInTheDocument();
  });

  it('9. handles event capacity full (409 EVENT_CAPACITY_FULL)', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(mockEventInfoSuccess())
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: false,
            error: {
              code: 'EVENT_CAPACITY_FULL',
              message: 'Registration is closed because maximum capacity has been reached.',
            },
          }),
          { status: 409, headers: { 'Content-Type': 'application/json' } }
        )
      );

    render(<App />);
    await user.type(await screen.findByLabelText(/Full Name/i), 'Aarav Sharma');
    await user.type(screen.getByLabelText(/Email Address/i), 'aarav@example.com');
    await user.click(screen.getByRole('button', { name: /Review Registration/i }));
    await user.click(screen.getByRole('button', { name: /Confirm & Submit Registration/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/Event capacity reached/i);
  });

  it('10. handles backend connection failure and supports retry', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockRejectedValueOnce(new TypeError('Failed to fetch'));

    render(<App />);
    await user.type(await screen.findByLabelText(/Full Name/i), 'Aarav Sharma');
    await user.type(screen.getByLabelText(/Email Address/i), 'aarav@example.com');
    await user.click(screen.getByRole('button', { name: /Review Registration/i }));
    await user.click(screen.getByRole('button', { name: /Confirm & Submit Registration/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/Unable to reach the registration server/i);
    expect(screen.getByRole('button', { name: /Try Again/i })).toBeInTheDocument();
  });

  it('11. prevents duplicate submissions on repeated rapid clicks', async () => {
    const user = userEvent.setup();
    let resolvePost;
    const postPromise = new Promise((resolve) => {
      resolvePost = resolve;
    });

    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(mockEventInfoSuccess())
      .mockReturnValueOnce(postPromise);

    render(<App />);
    await user.type(await screen.findByLabelText(/Full Name/i), 'Aarav Sharma');
    await user.type(screen.getByLabelText(/Email Address/i), 'aarav@example.com');
    await user.click(screen.getByRole('button', { name: /Review Registration/i }));

    const submitBtn = screen.getByRole('button', { name: /Confirm & Submit Registration/i });
    await user.click(submitBtn);
    await user.click(submitBtn);
    await user.click(submitBtn);

    expect(fetchMock).toHaveBeenCalledTimes(2); // 1 GET event-info + 1 POST registrations
    expect(submitBtn).toBeDisabled();

    resolvePost(
      new Response(
        JSON.stringify({
          success: true,
          data: {
            registration_code: 'REG-999111',
            event_id: 1,
            event_title: 'AI & Prompt Engineering Symposium 2026',
            full_name: 'Aarav Sharma',
            email: 'aarav@example.com',
            registration_status: 'CONFIRMED',
            special_request_recorded: false,
            acknowledgement_status: 'RECORDED',
          },
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } }
      )
    );

    await waitFor(() => {
      expect(screen.getByText('REG-999111')).toBeInTheDocument();
    });
  });

  it('explicitly labels DEMO MODE mock adapter responses as simulated and non-persisted', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new TypeError('Failed to fetch'));

    render(<App />);
    const modeSelect = await screen.findByLabelText(/API Mode/i);
    await user.selectOptions(modeSelect, 'DEMO_SUCCESS');

    await user.type(screen.getByLabelText(/Full Name/i), 'Aarav Sharma');
    await user.type(screen.getByLabelText(/Email Address/i), 'aarav@example.com');
    await user.click(screen.getByRole('button', { name: /Review Registration/i }));
    await user.click(screen.getByRole('button', { name: /Submit Registration \(Demo Mode\)/i }));

    expect(await screen.findByText(/DEMO MODE — Simulated Preview Only/i)).toBeInTheDocument();
    expect(screen.getByText('DEMO-PREVIEW-001')).toBeInTheDocument();
  });
});
