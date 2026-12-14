-- SecureCheck Database Schema
-- Creates the 'securecheck' database, 'daily_strength_stats', and 'checked_passwords' tables.
-- Security design: passwords are always stored as salted cryptographic hashes, never plaintext.

CREATE DATABASE IF NOT EXISTS securecheck
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE securecheck;

CREATE TABLE IF NOT EXISTS daily_strength_stats (
    stat_date DATE NOT NULL,
    weak_count INT NOT NULL DEFAULT 0,
    medium_count INT NOT NULL DEFAULT 0,
    strong_count INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (stat_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS checked_passwords (
    id BIGINT NOT NULL AUTO_INCREMENT,
    password_hash VARCHAR(255) NOT NULL,
    category VARCHAR(16) NOT NULL,
    checked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_checked_passwords_category (category),
    INDEX idx_checked_passwords_checked_at (checked_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
