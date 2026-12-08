-- Migration 004: Add `requirement_analyses` table to store validated AI requirement extraction
-- and question classification outputs for Phase 7 routing without duplicating attendee PII
-- or prematurely creating staff notifications/escalations.
-- Safe and idempotent: preserves all existing tables and records.

CREATE TABLE IF NOT EXISTS requirement_analyses (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    event_id BIGINT UNSIGNED NOT NULL,
    attendee_id BIGINT UNSIGNED NULL,
    source_type ENUM('REGISTRATION_FORM', 'AI_CHAT') NOT NULL,
    source_reference VARCHAR(128) NULL,
    raw_text TEXT NOT NULL,
    primary_intent VARCHAR(64) NOT NULL,
    secondary_intents JSON NULL,
    classification_status VARCHAR(32) NOT NULL DEFAULT 'COMPLETED',
    extracted_requirements JSON NULL,
    clarification_needed BOOLEAN NOT NULL DEFAULT FALSE,
    human_review_recommended BOOLEAN NOT NULL DEFAULT FALSE,
    analysis_status ENUM('PENDING', 'COMPLETED', 'FAILED') NOT NULL DEFAULT 'PENDING',
    error_code VARCHAR(64) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_ra_event_status (event_id, analysis_status, created_at),
    INDEX idx_ra_attendee (attendee_id),
    INDEX idx_ra_source (source_type, source_reference),
    CONSTRAINT fk_ra_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
    CONSTRAINT fk_ra_attendee FOREIGN KEY (attendee_id) REFERENCES attendees(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
