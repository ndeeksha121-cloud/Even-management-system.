-- =====================================================================
--  COLLEGE EVENT AND WORKSHOP REGISTRATION SYSTEM   (DBMS CCA Mini Project)
--  Database : MySQL 8.0+
--  Run with : mysql -u root -p < college_event_system.sql
-- =====================================================================

DROP DATABASE IF EXISTS college_events;
CREATE DATABASE college_events;
USE college_events;

-- ---------------------------------------------------------------------
-- 1. TABLES (DDL)
-- ---------------------------------------------------------------------

-- Coordinator: faculty / staff who organise events
CREATE TABLE coordinator (
    coordinator_id INT AUTO_INCREMENT PRIMARY KEY,
    name           VARCHAR(80)  NOT NULL,
    email          VARCHAR(100) NOT NULL UNIQUE,
    phone          VARCHAR(15),
    department     VARCHAR(50)  NOT NULL
);

-- Event: both technical events and workshops (one coordinator in charge)
CREATE TABLE event (
    event_id       INT AUTO_INCREMENT PRIMARY KEY,
    title          VARCHAR(120) NOT NULL,
    event_type     ENUM('Event','Workshop') NOT NULL,
    description    VARCHAR(255),
    event_date     DATE         NOT NULL,
    venue          VARCHAR(80)  NOT NULL,
    capacity       INT          NOT NULL CHECK (capacity > 0),
    coordinator_id INT          NOT NULL,
    CONSTRAINT fk_event_coordinator
        FOREIGN KEY (coordinator_id) REFERENCES coordinator(coordinator_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

-- Student: participants
CREATE TABLE student (
    student_id    INT AUTO_INCREMENT PRIMARY KEY,
    usn           VARCHAR(15)  NOT NULL UNIQUE,
    name          VARCHAR(80)  NOT NULL,
    email         VARCHAR(100) NOT NULL UNIQUE,
    phone         VARCHAR(15),
    department    VARCHAR(50)  NOT NULL,
    year_of_study TINYINT      NOT NULL CHECK (year_of_study BETWEEN 1 AND 4),
    password_hash VARCHAR(255)                  -- student login (hashed by the app, never plain text)
);

-- Admin: staff accounts that can sign in and manage everything
CREATE TABLE admin (
    admin_id      INT AUTO_INCREMENT PRIMARY KEY,
    username      VARCHAR(40)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL
);

-- Registration: resolves the M:N relationship between Student and Event
CREATE TABLE registration (
    reg_id     INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    event_id   INT NOT NULL,
    reg_date   DATE NOT NULL DEFAULT (CURRENT_DATE),
    status     ENUM('Registered','Cancelled') NOT NULL DEFAULT 'Registered',
    CONSTRAINT uq_student_event UNIQUE (student_id, event_id),   -- no duplicate registration
    CONSTRAINT fk_reg_student FOREIGN KEY (student_id) REFERENCES student(student_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_reg_event   FOREIGN KEY (event_id)   REFERENCES event(event_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

-- Attendance: one record per registration
CREATE TABLE attendance (
    attendance_id INT AUTO_INCREMENT PRIMARY KEY,
    reg_id        INT NOT NULL UNIQUE,
    status        ENUM('Present','Absent') NOT NULL,
    marked_on     DATE NOT NULL,
    CONSTRAINT fk_att_reg FOREIGN KEY (reg_id) REFERENCES registration(reg_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

-- Certificate: issued only to students who were present
CREATE TABLE certificate (
    certificate_id INT AUTO_INCREMENT PRIMARY KEY,
    reg_id         INT NOT NULL UNIQUE,
    certificate_no VARCHAR(30) NOT NULL UNIQUE,
    issue_date     DATE NOT NULL,
    CONSTRAINT fk_cert_reg FOREIGN KEY (reg_id) REFERENCES registration(reg_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 2. SAMPLE DATA (DML)
-- ---------------------------------------------------------------------

INSERT INTO coordinator (name, email, phone, department) VALUES
('Dr. Anita Rao',     'anita.rao@college.edu',   '9876500001', 'CSE'),
('Prof. Suresh Kumar','suresh.k@college.edu',    '9876500002', 'ECE'),
('Dr. Meena Iyer',    'meena.iyer@college.edu',  '9876500003', 'ISE'),
('Prof. Rahul Verma', 'rahul.v@college.edu',     '9876500004', 'AIML');

INSERT INTO event (title, event_type, description, event_date, venue, capacity, coordinator_id) VALUES
('Hackathon 2026',          'Event',    '24-hour coding hackathon',            '2026-10-10', 'Main Auditorium', 50,  1),
('Python Workshop',         'Workshop', 'Hands-on Python for beginners',       '2026-10-18', 'Lab 1',           40,  2),
('Web Dev Bootcamp',        'Workshop', 'HTML, CSS and JavaScript basics',     '2026-11-05', 'Lab 2',           30,  1),
('AI/ML Seminar',           'Event',    'Guest lecture on applied ML',         '2026-11-20', 'Seminar Hall',    100, 3),
('Cloud Computing Workshop','Workshop', 'Intro to cloud services',             '2026-12-15', 'Lab 3',           35,  4),
('Robotics Expo',           'Event',    'Project exhibition on robotics',      '2027-01-10', 'Open Ground',     60,  2);

INSERT INTO student (usn, name, email, phone, department, year_of_study) VALUES
('1AB22CS001','Aarav Sharma',  'aarav@college.edu',   '9000000001','CSE', 3),
('1AB22CS002','Diya Nair',     'diya@college.edu',    '9000000002','CSE', 3),
('1AB22IS003','Rohan Gupta',   'rohan@college.edu',   '9000000003','ISE', 3),
('1AB23EC004','Sneha Reddy',   'sneha@college.edu',   '9000000004','ECE', 2),
('1AB23CS005','Karthik Menon', 'karthik@college.edu', '9000000005','CSE', 2),
('1AB23AI006','Ishita Jain',   'ishita@college.edu',  '9000000006','AIML',2),
('1AB24CS007','Vikram Singh',  'vikram@college.edu',  '9000000007','CSE', 1),
('1AB24EC008','Pooja Hegde',   'pooja@college.edu',   '9000000008','ECE', 1),
('1AB24IS009','Manish Patel',  'manish@college.edu',  '9000000009','ISE', 1),
('1AB21CS010','Neha Kulkarni', 'neha@college.edu',    '9000000010','CSE', 4),
('1AB21EC011','Arjun Das',     'arjun@college.edu',   '9000000011','ECE', 4),
('1AB22AI012','Tanvi Bhat',    'tanvi@college.edu',   '9000000012','AIML',3);

-- reg_id is generated in insertion order (1..24)
INSERT INTO registration (student_id, event_id, reg_date, status) VALUES
-- Hackathon (event 1): reg 1-6
(1,1,'2026-10-01','Registered'),(2,1,'2026-10-01','Registered'),(3,1,'2026-10-02','Registered'),
(4,1,'2026-10-02','Registered'),(5,1,'2026-10-03','Registered'),(6,1,'2026-10-03','Registered'),
-- Python Workshop (event 2): reg 7-11
(1,2,'2026-10-10','Registered'),(2,2,'2026-10-10','Registered'),(7,2,'2026-10-11','Registered'),
(8,2,'2026-10-12','Registered'),(9,2,'2026-10-12','Registered'),
-- Web Dev Bootcamp (event 3): reg 12-15
(1,3,'2026-10-28','Registered'),(3,3,'2026-10-28','Registered'),(10,3,'2026-10-29','Registered'),
(11,3,'2026-10-30','Registered'),
-- AI/ML Seminar (event 4): reg 16-21
(2,4,'2026-11-10','Registered'),(3,4,'2026-11-10','Registered'),(4,4,'2026-11-11','Registered'),
(5,4,'2026-11-12','Registered'),(7,4,'2026-11-12','Registered'),(12,4,'2026-11-13','Registered'),
-- Cloud Workshop (event 5): reg 22-24 (upcoming)
(6,5,'2026-12-01','Registered'),(8,5,'2026-12-02','Registered'),(9,5,'2026-12-02','Cancelled');

INSERT INTO attendance (reg_id, status, marked_on) VALUES
-- Hackathon
(1,'Present','2026-10-10'),(2,'Present','2026-10-10'),(3,'Present','2026-10-10'),
(4,'Absent','2026-10-10'), (5,'Present','2026-10-10'),(6,'Absent','2026-10-10'),
-- Python Workshop
(7,'Present','2026-10-18'),(8,'Present','2026-10-18'),(9,'Present','2026-10-18'),
(10,'Absent','2026-10-18'),(11,'Present','2026-10-18'),
-- Web Dev Bootcamp
(12,'Present','2026-11-05'),(13,'Absent','2026-11-05'),(14,'Present','2026-11-05'),(15,'Present','2026-11-05'),
-- AI/ML Seminar
(16,'Present','2026-11-20'),(17,'Present','2026-11-20'),(18,'Absent','2026-11-20'),
(19,'Present','2026-11-20'),(20,'Present','2026-11-20'),(21,'Absent','2026-11-20');

-- ---------------------------------------------------------------------
-- 3. TRIGGER, STORED PROCEDURE AND VIEW
-- ---------------------------------------------------------------------

DELIMITER //

-- Block registration once an event is full
CREATE TRIGGER trg_check_capacity
BEFORE INSERT ON registration
FOR EACH ROW
BEGIN
    DECLARE v_capacity INT;
    DECLARE v_count    INT;

    SELECT capacity INTO v_capacity FROM event WHERE event_id = NEW.event_id;
    SELECT COUNT(*) INTO v_count
      FROM registration
     WHERE event_id = NEW.event_id AND status = 'Registered';

    IF NEW.status = 'Registered' AND v_count >= v_capacity THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Registration failed: event is full';
    END IF;
END//

-- Do not allow attendance for a cancelled registration
CREATE TRIGGER trg_attendance_check
BEFORE INSERT ON attendance
FOR EACH ROW
BEGIN
    DECLARE v_status VARCHAR(15);
    SELECT status INTO v_status FROM registration WHERE reg_id = NEW.reg_id;
    IF v_status = 'Cancelled' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot mark attendance for a cancelled registration';
    END IF;
END//

-- Issue certificates to every present student of an event (skips ones already issued)
CREATE PROCEDURE issue_certificates(IN p_event_id INT)
BEGIN
    INSERT INTO certificate (reg_id, certificate_no, issue_date)
    SELECT r.reg_id,
           CONCAT('CERT-', r.event_id, '-', LPAD(r.reg_id, 4, '0')),
           CURDATE()
      FROM registration r
      JOIN attendance a ON a.reg_id = r.reg_id
     WHERE r.event_id = p_event_id
       AND r.status   = 'Registered'
       AND a.status   = 'Present'
       AND NOT EXISTS (SELECT 1 FROM certificate c WHERE c.reg_id = r.reg_id);
END//

DELIMITER ;

-- Convenient view joining everything about a registration
CREATE VIEW v_registration_details AS
SELECT r.reg_id, s.usn, s.name AS student_name, e.title AS event_title,
       e.event_type, e.event_date, c.name AS coordinator_name,
       r.status AS reg_status, a.status AS attendance_status
  FROM registration r
  JOIN student s     ON s.student_id = r.student_id
  JOIN event e       ON e.event_id   = r.event_id
  JOIN coordinator c ON c.coordinator_id = e.coordinator_id
  LEFT JOIN attendance a ON a.reg_id = r.reg_id;

-- Issue certificates for the events that are over
CALL issue_certificates(1);
CALL issue_certificates(2);
CALL issue_certificates(3);
CALL issue_certificates(4);

-- ---------------------------------------------------------------------
-- 4. SQL TASKS (QUERIES)
-- ---------------------------------------------------------------------

-- Q1. Events with the maximum number of registrations (handles ties)
SELECT e.event_id, e.title, COUNT(*) AS total_registrations
  FROM event e
  JOIN registration r ON r.event_id = e.event_id AND r.status = 'Registered'
 GROUP BY e.event_id, e.title
HAVING COUNT(*) = (SELECT MAX(cnt)
                     FROM (SELECT COUNT(*) AS cnt
                             FROM registration
                            WHERE status = 'Registered'
                            GROUP BY event_id) t);

-- Q2. Students who ATTENDED more than one event
SELECT s.student_id, s.usn, s.name, COUNT(*) AS events_attended
  FROM student s
  JOIN registration r ON r.student_id = s.student_id
  JOIN attendance a   ON a.reg_id = r.reg_id AND a.status = 'Present'
 GROUP BY s.student_id, s.usn, s.name
HAVING COUNT(*) > 1
 ORDER BY events_attended DESC;

-- Q2b. Students REGISTERED for more than one event
SELECT s.usn, s.name, COUNT(*) AS events_registered
  FROM student s
  JOIN registration r ON r.student_id = s.student_id AND r.status = 'Registered'
 GROUP BY s.student_id, s.usn, s.name
HAVING COUNT(*) > 1;

-- Q3. Event-wise attendance percentage
SELECT e.event_id, e.title,
       COUNT(r.reg_id)                           AS registered,
       COALESCE(SUM(a.status = 'Present'), 0)    AS present,
       ROUND(100 * COALESCE(SUM(a.status = 'Present'), 0) / COUNT(r.reg_id), 2) AS attendance_pct
  FROM event e
  JOIN registration r ON r.event_id = e.event_id AND r.status = 'Registered'
  LEFT JOIN attendance a ON a.reg_id = r.reg_id
 GROUP BY e.event_id, e.title
 ORDER BY attendance_pct DESC;

-- Q4. Student-wise attendance percentage (completed events only)
SELECT s.usn, s.name,
       COUNT(r.reg_id)                        AS events_registered,
       SUM(a.status = 'Present')              AS events_attended,
       ROUND(100 * SUM(a.status = 'Present') / COUNT(r.reg_id), 2) AS attendance_pct
  FROM student s
  JOIN registration r ON r.student_id = s.student_id AND r.status = 'Registered'
  JOIN event e        ON e.event_id = r.event_id AND e.event_date <= CURDATE()
  JOIN attendance a   ON a.reg_id = r.reg_id
 GROUP BY s.student_id, s.usn, s.name
 ORDER BY attendance_pct DESC;

-- Q5. Events with their coordinator and seats remaining
SELECT e.title, e.event_type, e.event_date, c.name AS coordinator,
       e.capacity,
       COUNT(r.reg_id)               AS registered,
       e.capacity - COUNT(r.reg_id)  AS seats_left
  FROM event e
  JOIN coordinator c ON c.coordinator_id = e.coordinator_id
  LEFT JOIN registration r ON r.event_id = e.event_id AND r.status = 'Registered'
 GROUP BY e.event_id, e.title, e.event_type, e.event_date, c.name, e.capacity;

-- Q6. Events with no registrations
SELECT e.event_id, e.title
  FROM event e
  LEFT JOIN registration r ON r.event_id = e.event_id
 WHERE r.reg_id IS NULL;

-- Q7. Students who registered but were absent
SELECT s.usn, s.name, e.title
  FROM attendance a
  JOIN registration r ON r.reg_id = a.reg_id
  JOIN student s ON s.student_id = r.student_id
  JOIN event e   ON e.event_id   = r.event_id
 WHERE a.status = 'Absent';

-- Q8. Certificates issued (participation certificate list)
SELECT c.certificate_no, s.name AS student, e.title AS event, c.issue_date
  FROM certificate c
  JOIN registration r ON r.reg_id = c.reg_id
  JOIN student s ON s.student_id = r.student_id
  JOIN event e   ON e.event_id   = r.event_id
 ORDER BY c.certificate_no;

-- Q9. Number of events handled by each coordinator
SELECT c.name, COUNT(e.event_id) AS events_handled
  FROM coordinator c
  LEFT JOIN event e ON e.coordinator_id = c.coordinator_id
 GROUP BY c.coordinator_id, c.name;

-- Q10. Department-wise participation
SELECT s.department, COUNT(*) AS registrations
  FROM student s
  JOIN registration r ON r.student_id = s.student_id AND r.status = 'Registered'
 GROUP BY s.department
 ORDER BY registrations DESC;

-- Q11. Using the view
SELECT * FROM v_registration_details WHERE event_title = 'Hackathon 2026';

-- ---------------------------------------------------------------------
-- 5. TESTING THE CONSTRAINTS (run one at a time; each should FAIL)
-- ---------------------------------------------------------------------
-- Duplicate registration  -> violates uq_student_event
-- INSERT INTO registration (student_id, event_id) VALUES (1, 1);

-- Attendance for cancelled registration -> trigger error
-- INSERT INTO attendance (reg_id, status, marked_on) VALUES (24, 'Present', CURDATE());

-- Event full -> set capacity low, then register
-- UPDATE event SET capacity = 2 WHERE event_id = 5;
-- INSERT INTO registration (student_id, event_id) VALUES (1, 5);
