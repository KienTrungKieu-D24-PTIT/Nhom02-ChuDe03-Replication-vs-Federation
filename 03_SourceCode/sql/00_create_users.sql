CREATE DATABASE IF NOT EXISTS academic_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS finance_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS reporting_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'academic_user'@'localhost' IDENTIFIED BY 'change_me_academic';
CREATE USER IF NOT EXISTS 'academic_user'@'127.0.0.1' IDENTIFIED BY 'change_me_academic';
CREATE USER IF NOT EXISTS 'finance_user'@'localhost' IDENTIFIED BY 'change_me_finance';
CREATE USER IF NOT EXISTS 'finance_user'@'127.0.0.1' IDENTIFIED BY 'change_me_finance';
CREATE USER IF NOT EXISTS 'reporting_user'@'localhost' IDENTIFIED BY 'change_me_reporting';
CREATE USER IF NOT EXISTS 'reporting_user'@'127.0.0.1' IDENTIFIED BY 'change_me_reporting';

GRANT SELECT, INSERT, UPDATE, DELETE ON academic_db.* TO 'academic_user'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON academic_db.* TO 'academic_user'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON finance_db.* TO 'finance_user'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON finance_db.* TO 'finance_user'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE ON reporting_db.* TO 'reporting_user'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON reporting_db.* TO 'reporting_user'@'127.0.0.1';

FLUSH PRIVILEGES;
