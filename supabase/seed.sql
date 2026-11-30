-- =============================================================================
-- CampusMind AI — Production Academic Foundation Seed
-- Populates core academic departments and institutional structures in `campusmind.*`
-- =============================================================================

-- 1. Institutional Academic Departments
INSERT INTO campusmind.departments (id, name, code, description) VALUES
('d0000000-0000-0000-0000-000000000001', 'Computer Science & Engineering', 'CSE', 'Department of Computer Science and Engineering'),
('d0000000-0000-0000-0000-000000000002', 'Academic Affairs', 'ACAD', 'Central Office of Academic Affairs and Regulations'),
('d0000000-0000-0000-0000-000000000003', 'Training and Placement Cell', 'TAP', 'Career Development, Internships and Campus Placements'),
('d0000000-0000-0000-0000-000000000004', 'Examination Cell', 'EXAM', 'Controller of Examinations, Grading and Backlog Policies')
ON CONFLICT (code) DO NOTHING;

-- 2. Core Institutional Roles
INSERT INTO campusmind.profiles (id, email, full_name, role, department_id) VALUES
('a0000000-0000-0000-0000-000000000001', 'admin@campusmind.edu', 'Institutional Administrator', 'super_admin', 'd0000000-0000-0000-0000-000000000002'),
('a0000000-0000-0000-0000-000000000002', 'hod.cse@campusmind.edu', 'Prof. Ramesh Sharma (HOD CSE)', 'department_admin', 'd0000000-0000-0000-0000-000000000001'),
('a0000000-0000-0000-0000-000000000003', 'student.demo@campusmind.edu', 'Aarav Patel', 'student', 'd0000000-0000-0000-0000-000000000001')
ON CONFLICT (id) DO NOTHING;
