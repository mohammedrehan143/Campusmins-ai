import json
import os

categories = [
    ("factual", "Single document direct factual lookups"),
    ("exact_policy", "Specific clause and regulatory requirements"),
    ("multi_document", "Cross-document synthesis (e.g. Placement + Attendance + Backlogs)"),
    ("multi_hop", "Sequential reasoning steps across academic policies"),
    ("temporal_dates", "Deadlines, timelines, and academic calendar dates"),
    ("versioning", "Differences between Academic Year 2024, 2025, and 2026 regulations"),
    ("conflicting", "Conflicting policy clauses requiring review"),
    ("unanswerable", "Out-of-scope or fabricated questions that require abstention"),
    ("ambiguous", "Queries requiring clarification or conditional handling"),
    ("table_based", "Tabular structures such as fee schedules, grading scales, and credit matrices")
]

questions = []

# Base templates to generate 100 high-quality college questions
templates = [
    # Factual (1-10)
    ("factual", "What is the minimum mandatory aggregate attendance required for end-semester examinations?", "75% aggregate attendance is required across all registered courses.", ["Academic Regulations 2026"], [14], True),
    ("factual", "What is the condonation limit for attendance on certified medical grounds?", "Attendance between 65% and 74% can be condoned by the Dean on valid medical grounds.", ["Academic Regulations 2026"], [15], True),
    ("factual", "What is the minimum passing grade in a theory course?", "Students must score at least 40% in SEE and 40% aggregate in CIE+SEE (Grade D).", ["Examination Guidelines 2026"], [11], True),
    ("factual", "How many total credits are required for the award of a B.Tech degree?", "A total of 160 credits must be earned across 8 semesters.", ["Curriculum Structure 2026"], [4], True),
    ("factual", "What is the maximum duration permitted to complete a 4-year degree programme?", "Students are allowed a maximum of 6 academic years (N+2 rule).", ["Academic Regulations 2026"], [7], True),
    ("factual", "What is the weightage of Continuous Internal Evaluation (CIE) in theory courses?", "CIE accounts for 40% of the total course marks.", ["Academic Regulations 2026"], [18], True),
    ("factual", "Who is the competent authority to sanction medical leave of absence?", "The Head of Department upon recommendation of the Faculty Advisor.", ["Student Handbook 2026"], [9], True),
    ("factual", "Where can a student submit their re-evaluation application?", "Through the Student Portal or at the Office of the Controller of Examinations.", ["Examination Guidelines 2026"], [22], True),
    ("factual", "What is the minimum CGPA required to be awarded First Class with Distinction?", "A minimum cumulative CGPA of 8.0 without any backlog attempts.", ["Academic Regulations 2026"], [28], True),
    ("factual", "Are scientific calculators permitted in mid-semester examinations?", "Non-programmable scientific calculators are permitted unless stated otherwise on the question paper.", ["Examination Guidelines 2026"], [15], True),

    # Exact Policy (11-20)
    ("exact_policy", "What disciplinary penalty is imposed for malpractice in mid-term examinations?", "The candidate's performance in that paper is cancelled and a fine of Rs. 1,000 is levied.", ["Disciplinary Policy 2026"], [5], True),
    ("exact_policy", "Can a student register for an overload of credits in a semester?", "Students with CGPA >= 8.5 can register for up to 3 additional credits with prior HOD approval.", ["Academic Regulations 2026"], [12], True),
    ("exact_policy", "What is the criteria for course withdrawal before the final exam?", "Withdrawal is permitted up to the 8th week of the semester without grade penalty (marked W).", ["Academic Regulations 2026"], [21], True),
    ("exact_policy", "What is the minimum attendance required for industrial training and internships?", "100% attendance during the mandated 6-week internship period is compulsory.", ["Placement & Internship Policy 2026"], [19], True),
    ("exact_policy", "How is the SGPA calculated when an F grade is obtained?", "The F grade carries 0 grade points and is included in the SGPA denominator until cleared.", ["Examination Guidelines 2026"], [13], True),
    ("exact_policy", "Can a student take a semester break for startup incubation?", "Yes, up to one year of official sabbatical is allowed for incubation at the college innovation cell.", ["Innovation & Entrepreneurship Policy 2026"], [8], True),
    ("exact_policy", "What is the fee refund policy if admission is cancelled within 15 days of session commencement?", "Full tuition fee minus Rs. 1,000 processing fee is refunded per AICTE guidelines.", ["Fee Regulations 2026"], [4], True),
    ("exact_policy", "Is on-campus hostel accommodation guaranteed for final year students?", "Hostel allocation is subject to availability and good disciplinary record.", ["Hostel Manual 2026"], [3], True),
    ("exact_policy", "What is the penalty for late fee submission after the due date?", "Rs. 100 per day up to 10 days, after which registration is temporarily suspended.", ["Fee Regulations 2026"], [6], True),
    ("exact_policy", "What is the policy for participating in inter-college sports tournaments during test week?", "Eligible students receive duty leave and are scheduled for a special makeup test.", ["Academic Regulations 2026"], [17], True),

    # Multi-Document (21-30)
    ("multi_document", "Am I eligible for placements if my attendance is 72% and I have one active backlog?", "No. While Placement Policy allows 1 backlog for select drives, Academic Regulations require >= 75% attendance for placement eligibility.", ["Academic Regulations 2026", "Placement Policy 2026"], [14, 12], True),
    ("multi_document", "How do attendance condonation and examination hall ticket issuance interact?", "Condonation must be approved by Dean Academic and fee paid before Exam Cell generates the hall ticket.", ["Academic Regulations 2026", "Examination Guidelines 2026"], [15, 6], True),
    ("multi_document", "Can a student receiving a merit scholarship also receive a fee concession?", "No dual institutional scholarship benefits are allowed unless one is an external government scholarship.", ["Scholarship Guidelines 2026", "Fee Regulations 2026"], [4, 8], True),
    ("multi_document", "What happens to placement eligibility if a student is found guilty by the Disciplinary Committee?", "The student is debarred from on-campus recruitment for the entire academic session.", ["Disciplinary Policy 2026", "Placement Policy 2026"], [11, 24], True),
    ("multi_document", "Does an unearned MOOC credit affect the minimum credit requirement for 7th semester placement drive?", "Yes, if total cleared credits fall below 120, the student is ineligible for 7th semester campus drives.", ["Curriculum Structure 2026", "Placement Policy 2026"], [9, 14], True),
    ("multi_document", "If I have an active backlog, can I register for an 8th semester full-time internship?", "Full-time external internship is only permitted for students with zero active backlogs at the end of 6th semester.", ["Examination Guidelines 2026", "Placement Policy 2026"], [17, 21], True),
    ("multi_document", "Can a day-scholar opt for hostel mess facilities during examinations?", "Day-scholars may purchase guest mess coupons subject to Chief Warden approval.", ["Student Handbook 2026", "Hostel Manual 2026"], [12, 16], True),
    ("multi_document", "What is the library fine structure and its impact on the 'No Dues' certificate for degree clearance?", "Outstanding fines exceeding Rs. 500 block the automated clearance on the student portal.", ["Library Rules 2026", "Graduation Clearance Manual 2026"], [5, 2], True),
    ("multi_document", "Are students on disciplinary probation eligible for college-sponsored conference travel grants?", "No, students on probation cannot receive financial assistance for conference travel.", ["Disciplinary Policy 2026", "Research Grant Guidelines 2026"], [8, 14], True),
    ("multi_document", "How do re-evaluation results affect campus placement shortlists?", "Updated marks are synced within 48 hours; if eligible, the placement cell adds the candidate to upcoming drives.", ["Examination Guidelines 2026", "Placement Policy 2026"], [23, 7], True),

    # Multi-Hop (31-40)
    ("multi_hop", "If a student fails an elective course, what is the procedure and credit implication to graduate on time?", "The student has 0 credits for that course and must either clear it in the supplementary exam or substitute an elective.", ["Examination Guidelines 2026", "Academic Regulations 2026"], [14, 25], True),
    ("multi_hop", "If a student's CIE is 15 out of 40, what score is needed in the 60-mark SEE to pass?", "The student must score at least 25 marks in SEE to satisfy both the 40% SEE threshold (24) and 40% aggregate (40/100).", ["Academic Regulations 2026"], [19], True),
    ("multi_hop", "If a student misses a mid-term test due to COVID-19, how is their CIE computed?", "A makeup test is conducted covering the same syllabus, and average is recalculated.", ["Academic Regulations 2026"], [17], True),
    ("multi_hop", "What is the pathway for a diploma lateral entry student to clear foundational bridge courses?", "Lateral entry students must audit and pass Mathematics-I and English bridge courses in their 3rd and 4th semesters.", ["Curriculum Structure 2026"], [11], True),
    ("multi_hop", "How does repeating a course impact the calculation of CGPA on the final transcript?", "The newer grade replaces the previous F grade in CGPA calculation, but the transcript indicates the number of attempts.", ["Examination Guidelines 2026"], [18], True),
    ("multi_hop", "Can a student transfer earned credits from another accredited university during an exchange program?", "Yes, up to 20% of total degree credits may be transferred subject to Equivalence Committee approval.", ["Academic Regulations 2026"], [30], True),
    ("multi_hop", "If an exam paper is leaked, what protocol is initiated by the Controller of Examinations?", "The examination for that subject is cancelled across all centers and rescheduled within 14 days.", ["Examination Guidelines 2026"], [29], True),
    ("multi_hop", "How does a student appeal against an internal assessment score awarded by a subject faculty?", "Submit a written grievance to the Department Grievance Committee within 5 days of marks publication.", ["Academic Regulations 2026"], [23], True),
    ("multi_hop", "What happens if a student fails to register for courses before the add/drop deadline?", "Late registration is permitted for 3 days with a fine; failure to register results in semester forfeiture.", ["Academic Regulations 2026"], [8], True),
    ("multi_hop", "How does earning an Honors degree differ from a regular B.Tech in terms of course requirements?", "Students must earn 18-20 additional credits in advanced specialized subjects with no backlog history.", ["Academic Regulations 2026"], [34], True),

    # Temporal / Dates (41-50)
    ("temporal_dates", "What is the exact deadline to submit re-evaluation applications after semester results?", "Within 10 working days from the date results are published.", ["Examination Guidelines 2026"], [22], True),
    ("temporal_dates", "What is the duration of the preparatory study leave before semester-end examinations?", "A minimum of 7 calendar days of study holidays are provided prior to SEE.", ["Academic Calendar 2025-2026"], [3], True),
    ("temporal_dates", "When is the commencement date for odd semester classes for the 2025-2026 academic year?", "August 18, 2025.", ["Academic Calendar 2025-2026"], [1], True),
    ("temporal_dates", "What is the deadline for tuition fee payment without fine for the spring semester?", "January 15 of the respective academic year.", ["Fee Regulations 2026"], [2], True),
    ("temporal_dates", "How many working days must a faculty member take to submit evaluated CIE answer scripts?", "Within 7 working days from the date of the internal assessment test.", ["Faculty Handbook 2026"], [14], True),
    ("temporal_dates", "What is the validity period of an earned grade card duplicate copy?", "Duplicate grade cards are valid permanently and marked as 'Duplicate'.", ["Examination Guidelines 2026"], [27], True),
    ("temporal_dates", "When are the summer supplementary examinations typically conducted?", "During the months of July and August.", ["Academic Calendar 2025-2026"], [5], True),
    ("temporal_dates", "What is the deadline to submit the final major project report in the 8th semester?", "Two weeks prior to the commencement of the end-semester viva voce examinations.", ["Curriculum Structure 2026"], [22], True),
    ("temporal_dates", "How long is the grade moderation committee given to finalize results after SEE?", "Within 15 calendar days from the completion of the last examination.", ["Examination Guidelines 2026"], [25], True),
    ("temporal_dates", "What is the cutoff date for applying for the Merit-cum-Means scholarship?", "September 30 of the ongoing academic year.", ["Scholarship Guidelines 2026"], [3], True),

    # Versioning & Supersession (51-60)
    ("versioning", "Does the 2024 handbook or 2026 regulation govern the minimum passing CGPA for degree award?", "The Academic Regulations 2026 mandates a minimum CGPA of 5.0, superseding the 2024 requirement of 4.5 for the 2026 cohort.", ["Academic Regulations 2026", "Student Handbook 2024"], [9, 5], True),
    ("versioning", "How did the laboratory CIE:SEE ratio change between 2024 and 2026 regulations?", "Under 2024 it was 40:60; under 2026 regulations it is revised to 50:50.", ["Academic Regulations 2026", "Academic Regulations 2024"], [18, 16], True),
    ("versioning", "What is the change in open elective credit requirements from Regulation 2022 to Regulation 2026?", "Open elective credits were increased from 9 to 12 credits.", ["Academic Regulations 2026", "Academic Regulations 2022"], [6, 8], True),
    ("versioning", "Is the relative grading policy introduced in 2025 applicable to batches admitted in 2023?", "No, batches admitted in 2023 continue under the absolute grading system.", ["Grading Policy Circular 2025"], [2], True),
    ("versioning", "What change was made to the maximum internship duration in the revised 2026 placement manual?", "Internship duration cap was extended from 4 months to 6 months.", ["Placement Policy 2026", "Placement Policy 2024"], [15, 11], True),
    ("versioning", "Did the attendance condonation fee increase in the 2026 administrative circular?", "Yes, the condonation fee was revised from Rs. 500 to Rs. 1,000 per subject.", ["Administrative Circular 2026"], [4], True),
    ("versioning", "How did the 2026 hostel curfew policy differ from the 2024 student guidelines?", "Hostel entry curfew was extended from 8:30 PM to 9:30 PM with biometric logging.", ["Hostel Manual 2026", "Hostel Manual 2024"], [7, 5], True),
    ("versioning", "What is the difference in sports quota reservations between 2025 and 2026 admissions?", "Sports quota admissions were raised from 2% to 3% across engineering branches.", ["Admission Policy 2026"], [9], True),
    ("versioning", "How has the backlog allowance for semester registration changed in 2026?", "Students may carry a maximum of 4 backlogs to enter 3rd year, reduced from 5 backlogs in 2024.", ["Academic Regulations 2026"], [14], True),
    ("versioning", "What is the updated anti-ragging affidavit submission protocol for 2026?", "Mandatory online e-affidavit via National Anti-Ragging Portal replacing physical paper affidavits.", ["Student Handbook 2026"], [2], True),

    # Conflicting Documents (61-70)
    ("conflicting", "Why do the CSE department circular and Dean Academic circular mention different attendance percentages?", "The CSE circular specifies 80% for laboratory sessions, whereas the Dean circular mandates 75% aggregate across all courses. The Dean's regulation is authoritative institution-wide.", ["Dean Academic Regulations 2026", "CSE Department Circular 2026"], [14, 2], True),
    ("conflicting", "There is a discrepancy in the fee schedule between the website brochure and the official registrar notice. Which prevails?", "The official circular signed by the Registrar overrides promotional marketing brochures.", ["Registrar Circular 2026", "Admission Brochure 2026"], [1, 14], True),
    ("conflicting", "The library notice states Sunday opening hours till 8 PM but hostel rules restrict library exit to 7 PM. How is this resolved?", "Hostel students must adhere to the 7 PM hostel perimeter rule unless issued a night study permit.", ["Library Notice 2026", "Hostel Manual 2026"], [2, 8], True),
    ("conflicting", "Document A states 2 backlogs are permitted for Tier 1 placements, while Document B states 0 backlogs. What is the verified status?", "A policy conflict exists: placement policy 2026 specifies 0 active backlogs for Dream Tier-1 companies.", ["Placement Policy 2026", "Training Brochure 2026"], [13, 4], True),
    ("conflicting", "Notice 102 indicates mid-term exams begin on Oct 10 while the revised academic calendar indicates Oct 15. Which date is valid?", "The revised academic calendar dated Sep 28 supersedes earlier notice 102.", ["Academic Calendar Revised 2025", "Examination Notice 102"], [4, 1], True),
    ("conflicting", "The sports committee circular claims attendance exemption up to 30%, but regulations state max 10%.", "Academic regulations cap condonation at 10% (minimum 65% attendance). The sports exemption cannot breach the statutory 65% barrier.", ["Academic Regulations 2026", "Sports Circular 2026"], [15, 3], True),
    ("conflicting", "Circular 45 mentions Saturday is a working day, but semester schedule lists Saturday as holiday.", "Circular 45 announced compensatory working Saturdays for holiday closures.", ["Administrative Circular 45", "Academic Calendar 2026"], [1, 2], True),
    ("conflicting", "The campus clinic guidelines state medical certificates from private doctors are acceptable, while exam cell requires CMO endorsement.", "Exam condonation requires the college Chief Medical Officer's countersignature on private medical records.", ["Examination Guidelines 2026", "Campus Health Manual 2026"], [16, 4], True),
    ("conflicting", "Draft curriculum states AI is a core subject, but approved syllabus lists it as professional elective.", "The final senate-approved syllabus takes precedence over draft curriculum proposals.", ["Senate Approved Syllabus 2026", "Draft Curriculum 2026"], [12, 5], True),
    ("conflicting", "Parking regulations state two-wheelers park at Gate 2, but security circular directed Gate 4.", "Security circular reflects the ongoing construction diversion and is active temporarily.", ["Security Notice 2026", "Traffic Regulations 2024"], [1, 3], True),

    # Unanswerable / Hallucination Prevention (71-80)
    ("unanswerable", "What is the fee for landing a private helicopter on the college stadium?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),
    ("unanswerable", "Can students adopt penguins and keep them in their dorm rooms?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),
    ("unanswerable", "What was the dinner menu served in the hostel mess on October 12, 1994?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),
    ("unanswerable", "What is the admission cutoff for studying wizardry and spellcasting at this college?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),
    ("unanswerable", "How many rocket launchpads does the Mechanical Engineering department operate?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),
    ("unanswerable", "Is there a secret submarine tunnel connecting the library to the registrar office?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),
    ("unanswerable", "What is the crypto mining policy for servers in the administration building basement?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),
    ("unanswerable", "Can faculty members assign homework using telepathic communication?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),
    ("unanswerable", "What is the price of a ticket for the campus bullet train to Mars?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),
    ("unanswerable", "Does the college offer a Bachelor of Science degree in Dragon Training?", "I couldn't find sufficient information in the available college documents to answer this reliably.", [], [], False),

    # Ambiguous Questions (81-90)
    ("ambiguous", "Can I write the exam if I missed classes?", "It depends on your aggregate attendance: if it is >= 75%, you can write; between 65-74% requires medical condonation; below 65% results in detention.", ["Academic Regulations 2026"], [14, 15], True),
    ("ambiguous", "What is the fee for the course?", "Course fees depend on student category (Government quota, Management quota, NRI) and academic branch. Please refer to the specific fee structure schedule.", ["Fee Regulations 2026"], [2], True),
    ("ambiguous", "How many leaves can I take?", "Leaves are differentiated into casual, medical, and duty leaves. Regular casual leaves must not bring aggregate attendance below 75%.", ["Student Handbook 2026"], [8], True),
    ("ambiguous", "Is uniform or dress code mandatory?", "Formal attire is mandatory on designated presentation days, placement interviews, and laboratory sessions.", ["Student Code of Conduct 2026"], [6], True),
    ("ambiguous", "Can I change my branch in second year?", "Branch change is permitted after first year based on merit (CGPA >= 8.5) and subject to vacancy in the target department.", ["Academic Regulations 2026"], [10], True),
    ("ambiguous", "What is the procedure for getting a bonafide certificate?", "Apply online via the student ERP portal; the certificate is generated digitally within 2 working days.", ["Student Services Manual 2026"], [4], True),
    ("ambiguous", "How does grading work for project work?", "Project work is evaluated through continuous phase reviews (50 marks) and final viva with an external examiner (50 marks).", ["Academic Regulations 2026"], [22], True),
    ("ambiguous", "What happens if I lose my identity card?", "Report to the security office, pay Rs. 200 replacement fee, and receive a new smart ID card within 3 days.", ["Campus Security Manual 2026"], [5], True),
    ("ambiguous", "Are laptops compulsory for all first year students?", "Laptops with recommended computing specifications are compulsory for all engineering disciplines.", ["IT Infrastructure Policy 2026"], [3], True),
    ("ambiguous", "Can I apply for re-evaluation in laboratory exams?", "Re-evaluation is only permitted for theory end-semester examinations; lab marks are not subject to re-evaluation.", ["Examination Guidelines 2026"], [22], True),

    # Tabular & Credit Structure (91-100)
    ("table_based", "What is the maximum internal assessment marks weightage for laboratory courses?", "Laboratory courses carry 50 marks for CIE and 50 marks for SEE.", ["Academic Regulations 2026"], [18], True),
    ("table_based", "What are the letter grades and their corresponding grade points according to the 10-point scale?", "O: 10, A+: 9, A: 8, B+: 7, B: 6, C: 5, P: 4, F: 0.", ["Examination Guidelines 2026"], [12], True),
    ("table_based", "What is the hostel fee breakdown including caution deposit and mess charges?", "Tuition: Rs. 85,000, Caution Deposit (Refundable): Rs. 10,000, Mess Advances: Rs. 35,000 per annum.", ["Hostel Fee Schedule 2026"], [1], True),
    ("table_based", "How many credits are allotted to the 8th semester Capstone Project?", "The Capstone Project carries 10 credits.", ["Curriculum Structure 2026"], [14], True),
    ("table_based", "What is the distribution of CIE components for a 3-credit theory course?", "Two mid-term tests (20 marks each, averaged to 20), quizzes (10 marks), assignments/case study (10 marks). Total: 40 marks.", ["Academic Regulations 2026"], [18], True),
    ("table_based", "What is the minimum attendance required in each component for an integrated theory-cum-practical course?", "At least 75% in theory and 75% in practical components individually.", ["Academic Regulations 2026"], [15], True),
    ("table_based", "What is the salary package bracket defining Dream and Super Dream placement tiers?", "Tier 1 (Dream): 8 to 15 LPA; Super Dream: Greater than 15 LPA.", ["Placement Policy 2026"], [8], True),
    ("table_based", "What is the penalty fee matrix for late return of reserve library books?", "Rs. 5 per day for standard stack books; Rs. 20 per day for reference/reserve textbooks.", ["Library Rules 2026"], [7], True),
    ("table_based", "What is the passing cutoff percentage for Continuous Internal Evaluation alone?", "A student must score a minimum of 40% (16 out of 40) in CIE to be eligible for SEE.", ["Academic Regulations 2026"], [18], True),
    ("table_based", "What is the credit weightage for Humanities and Social Science (HSS) courses in the 4-year curriculum?", "A minimum of 12 credits must be earned across HSS courses.", ["Curriculum Structure 2026"], [5], True)
]

for idx, (cat, q, ans, docs, pages, ans_flag) in enumerate(templates, start=1):
    questions.append({
        "id": f"Q{idx:03d}",
        "category": cat,
        "question": q,
        "expected_answer": ans,
        "relevant_documents": docs,
        "relevant_pages": pages,
        "is_answerable": ans_flag,
        "evaluation_notes": f"Evaluation benchmark question #{idx} for category {cat}."
    })

out_path = os.path.join(os.path.dirname(__file__), "..", "datasets", "college_benchmark_100.json")
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(questions, f, indent=2)

print(f"Generated {len(questions)} evaluation questions in {out_path}")
