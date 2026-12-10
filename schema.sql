-- Blood Bank & Donor Availability Portal
-- MySQL 8.0 (InnoDB) 3NF Schema, Indexes, Trigger & Stored Procedure

CREATE DATABASE IF NOT EXISTS blood_bank_portal
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE blood_bank_portal;

-- Drop objects in reverse dependency order for clean re-initialization
DROP PROCEDURE IF EXISTS sp_search_available_blood;
DROP TRIGGER IF EXISTS trg_after_donation_insert;
DROP TABLE IF EXISTS blood_requests;
DROP TABLE IF EXISTS donation_records;
DROP TABLE IF EXISTS blood_inventory;
DROP TABLE IF EXISTS blood_banks;
DROP TABLE IF EXISTS donors;
DROP TABLE IF EXISTS users;

-- 1. USERS TABLE
CREATE TABLE users (
    user_id       INT PRIMARY KEY AUTO_INCREMENT,
    full_name     VARCHAR(100) NOT NULL,
    email         VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    phone         VARCHAR(15) NOT NULL,
    role          ENUM('Admin', 'Donor', 'Hospital') NOT NULL DEFAULT 'Donor',
    city          VARCHAR(60) NOT NULL,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 2. DONORS TABLE (1:1 with users)
CREATE TABLE donors (
    donor_id           INT PRIMARY KEY AUTO_INCREMENT,
    user_id            INT NOT NULL UNIQUE,
    blood_group        ENUM('A+','A-','B+','B-','AB+','AB-','O+','O-') NOT NULL,
    age                INT NOT NULL,
    weight             DECIMAL(5,2) NOT NULL,
    gender             ENUM('Male', 'Female', 'Other') NOT NULL,
    last_donation_date DATE DEFAULT NULL,
    is_available       BOOLEAN NOT NULL DEFAULT TRUE,
    city               VARCHAR(60) NOT NULL,
    CONSTRAINT chk_donor_age CHECK (age >= 18 AND age <= 65),
    CONSTRAINT chk_donor_weight CHECK (weight >= 50.00),
    CONSTRAINT fk_donor_user FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 3. BLOOD BANKS TABLE
CREATE TABLE blood_banks (
    bank_id    INT PRIMARY KEY AUTO_INCREMENT,
    bank_name  VARCHAR(150) NOT NULL,
    license_no VARCHAR(50) NOT NULL UNIQUE,
    address    VARCHAR(255) NOT NULL,
    city       VARCHAR(60) NOT NULL,
    contact_no VARCHAR(15) NOT NULL,
    email      VARCHAR(120) NOT NULL UNIQUE
) ENGINE=InnoDB;

-- 4. BLOOD INVENTORY TABLE
CREATE TABLE blood_inventory (
    inventory_id    INT PRIMARY KEY AUTO_INCREMENT,
    bank_id         INT NOT NULL,
    blood_group     ENUM('A+','A-','B+','B-','AB+','AB-','O+','O-') NOT NULL,
    units_available INT NOT NULL DEFAULT 0,
    last_updated    TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT chk_units_non_negative CHECK (units_available >= 0),
    CONSTRAINT uq_bank_blood_group UNIQUE (bank_id, blood_group),
    CONSTRAINT fk_inventory_bank FOREIGN KEY (bank_id)
        REFERENCES blood_banks(bank_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 5. DONATION RECORDS TABLE
CREATE TABLE donation_records (
    donation_id      INT PRIMARY KEY AUTO_INCREMENT,
    donor_id         INT NOT NULL,
    bank_id          INT NOT NULL,
    donation_date    DATE NOT NULL,
    units_donated    INT NOT NULL DEFAULT 1,
    hemoglobin_level DECIMAL(4,2) NOT NULL,
    CONSTRAINT chk_units_donated CHECK (units_donated > 0 AND units_donated <= 2),
    CONSTRAINT chk_hemoglobin CHECK (hemoglobin_level >= 12.50),
    CONSTRAINT fk_donation_donor FOREIGN KEY (donor_id)
        REFERENCES donors(donor_id) ON DELETE RESTRICT,
    CONSTRAINT fk_donation_bank FOREIGN KEY (bank_id)
        REFERENCES blood_banks(bank_id) ON DELETE RESTRICT
) ENGINE=InnoDB;

-- 6. BLOOD REQUESTS TABLE
CREATE TABLE blood_requests (
    request_id     INT PRIMARY KEY AUTO_INCREMENT,
    requester_id   INT NOT NULL,
    bank_id        INT NOT NULL,
    patient_name   VARCHAR(100) NOT NULL,
    blood_group    ENUM('A+','A-','B+','B-','AB+','AB-','O+','O-') NOT NULL,
    units_required INT NOT NULL,
    urgency        ENUM('Normal', 'Urgent', 'Critical') NOT NULL DEFAULT 'Normal',
    status         ENUM('Pending', 'Approved', 'Rejected', 'Fulfilled') NOT NULL DEFAULT 'Pending',
    request_date   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_units_required CHECK (units_required > 0),
    CONSTRAINT fk_request_user FOREIGN KEY (requester_id)
        REFERENCES users(user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_request_bank FOREIGN KEY (bank_id)
        REFERENCES blood_banks(bank_id) ON DELETE RESTRICT
) ENGINE=InnoDB;

-- ============================================================================
-- COMPOSITE B-TREE INDEXES FOR QUERY OPTIMIZATION
-- ============================================================================
CREATE INDEX idx_donors_search ON donors (city, blood_group, is_available, last_donation_date);
CREATE INDEX idx_banks_city ON blood_banks (city);
CREATE INDEX idx_requests_triage ON blood_requests (status, urgency, request_date);

-- ============================================================================
-- TRIGGER: AUTOMATED INVENTORY & DONOR ELIGIBILITY SYNCHRONIZATION
-- ============================================================================
DELIMITER //
CREATE TRIGGER trg_after_donation_insert
AFTER INSERT ON donation_records
FOR EACH ROW
BEGIN
    DECLARE v_blood_group ENUM('A+','A-','B+','B-','AB+','AB-','O+','O-');

    SELECT blood_group INTO v_blood_group
    FROM donors
    WHERE donor_id = NEW.donor_id;

    INSERT INTO blood_inventory (bank_id, blood_group, units_available, last_updated)
    VALUES (NEW.bank_id, v_blood_group, NEW.units_donated, CURRENT_TIMESTAMP)
    ON DUPLICATE KEY UPDATE
        units_available = units_available + NEW.units_donated,
        last_updated    = CURRENT_TIMESTAMP;

    UPDATE donors
    SET last_donation_date = NEW.donation_date,
        is_available       = FALSE
    WHERE donor_id = NEW.donor_id;
END //
DELIMITER ;

-- ============================================================================
-- STORED PROCEDURE: 90-DAY ELIGIBILITY-FILTERED EMERGENCY BLOOD SEARCH
-- ============================================================================
DELIMITER //
CREATE PROCEDURE sp_search_available_blood(
    IN p_city VARCHAR(60),
    IN p_blood_group ENUM('A+','A-','B+','B-','AB+','AB-','O+','O-')
)
BEGIN
    -- Result Set 1: Licensed blood banks in target city with positive stock
    SELECT bb.bank_id, bb.bank_name, bb.address, bb.contact_no,
           bi.blood_group, bi.units_available, bi.last_updated
    FROM blood_banks bb
    INNER JOIN blood_inventory bi ON bb.bank_id = bi.bank_id
    WHERE bb.city = p_city
      AND bi.blood_group = p_blood_group
      AND bi.units_available > 0
    ORDER BY bi.units_available DESC;

    -- Result Set 2: Active local donors satisfying the 90-day recovery interval
    SELECT d.donor_id, u.full_name, u.phone, u.email,
           d.blood_group, d.age, d.last_donation_date, d.city
    FROM donors d
    INNER JOIN users u ON d.user_id = u.user_id
    WHERE d.city = p_city
      AND d.blood_group = p_blood_group
      AND d.is_available = TRUE
      AND (d.last_donation_date IS NULL OR DATEDIFF(CURDATE(), d.last_donation_date) >= 90)
    ORDER BY d.last_donation_date ASC;
END //
DELIMITER ;
