-- SecureCheck Database Schema
-- Creates the 'securecheck' database and 'daily_strength_stats' table.
-- Privacy design: stores ONLY daily aggregated counts per strength category.
-- No passwords, password hashes, or individual check records are ever stored.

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
