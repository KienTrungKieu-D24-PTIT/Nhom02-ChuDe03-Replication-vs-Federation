CREATE DATABASE IF NOT EXISTS reporting_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE reporting_db;

DROP TABLE IF EXISTS sync_history;
DROP TABLE IF EXISTS rep_finance_tuition;
DROP TABLE IF EXISTS rep_academic_students;

CREATE TABLE rep_academic_students (
    student_id VARCHAR(20) PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    class_code VARCHAR(20) NOT NULL,
    major VARCHAR(100) NOT NULL,
    academic_status VARCHAR(20) NOT NULL,
    gpa DECIMAL(3,2) NOT NULL,
    source_updated_at DATETIME(6) NULL,
    replicated_at DATETIME(6) NOT NULL
);

CREATE TABLE rep_finance_tuition (
    student_id VARCHAR(20) NOT NULL,
    semester VARCHAR(20) NOT NULL,
    tuition_fee DECIMAL(12,2) NOT NULL,
    paid_amount DECIMAL(12,2) NOT NULL,
    payment_status VARCHAR(20) NOT NULL,
    source_updated_at DATETIME(6) NULL,
    replicated_at DATETIME(6) NOT NULL,
    PRIMARY KEY (student_id, semester)
);

CREATE TABLE sync_history (
    sync_id INT AUTO_INCREMENT PRIMARY KEY,
    sync_mode ENUM('AUTO_SCHEDULED', 'MANUAL_TRIGGER') NOT NULL,
    started_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NULL,
    rows_academic INT DEFAULT 0,
    rows_finance INT DEFAULT 0,
    status ENUM('RUNNING', 'SUCCESS', 'FAILED') NOT NULL,
    error_message TEXT NULL
);
