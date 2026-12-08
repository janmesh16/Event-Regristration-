import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

function mockEventInfoWithFaqs() {
  return new Response(
    JSON.stringify({
      success: true,
      data: {
        event: {
          id: 1,
          event_code: 'AI-SYMP-2026',
          title: 'AI & Prompt Engineering Symposium 2026',
          description: 'Annual academic symposium.',
          start_time: '2026-12-20T09:30:00Z',
          end_time: '2026-12-20T17:00:00Z',
          timezone: 'Asia/Kolkata',
          venue_name: 'Main Engineering Auditorium',
          status: 'OPEN',
          max_capacity: 200,
          seats_remaining: 150,
        },
        faqs: [
          {
            id: 4,
            category: 'Certificates',
            question: 'Will participants receive certificates?',
            answer: 'Yes, digital certificates are provided.',
          },
        ],
      },
    }),
    { status: 200, headers: { 'Content-Type': 'application/json' } }
  );
}

describe('ChatAssistant', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/');
  });

  it('opens chatbot, displays approved starter questions, loading state, grounded answer, unanswered state, and reset', async () => {
    const user = userEvent.setup();
    let resolvePending;
    const pendingPromise = new Promise((resolve) => {
      resolvePending = resolve;
    });

    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(mockEventInfoWithFaqs())
      .mockReturnValueOnce(pendingPromise)
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: {
              answer: 'I could not find approved information on this topic.',
              answer_status: 'unanswered',
              requires_escalation: true,
              sources: [],
              session_id: 'sess_test_1',
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: false,
            error: {
              code: 'AI_SERVICE_UNAVAILABLE',
              message: 'The AI FAQ assistant is not configured yet.',
            },
          }),
          { status: 503, headers: { 'Content-Type': 'application/json' } }
        )
      );

    render(<App />);

    await user.click(await screen.findByRole('button', { name: /Open FAQ Assistant/i }));
    expect(screen.getByRole('heading', { name: /Event FAQ Assistant/i })).toBeInTheDocument();

    const starterBtn = screen.getByRole('button', {
      name: 'Will participants receive certificates?',
    });
    await user.click(starterBtn);

    // Loading indicator visible while pending
    expect(screen.getByText(/Searching approved event FAQs/i)).toBeInTheDocument();

    resolvePending(
      new Response(
        JSON.stringify({
          success: true,
          data: {
            answer: 'Yes. Digital certificates will be provided to checked-in attendees.',
            answer_status: 'answered',
            requires_escalation: false,
            sources: [{ faq_id: 4, topic: 'Certificates' }],
            session_id: 'sess_test_1',
          },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    );

    expect(
      await screen.findByText(/Digital certificates will be provided/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/Source: Certificates/i)).toBeInTheDocument();

    // Unanswered question shows escalation indicator
    const input = screen.getByLabelText(/Ask a question about the event/i);
    await user.type(input, 'Is overnight camping allowed?');
    await user.click(screen.getByRole('button', { name: 'Send' }));

    expect(
      await screen.findByText(/Coordinator clarification needed/i)
    ).toBeInTheDocument();

    // Provider error displays alert banner
    await user.type(input, 'Another question');
    await user.click(screen.getByRole('button', { name: 'Send' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/not configured yet/i);

    // Reset conversation clears chat turns back to welcome state
    await user.click(screen.getByRole('button', { name: /New Chat/i }));
    await waitFor(() => {
      expect(screen.queryByText(/Is overnight camping allowed\?/i)).not.toBeInTheDocument();
    });
  });
});
