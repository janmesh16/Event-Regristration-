-- Migration 005: Phase 7 Special Request Routing, Staff Assignment, Escalations,
-- Audit History, Internal Notes, and Internal Staff Alerts.
-- Safe and idempotent: preserves all existing tables and records.

-- 1. Extend admin_users role enum and add optional event scope restriction
DROP PROCEDURE IF EXISTS migrate_phase7_columns;
DELIMITER $$
CREATE PROCEDURE migrate_phase7_columns()
BEGIN
    ALTER TABLE admin_users
        MODIFY COLUMN role ENUM('COORDINATOR', 'SUPER_ADMIN', 'EVENT_STAFF') NOT NULL DEFAULT 'COORDINATOR';

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = 'admin_users' AND column_name = 'assigned_event_id'
    ) THEN
        ALTER TABLE admin_users
            ADD COLUMN assigned_event_id BIGINT UNSIGNED NULL AFTER role,
            ADD CONSTRAINT fk_admin_assigned_event FOREIGN KEY (assigned_event_id) REFERENCES events(id) ON DELETE SET NULL;
    END IF;

    -- 2. Extend special_requests for Phase 7 routing, idempotency, assignment, and lifecycle
    ALTER TABLE special_requests
        MODIFY COLUMN status ENUM(
            'PENDING', 'IN_REVIEW', 'PENDING_REVIEW', 'UNASSIGNED',
            'ASSIGNED', 'IN_PROGRESS', 'AWAITING_ATTENDEE',
            'RESOLVED', 'CLOSED', 'APPROVED', 'REJECTED', 'FULFILLED'
        ) NOT NULL DEFAULT 'UNASSIGNED';

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = 'special_requests' AND column_name = 'request_reference'
    ) THEN
        ALTER TABLE special_requests
            ADD COLUMN request_reference VARCHAR(32) NULL AFTER id,
            ADD COLUMN source_reference VARCHAR(128) NULL AFTER source_channel,
            ADD COLUMN requirement_category VARCHAR(64) NULL AFTER request_type,
            ADD COLUMN original_request_text TEXT NULL AFTER description,
            ADD COLUMN assigned_staff_id BIGINT UNSIGNED NULL AFTER coordinator_notes,
            ADD COLUMN analysis_id BIGINT UNSIGNED NULL AFTER assigned_staff_id,
            ADD COLUMN idempotency_key VARCHAR(128) NULL AFTER analysis_id,
            ADD UNIQUE KEY uq_sr_reference (request_reference),
            ADD UNIQUE KEY uq_sr_idempotency (idempotency_key),
            ADD INDEX idx_sr_assigned (assigned_staff_id, status),
            ADD CONSTRAINT fk_sr_assigned_staff FOREIGN KEY (assigned_staff_id) REFERENCES admin_users(id) ON DELETE SET NULL,
            ADD CONSTRAINT fk_sr_analysis FOREIGN KEY (analysis_id) REFERENCES requirement_analyses(id) ON DELETE SET NULL;
    END IF;

    -- 3. Extend escalations for Phase 7 reference, idempotency, and lifecycle
    ALTER TABLE escalations
        MODIFY COLUMN status ENUM(
            'OPEN', 'UNANSWERED', 'PENDING_ASSIGNMENT', 'ASSIGNED',
            'IN_PROGRESS', 'AWAITING_CLARIFICATION', 'ANSWERED',
            'RESOLVED', 'CLOSED', 'DISMISSED'
        ) NOT NULL DEFAULT 'PENDING_ASSIGNMENT';

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = 'escalations' AND column_name = 'escalation_reference'
    ) THEN
        ALTER TABLE escalations
            ADD COLUMN escalation_reference VARCHAR(32) NULL AFTER id,
            ADD COLUMN idempotency_key VARCHAR(128) NULL AFTER assigned_to,
            ADD UNIQUE KEY uq_esc_reference (escalation_reference),
            ADD UNIQUE KEY uq_esc_idempotency (idempotency_key),
            ADD INDEX idx_esc_assigned (assigned_to, status);
    END IF;
END$$
DELIMITER ;
CALL migrate_phase7_columns();
DROP PROCEDURE IF EXISTS migrate_phase7_columns;

-- 4. Request & Escalation Activity Audit History
CREATE TABLE IF NOT EXISTS request_activity_history (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    entity_type ENUM('SPECIAL_REQUEST', 'ESCALATION') NOT NULL,
    entity_id BIGINT UNSIGNED NOT NULL,
    actor_admin_id BIGINT UNSIGNED NULL,
    action VARCHAR(64) NOT NULL,
    previous_value VARCHAR(255) NULL,
    new_value VARCHAR(255) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_rah_entity (entity_type, entity_id, created_at),
    CONSTRAINT fk_rah_actor FOREIGN KEY (actor_admin_id) REFERENCES admin_users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Internal Staff Notes (never exposed to public attendees)
CREATE TABLE IF NOT EXISTS staff_internal_notes (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    entity_type ENUM('SPECIAL_REQUEST', 'ESCALATION') NOT NULL,
    entity_id BIGINT UNSIGNED NOT NULL,
    author_admin_id BIGINT UNSIGNED NOT NULL,
    note_text TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_sin_entity (entity_type, entity_id, created_at),
    CONSTRAINT fk_sin_author FOREIGN KEY (author_admin_id) REFERENCES admin_users(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Internal Database-Backed Staff Alerts (no external email/SMS in Phase 7)
CREATE TABLE IF NOT EXISTS staff_internal_alerts (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    event_id BIGINT UNSIGNED NOT NULL,
    entity_type ENUM('SPECIAL_REQUEST', 'ESCALATION') NOT NULL,
    entity_id BIGINT UNSIGNED NOT NULL,
    target_role VARCHAR(32) NOT NULL,
    target_admin_id BIGINT UNSIGNED NULL,
    title VARCHAR(255) NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    idempotency_key VARCHAR(128) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_sia_idempotency (idempotency_key),
    INDEX idx_sia_event_read (event_id, is_read, created_at),
    CONSTRAINT fk_sia_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
    CONSTRAINT fk_sia_target_admin FOREIGN KEY (target_admin_id) REFERENCES admin_users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
