/**
 * Clearly labelled sample event metadata used ONLY when the Phase 3
 * Flask backend (`GET /api/event-info`) is not yet running.
 * Replace or serve dynamically from MySQL `events` table in Phase 3.
 */
export const SAMPLE_EVENT_INFO = {
  id: 1,
  event_code: 'SAMPLE-SYMP-2026',
  title: 'AI & Prompt Engineering Symposium 2026 (Sample Event)',
  description:
    'Sample academic event preview for the Case Study No. 167 registration interface. Live event details, capacity counts, and FAQs will load automatically once the Flask API is connected.',
  start_time: '2026-12-20T09:30:00+05:30',
  end_time: '2026-12-20T17:00:00+05:30',
  timezone: 'Asia/Kolkata',
  venue_name: 'Sample Venue — Main Engineering Auditorium, Block C',
  status: 'OPEN',
  max_capacity: 200,
  seats_remaining: null,
  is_sample_data: true,
};
