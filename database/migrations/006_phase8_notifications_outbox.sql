-- Migration 006: Phase 8 Notification Outbox, Delivery Tracking, Retries, and Idempotency.
-- Safe and idempotent: preserves all existing tables and records.

DROP PROCEDURE IF EXISTS migrate_phase8_notifications;
DELIMITER $$
CREATE PROCEDURE migrate_phase8_notifications()
BEGIN
    ALTER TABLE notification_logs
        MODIFY COLUMN notification_type ENUM(
            'REGISTRATION_ACK',
            'SPECIAL_REQUEST_RECEIVED',
            'SPECIAL_REQUEST_UPDATED',
            'ESCALATION_ALERT',
            'STAFF_REQUEST_ALERT',
            'REQUEST_ASSIGNED',
            'REQUEST_STATUS_UPDATE',
            'ESCALATION_CREATED'
        ) NOT NULL,
        MODIFY COLUMN channel ENUM('EMAIL', 'IN_APP', 'LOG_ONLY') NOT NULL DEFAULT 'EMAIL',
        MODIFY COLUMN delivery_status ENUM(
            'pending',
            'processing',
            'sent',
            'failed',
            'retry_scheduled',
            'cancelled'
        ) NOT NULL DEFAULT 'pending';

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = 'notification_logs' AND column_name = 'notification_reference'
    ) THEN
        ALTER TABLE notification_logs
            ADD COLUMN notification_reference VARCHAR(32) NULL AFTER id,
            ADD COLUMN request_id BIGINT UNSIGNED NULL AFTER attendee_id,
            ADD COLUMN escalation_id BIGINT UNSIGNED NULL AFTER request_id,
            ADD COLUMN template_name VARCHAR(120) NULL AFTER subject,
            ADD COLUMN payload_summary JSON NULL AFTER template_name,
            ADD COLUMN provider_name VARCHAR(40) NULL AFTER delivery_status,
            ADD COLUMN provider_message_id VARCHAR(255) NULL AFTER provider_name,
            ADD COLUMN idempotency_key VARCHAR(128) NULL AFTER provider_message_id,
            ADD COLUMN retry_count INT UNSIGNED NOT NULL DEFAULT 0 AFTER idempotency_key,
            ADD COLUMN max_retries INT UNSIGNED NOT NULL DEFAULT 3 AFTER retry_count,
            ADD COLUMN next_retry_at TIMESTAMP NULL AFTER max_retries,
            ADD COLUMN last_error_code VARCHAR(64) NULL AFTER error_message,
            ADD COLUMN last_attempt_at TIMESTAMP NULL AFTER sent_at,
            ADD COLUMN updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER created_at,
            ADD UNIQUE KEY uq_notif_reference (notification_reference),
            ADD UNIQUE KEY uq_notif_idempotency (idempotency_key),
            ADD INDEX idx_notif_status_retry (delivery_status, next_retry_at),
            ADD INDEX idx_notif_request (request_id),
            ADD INDEX idx_notif_escalation (escalation_id),
            ADD CONSTRAINT fk_notif_request FOREIGN KEY (request_id) REFERENCES special_requests(id) ON DELETE SET NULL,
            ADD CONSTRAINT fk_notif_escalation FOREIGN KEY (escalation_id) REFERENCES escalations(id) ON DELETE SET NULL;
    END IF;
END$$
DELIMITER ;
CALL migrate_phase8_notifications();
DROP PROCEDURE IF EXISTS migrate_phase8_notifications;

CREATE TABLE IF NOT EXISTS notification_attempts (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    notification_id BIGINT UNSIGNED NOT NULL,
    attempt_number INT UNSIGNED NOT NULL,
    provider_name VARCHAR(40) NOT NULL,
    attempt_status ENUM('sent', 'failed', 'retry_scheduled') NOT NULL,
    provider_message_id VARCHAR(255) NULL,
    error_code VARCHAR(64) NULL,
    error_message VARCHAR(500) NULL,
    attempted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_na_notification (notification_id, attempt_number),
    CONSTRAINT fk_na_notification FOREIGN KEY (notification_id) REFERENCES notification_logs(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
