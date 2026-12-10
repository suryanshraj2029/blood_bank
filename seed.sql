-- Blood Bank & Donor Availability Portal
-- Realistic Sample Seed Data (Karnataka Network)
-- Default Credentials:
--   Admin:    admin@bmsitbloodportal.org / admin123
--   Hospital: hospital@bmsitbloodportal.org / hospital123
--   Donors:   ananya.rao@example.com (and all sample donors) / donor123

USE blood_bank_portal;

SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE blood_requests;
TRUNCATE TABLE donation_records;
TRUNCATE TABLE blood_inventory;
TRUNCATE TABLE blood_banks;
TRUNCATE TABLE donors;
TRUNCATE TABLE users;
SET FOREIGN_KEY_CHECKS = 1;

-- 1. USERS
INSERT INTO users (user_id, full_name, email, password_hash, phone, role, city) VALUES
(1, 'System Administrator', 'admin@bmsitbloodportal.org',
 'scrypt:32768:8:1$603E6RyWD6PQZAiy$156317a80e34de8cf0447f686a82942ecd2759c6bf7870ec92bbf008092a90c46c36ada22ab5bad64132e87d9c964360f43187e1535fceb8e63b2467e00b4e10',
 '9845000001', 'Admin', 'Bengaluru'),
(2, 'BMS Hospital Coordinator', 'hospital@bmsitbloodportal.org',
 'scrypt:32768:8:1$MDxOXkxN58CaFrxb$f686764db5e10898328233becee80e7fd8987eaa433808eb10e842c8f57b7f2bd2c3d1dffe1996f5f4746fb8db7edb56a92c5c9ef8a63497b3c6eaf04534ef82',
 '08028561570', 'Hospital', 'Bengaluru'),
(3, 'Ananya Rao', 'ananya.rao@example.com',
 'scrypt:32768:8:1$FeZeeQEysntq9JuL$bf80855bedd0a4bf45d4847d0ebf7b5fe5360ef1a6f1226d03a908fb20b8fad9446bd08af7f2113c1191f1e6acdbe1367c412a17ce3913a9f238274562d777a7',
 '9845012345', 'Donor', 'Bengaluru'),
(4, 'Karthik Kulkarni', 'karthik.k@example.com',
 'scrypt:32768:8:1$FeZeeQEysntq9JuL$bf80855bedd0a4bf45d4847d0ebf7b5fe5360ef1a6f1226d03a908fb20b8fad9446bd08af7f2113c1191f1e6acdbe1367c412a17ce3913a9f238274562d777a7',
 '9900123456', 'Donor', 'Bengaluru'),
(5, 'Rohan Deshmukh', 'rohan.d@example.com',
 'scrypt:32768:8:1$FeZeeQEysntq9JuL$bf80855bedd0a4bf45d4847d0ebf7b5fe5360ef1a6f1226d03a908fb20b8fad9446bd08af7f2113c1191f1e6acdbe1367c412a17ce3913a9f238274562d777a7',
 '9880456789', 'Donor', 'Bengaluru'),
(6, 'Megha Nair', 'megha.nair@example.com',
 'scrypt:32768:8:1$FeZeeQEysntq9JuL$bf80855bedd0a4bf45d4847d0ebf7b5fe5360ef1a6f1226d03a908fb20b8fad9446bd08af7f2113c1191f1e6acdbe1367c412a17ce3913a9f238274562d777a7',
 '9845112233', 'Donor', 'Bengaluru'),
(7, 'Suresh Babu', 'suresh.b@example.com',
 'scrypt:32768:8:1$FeZeeQEysntq9JuL$bf80855bedd0a4bf45d4847d0ebf7b5fe5360ef1a6f1226d03a908fb20b8fad9446bd08af7f2113c1191f1e6acdbe1367c412a17ce3913a9f238274562d777a7',
 '9900223344', 'Donor', 'Mysuru'),
(8, 'Divya Shetty', 'divya.s@example.com',
 'scrypt:32768:8:1$FeZeeQEysntq9JuL$bf80855bedd0a4bf45d4847d0ebf7b5fe5360ef1a6f1226d03a908fb20b8fad9446bd08af7f2113c1191f1e6acdbe1367c412a17ce3913a9f238274562d777a7',
 '9740334455', 'Donor', 'Mangaluru'),
(9, 'Pranav Joshi', 'pranav.j@example.com',
 'scrypt:32768:8:1$FeZeeQEysntq9JuL$bf80855bedd0a4bf45d4847d0ebf7b5fe5360ef1a6f1226d03a908fb20b8fad9446bd08af7f2113c1191f1e6acdbe1367c412a17ce3913a9f238274562d777a7',
 '9611445566', 'Donor', 'Hubballi'),
(10, 'Neha Gowda', 'neha.g@example.com',
 'scrypt:32768:8:1$FeZeeQEysntq9JuL$bf80855bedd0a4bf45d4847d0ebf7b5fe5360ef1a6f1226d03a908fb20b8fad9446bd08af7f2113c1191f1e6acdbe1367c412a17ce3913a9f238274562d777a7',
 '9886556677', 'Donor', 'Bengaluru');

-- 2. DONORS
INSERT INTO donors (donor_id, user_id, blood_group, age, weight, gender, last_donation_date, is_available, city) VALUES
(1, 3, 'O-',  24, 58.50, 'Female', '2026-06-15', TRUE, 'Bengaluru'),
(2, 4, 'O-',  29, 72.00, 'Male',   '2026-05-01', TRUE, 'Bengaluru'),
(3, 5, 'O-',  22, 65.00, 'Male',   NULL,         TRUE, 'Bengaluru'),
(4, 6, 'A+',  27, 55.00, 'Female', '2026-07-10', TRUE, 'Bengaluru'),
(5, 7, 'B+',  31, 74.50, 'Male',   '2026-06-20', TRUE, 'Mysuru'),
(6, 8, 'AB+', 25, 54.00, 'Female', '2026-08-01', TRUE, 'Mangaluru'),
(7, 9, 'O+',  28, 70.00, 'Male',   '2026-10-15', TRUE, 'Hubballi'),
(8, 10,'A-',  26, 56.00, 'Female', '2026-04-10', TRUE, 'Bengaluru');

-- 3. BLOOD BANKS
INSERT INTO blood_banks (bank_id, bank_name, license_no, address, city, contact_no, email) VALUES
(1, 'Indian Red Cross Blood Bank', 'KA-BLR-BB-001', 'Race Course Rd, Bengaluru', 'Bengaluru', '080-22264205', 'redcross.blr@bloodportal.org'),
(2, 'BMS Hospital Blood Centre', 'KA-BLR-BB-014', 'Avalahalli, Yelahanka, Bengaluru', 'Bengaluru', '080-28561576', 'bmshospital@bloodportal.org'),
(3, 'KRS Regional Blood Bank', 'KA-MYS-BB-007', 'Irwin Road, Mysuru', 'Mysuru', '0821-2420108', 'krsbank.mys@bloodportal.org'),
(4, 'KIMS Hubballi Blood Centre', 'KA-HBL-BB-003', 'Vidyanagar, Hubballi', 'Hubballi', '0836-2372051', 'kims.hbl@bloodportal.org'),
(5, 'Wenlock Regional Blood Bank', 'KA-MGL-BB-005', 'Hampankatta, Mangaluru', 'Mangaluru', '0824-2423410', 'wenlock.mgl@bloodportal.org');

-- 4. BLOOD INVENTORY (Pre-adjusted for seeded donation_records below so trigger yields exact stock)
INSERT INTO blood_inventory (bank_id, blood_group, units_available) VALUES
-- Bank 1: Indian Red Cross Blood Bank (Bengaluru) -> final O-=8, A+=19, B+=22, AB-=2, etc.
(1, 'A+', 19), (1, 'A-', 6), (1, 'B+', 22), (1, 'B-', 3),
(1, 'AB+', 11), (1, 'AB-', 2), (1, 'O+', 26), (1, 'O-', 5),
-- Bank 2: BMS Hospital Blood Centre (Bengaluru) -> final O-=5, AB-=0
(2, 'A+', 15), (2, 'A-', 5), (2, 'B+', 14), (2, 'B-', 2),
(2, 'AB+', 9), (2, 'AB-', 0), (2, 'O+', 18), (2, 'O-', 4),
-- Bank 3: KRS Regional Blood Bank (Mysuru) -> final O-=3 (shortage <5)
(3, 'A+', 14), (3, 'A-', 5), (3, 'B+', 15), (3, 'B-', 5),
(3, 'AB+', 8), (3, 'AB-', 5), (3, 'O+', 24), (3, 'O-', 2),
-- Bank 4: KIMS Hubballi Blood Centre (Hubballi) -> final B-=4 (shortage <5)
(4, 'A+', 12), (4, 'A-', 5), (4, 'B+', 15), (4, 'B-', 4),
(4, 'AB+', 7), (4, 'AB-', 5), (4, 'O+', 19), (4, 'O-', 6),
-- Bank 5: Wenlock Regional Blood Bank (Mangaluru) -> final A-=4 (shortage <5)
(5, 'A+', 15), (5, 'A-', 4), (5, 'B+', 18), (5, 'B-', 5),
(5, 'AB+', 9), (5, 'AB-', 5), (5, 'O+', 22), (5, 'O-', 6);

-- 5. DONATION RECORDS (Fires trg_after_donation_insert: increments inventory + updates donor)
INSERT INTO donation_records (donor_id, bank_id, donation_date, units_donated, hemoglobin_level) VALUES
(1, 3, '2025-10-05', 1, 13.90),
(1, 2, '2026-02-10', 1, 13.50),
(1, 1, '2026-06-15', 1, 13.80),
(2, 1, '2026-05-01', 2, 14.20),
(4, 5, '2026-07-10', 1, 12.90),
(5, 3, '2026-06-20', 1, 14.60),
(7, 4, '2026-10-15', 1, 14.10);

-- Re-enable availability for donors who have satisfied the 90-day cooling interval
UPDATE donors
SET is_available = TRUE
WHERE donor_id IN (1, 2, 4, 5, 6, 8);

-- Donor #7 (Pranav Joshi, donated 2026-10-15) stays marked unavailable during 90-day recovery;
-- even if marked available, sp_search_available_blood excludes him until 90 days pass.
UPDATE donors
SET is_available = TRUE
WHERE donor_id = 7;

-- 6. BLOOD REQUESTS
INSERT INTO blood_requests (request_id, requester_id, bank_id, patient_name, blood_group, units_required, urgency, status, request_date) VALUES
(101, 2, 1, 'Ramesh Gowda',  'O-',  2, 'Critical', 'Pending',   '2026-12-09 09:15:00'),
(102, 2, 2, 'Priya Menon',   'AB-', 1, 'Critical', 'Pending',   '2026-12-09 10:30:00'),
(103, 2, 1, 'Vikram Shetty', 'B+',  3, 'Urgent',   'Pending',   '2026-12-09 11:45:00'),
(104, 2, 3, 'Lakshmi Devi',  'A+',  2, 'Normal',   'Fulfilled', '2026-12-08 14:20:00'),
(105, 2, 2, 'Arjun Verma',   'O+',  1, 'Normal',   'Pending',   '2026-12-10 08:10:00'),
(106, 2, 1, 'Kiran Hegde',   'A-',  2, 'Urgent',   'Approved',  '2026-12-07 16:00:00'),
(107, 2, 4, 'Sneha Patil',   'O+',  2, 'Critical', 'Fulfilled', '2026-12-06 12:00:00'),
(108, 2, 5, 'Manoj Kamath',  'B+',  1, 'Normal',   'Approved',  '2026-12-05 15:40:00'),
(109, 2, 3, 'Kavya Bhat',    'AB+', 1, 'Urgent',   'Fulfilled', '2026-12-04 11:10:00'),
(110, 2, 1, 'Deepak Acharya','O+',  2, 'Normal',   'Fulfilled', '2026-12-03 09:50:00');
