USE finance_db;

DROP TABLE IF EXISTS finance_audit_log;
DROP TABLE IF EXISTS tuition_records;

CREATE TABLE tuition_records (
    tuition_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id VARCHAR(20) NOT NULL,
    semester VARCHAR(20) NOT NULL,
    tuition_fee DECIMAL(12,2) NOT NULL,
    paid_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    payment_status ENUM('UNPAID', 'PARTIAL', 'PAID') NOT NULL,
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_student_semester (student_id, semester)
);

CREATE TABLE finance_audit_log (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id VARCHAR(20) NOT NULL,
    semester VARCHAR(20) NOT NULL,
    old_fee DECIMAL(12,2) NOT NULL,
    new_fee DECIMAL(12,2) NOT NULL,
    old_status ENUM('UNPAID', 'PARTIAL', 'PAID') NOT NULL,
    new_status ENUM('UNPAID', 'PARTIAL', 'PAID') NOT NULL,
    changed_at DATETIME(6) NOT NULL,
    note VARCHAR(255)
);
