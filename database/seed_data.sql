-- Phase 3 Idempotent Seed Data
-- Inserts default academic event only if not already present (preserves existing data & counts).

INSERT IGNORE INTO events (
    id,
    event_code,
    title,
    description,
    start_time,
    end_time,
    timezone,
    venue_name,
    registration_deadline,
    max_capacity,
    confirmed_count,
    status
) VALUES (
    1,
    'AI-SYMP-2026',
    'AI & Prompt Engineering Symposium 2026',
    'Annual academic symposium covering applied LLMs, prompt architecture, and responsible AI engineering.',
    '2026-12-20 09:30:00',
    '2026-12-20 17:00:00',
    'Asia/Kolkata',
    'Main Engineering Auditorium, Block C',
    '2026-12-19 23:59:59',
    200,
    0,
    'OPEN'
);

-- Approved sample FAQ entries for Event 1 (inserted idempotently without overwriting edits)
INSERT IGNORE INTO faq_entries (
    id, event_id, category, question, answer, keywords, is_approved, is_active, display_order
) VALUES
(
    1,
    1,
    'Event Date & Timing',
    'What is the event date and timing?',
    'The AI & Prompt Engineering Symposium 2026 takes place on Sunday, 20 December 2026 from 9:30 AM to 5:00 PM (Asia/Kolkata). Check-in opens at 8:45 AM.',
    'date,time,timing,schedule,start,end,hours,when',
    TRUE,
    TRUE,
    1
),
(
    2,
    1,
    'Venue & Location',
    'Where is the event venue located?',
    'The symposium will be held at Main Engineering Auditorium, Block C. Step-free elevator access is available via the North Lobby entrance.',
    'venue,location,where,address,auditorium,block,elevator,accessibility',
    TRUE,
    TRUE,
    2
),
(
    3,
    1,
    'Registration & Fees',
    'How do I register and is there any registration fee?',
    'You can register directly through the online Event Registration form on this page using your full name and email address. Registration is open while seats remain available, and each email address can register once per event.',
    'register,registration,fee,cost,ticket,duplicate,seat,capacity',
    TRUE,
    TRUE,
    3
),
(
    4,
    1,
    'Certificates',
    'Will participants receive certificates?',
    'Yes. Verified attendees who check in and attend the symposium will receive digital participation certificates sent after the event.',
    'certificate,certificates,participation,proof,attendance',
    TRUE,
    TRUE,
    4
),
(
    5,
    1,
    'Entry Requirements',
    'What are the entry requirements on event day?',
    'Registered attendees should bring their confirmation registration code (REG-...) and a valid college or photo ID card for check-in at the venue desk.',
    'entry,id,requirements,bring,checkin,badge,code',
    TRUE,
    TRUE,
    5
);
