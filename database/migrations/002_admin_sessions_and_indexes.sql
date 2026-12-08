-- Migration 002: Admin sessions for HttpOnly cookie + CSRF + server-side logout revocation,
-- plus search/date indexes on attendees.
-- Safe and idempotent: preserves all existing tables and records.

CREATE TABLE IF NOT EXISTS admin_sessions (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    admin_user_id BIGINT UNSIGNED NOT NULL,
    token_hash CHAR(64) NOT NULL,
    csrf_token VARCHAR(128) NOT NULL,
    expires_at DATETIME NOT NULL,
    revoked_at DATETIME NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_admin_sessions_token_hash (token_hash),
    INDEX idx_admin_sessions_user_active (admin_user_id, revoked_at, expires_at),
    CONSTRAINT fk_admin_sessions_user FOREIGN KEY (admin_user_id) REFERENCES admin_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Add attendees search/filter indexes if not already present (MySQL 8 safe conditional procedure)
DROP PROCEDURE IF EXISTS add_attendees_phase4_indexes;
DELIMITER $$
CREATE PROCEDURE add_attendees_phase4_indexes()
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.statistics
        WHERE table_schema = DATABASE() AND table_name = 'attendees' AND index_name = 'idx_attendees_norm_email'
    ) THEN
        CREATE INDEX idx_attendees_norm_email ON attendees (normalized_email);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.statistics
        WHERE table_schema = DATABASE() AND table_name = 'attendees' AND index_name = 'idx_attendees_reg_at'
    ) THEN
        CREATE INDEX idx_attendees_reg_at ON attendees (registered_at);
    END IF;
END$$
DELIMITER ;
CALL add_attendees_phase4_indexes();
DROP PROCEDURE IF EXISTS add_attendees_phase4_indexes;
