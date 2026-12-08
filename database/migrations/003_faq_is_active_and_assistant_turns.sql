-- Migration 003: Add `is_active` flag to `faq_entries` for organizer activation/deactivation,
-- add composite retrieval index, and create `assistant_turns` for bounded session context.
-- Safe and idempotent: preserves all existing tables and records.

DROP PROCEDURE IF EXISTS add_faq_phase5_columns;
DELIMITER $$
CREATE PROCEDURE add_faq_phase5_columns()
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = 'faq_entries' AND column_name = 'is_active'
    ) THEN
        ALTER TABLE faq_entries
            ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE AFTER is_approved;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.statistics
        WHERE table_schema = DATABASE() AND table_name = 'faq_entries' AND index_name = 'idx_faq_event_approved_active'
    ) THEN
        CREATE INDEX idx_faq_event_approved_active
            ON faq_entries (event_id, is_approved, is_active, display_order);
    END IF;
END$$
DELIMITER ;
CALL add_faq_phase5_columns();
DROP PROCEDURE IF EXISTS add_faq_phase5_columns;

CREATE TABLE IF NOT EXISTS assistant_turns (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    event_id BIGINT UNSIGNED NOT NULL,
    session_token_hash CHAR(64) NOT NULL,
    role ENUM('user', 'assistant') NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_assistant_turns_lookup (event_id, session_token_hash, created_at),
    CONSTRAINT fk_assistant_turns_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
