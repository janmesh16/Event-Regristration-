-- Phase 3 MySQL 8.x Relational Schema (InnoDB)
-- Authoritative specification: docs/database_schema.md
-- Safe & idempotent: does not drop tables or overwrite existing records.

CREATE TABLE IF NOT EXISTS events (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    event_code VARCHAR(50) NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    start_time DATETIME NOT NULL,
    end_time DATETIME NOT NULL,
    timezone VARCHAR(64) NOT NULL DEFAULT 'UTC',
    venue_name VARCHAR(255) NOT NULL,
    registration_deadline DATETIME NULL,
    max_capacity INT UNSIGNED NOT NULL,
    confirmed_count INT UNSIGNED NOT NULL DEFAULT 0,
    status ENUM('DRAFT', 'OPEN', 'FULL', 'CLOSED', 'CANCELLED') NOT NULL DEFAULT 'DRAFT',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_events_code (event_code),
    INDEX idx_events_status_start (status, start_time),
    CONSTRAINT chk_events_time_order CHECK (end_time > start_time),
    CONSTRAINT chk_events_max_capacity CHECK (max_capacity > 0),
    CONSTRAINT chk_events_confirmed_bounds CHECK (confirmed_count <= max_capacity)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS admin_users (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    username VARCHAR(64) NOT NULL,
    email VARCHAR(255) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('COORDINATOR', 'SUPER_ADMIN', 'EVENT_STAFF') NOT NULL DEFAULT 'COORDINATOR',
    assigned_event_id BIGINT UNSIGNED NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_admin_username (username),
    UNIQUE KEY uq_admin_email (email),
    INDEX idx_admin_role_active (role, is_active),
    CONSTRAINT fk_admin_assigned_event FOREIGN KEY (assigned_event_id) REFERENCES events(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS attendees (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    event_id BIGINT UNSIGNED NOT NULL,
    registration_code VARCHAR(32) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    normalized_email VARCHAR(255) NOT NULL,
    phone VARCHAR(30) NULL,
    organization VARCHAR(150) NULL,
    ticket_type ENUM('GENERAL', 'STUDENT', 'SPEAKER') NOT NULL DEFAULT 'GENERAL',
    registration_status ENUM('CONFIRMED', 'CANCELLED') NOT NULL DEFAULT 'CONFIRMED',
    notes_submitted TEXT NULL,
    registered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_attendees_reg_code (registration_code),
    UNIQUE KEY uq_attendees_event_email (event_id, normalized_email),
    INDEX idx_attendees_event_status (event_id, registration_status, registered_at),
    INDEX idx_attendees_name (full_name),
    INDEX idx_attendees_norm_email (normalized_email),
    INDEX idx_attendees_reg_at (registered_at),
    CONSTRAINT fk_attendees_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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

CREATE TABLE IF NOT EXISTS faq_entries (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    event_id BIGINT UNSIGNED NOT NULL,
    category VARCHAR(80) NOT NULL,
    question VARCHAR(500) NOT NULL,
    answer TEXT NOT NULL,
    keywords VARCHAR(255) NULL,
    is_approved BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    approved_by BIGINT UNSIGNED NULL,
    display_order INT UNSIGNED NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_faq_event_approved (event_id, is_approved, category),
    INDEX idx_faq_event_approved_active (event_id, is_approved, is_active, display_order),
    CONSTRAINT fk_faq_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
    CONSTRAINT fk_faq_approved_by FOREIGN KEY (approved_by) REFERENCES admin_users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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

CREATE TABLE IF NOT EXISTS special_requests (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    request_reference VARCHAR(32) NULL,
    event_id BIGINT UNSIGNED NOT NULL,
    attendee_id BIGINT UNSIGNED NULL,
    requester_email VARCHAR(255) NULL,
    request_type ENUM('ACCESSIBILITY', 'MOBILITY', 'VISUAL_HEARING', 'DIETARY', 'SEATING', 'LANGUAGE', 'MEDICAL', 'OTHER') NOT NULL,
    requirement_category VARCHAR(64) NULL,
    description TEXT NOT NULL,
    original_request_text TEXT NULL,
    source_channel ENUM('REGISTRATION_FORM', 'AI_CHAT', 'ADMIN_ENTRY') NOT NULL,
    source_reference VARCHAR(128) NULL,
    ai_confidence DECIMAL(4,3) NULL,
    priority ENUM('LOW', 'MEDIUM', 'HIGH', 'URGENT') NOT NULL DEFAULT 'MEDIUM',
    status ENUM(
        'PENDING', 'IN_REVIEW', 'PENDING_REVIEW', 'UNASSIGNED',
        'ASSIGNED', 'IN_PROGRESS', 'AWAITING_ATTENDEE',
        'RESOLVED', 'CLOSED', 'APPROVED', 'REJECTED', 'FULFILLED'
    ) NOT NULL DEFAULT 'UNASSIGNED',
    coordinator_notes TEXT NULL,
    assigned_staff_id BIGINT UNSIGNED NULL,
    analysis_id BIGINT UNSIGNED NULL,
    idempotency_key VARCHAR(128) NULL,
    reviewed_by BIGINT UNSIGNED NULL,
    reviewed_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_sr_reference (request_reference),
    UNIQUE KEY uq_sr_idempotency (idempotency_key),
    INDEX idx_sr_event_status_priority (event_id, status, priority),
    INDEX idx_sr_attendee (attendee_id),
    INDEX idx_sr_type (request_type),
    INDEX idx_sr_assigned (assigned_staff_id, status),
    CONSTRAINT fk_sr_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE RESTRICT,
    CONSTRAINT fk_sr_attendee FOREIGN KEY (attendee_id) REFERENCES attendees(id) ON DELETE SET NULL,
    CONSTRAINT fk_sr_reviewed_by FOREIGN KEY (reviewed_by) REFERENCES admin_users(id) ON DELETE SET NULL,
    CONSTRAINT fk_sr_assigned_staff FOREIGN KEY (assigned_staff_id) REFERENCES admin_users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS escalations (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    escalation_reference VARCHAR(32) NULL,
    event_id BIGINT UNSIGNED NOT NULL,
    attendee_id BIGINT UNSIGNED NULL,
    session_id VARCHAR(64) NOT NULL,
    requester_email VARCHAR(255) NULL,
    user_question TEXT NOT NULL,
    question_category VARCHAR(80) NOT NULL,
    escalation_reason VARCHAR(255) NOT NULL,
    ai_confidence DECIMAL(4,3) NULL,
    status ENUM(
        'OPEN', 'UNANSWERED', 'PENDING_ASSIGNMENT', 'ASSIGNED',
        'IN_PROGRESS', 'AWAITING_CLARIFICATION', 'ANSWERED',
        'RESOLVED', 'CLOSED', 'DISMISSED'
    ) NOT NULL DEFAULT 'PENDING_ASSIGNMENT',
    resolution_notes TEXT NULL,
    assigned_to BIGINT UNSIGNED NULL,
    idempotency_key VARCHAR(128) NULL,
    resolved_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_esc_reference (escalation_reference),
    UNIQUE KEY uq_esc_idempotency (idempotency_key),
    INDEX idx_esc_event_status (event_id, status, created_at),
    INDEX idx_esc_session (session_id),
    INDEX idx_esc_assigned (assigned_to, status),
    CONSTRAINT fk_esc_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE RESTRICT,
    CONSTRAINT fk_esc_attendee FOREIGN KEY (attendee_id) REFERENCES attendees(id) ON DELETE SET NULL,
    CONSTRAINT fk_esc_assigned_to FOREIGN KEY (assigned_to) REFERENCES admin_users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS notification_logs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    notification_reference VARCHAR(32) NULL,
    event_id BIGINT UNSIGNED NOT NULL,
    attendee_id BIGINT UNSIGNED NULL,
    request_id BIGINT UNSIGNED NULL,
    escalation_id BIGINT UNSIGNED NULL,
    recipient_email VARCHAR(255) NOT NULL,
    notification_type ENUM(
        'REGISTRATION_ACK',
        'SPECIAL_REQUEST_RECEIVED',
        'SPECIAL_REQUEST_UPDATED',
        'ESCALATION_ALERT',
        'STAFF_REQUEST_ALERT',
        'REQUEST_ASSIGNED',
        'REQUEST_STATUS_UPDATE',
        'ESCALATION_CREATED'
    ) NOT NULL,
    channel ENUM('EMAIL', 'IN_APP', 'LOG_ONLY') NOT NULL DEFAULT 'EMAIL',
    subject VARCHAR(255) NOT NULL,
    template_name VARCHAR(120) NULL,
    payload_summary JSON NULL,
    delivery_status ENUM('pending', 'processing', 'sent', 'failed', 'retry_scheduled', 'cancelled') NOT NULL DEFAULT 'pending',
    provider_name VARCHAR(40) NULL,
    provider_message_id VARCHAR(255) NULL,
    idempotency_key VARCHAR(128) NULL,
    retry_count INT UNSIGNED NOT NULL DEFAULT 0,
    max_retries INT UNSIGNED NOT NULL DEFAULT 3,
    next_retry_at TIMESTAMP NULL,
    error_message VARCHAR(500) NULL,
    last_error_code VARCHAR(64) NULL,
    sent_at TIMESTAMP NULL,
    last_attempt_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_notif_reference (notification_reference),
    UNIQUE KEY uq_notif_idempotency (idempotency_key),
    INDEX idx_notif_event_type (event_id, notification_type, delivery_status),
    INDEX idx_notif_status_retry (delivery_status, next_retry_at),
    INDEX idx_notif_attendee (attendee_id),
    INDEX idx_notif_request (request_id),
    INDEX idx_notif_escalation (escalation_id),
    CONSTRAINT fk_notif_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE RESTRICT,
    CONSTRAINT fk_notif_attendee FOREIGN KEY (attendee_id) REFERENCES attendees(id) ON DELETE SET NULL,
    CONSTRAINT fk_notif_request FOREIGN KEY (request_id) REFERENCES special_requests(id) ON DELETE SET NULL,
    CONSTRAINT fk_notif_escalation FOREIGN KEY (escalation_id) REFERENCES escalations(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
