-- Migration 001: Safe idempotent creation of core registration tables
-- Preserves existing records and never drops existing tables.
-- Run against target MySQL database after schema selection (`USE <db_name>;`).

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
    CONSTRAINT fk_attendees_event FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
