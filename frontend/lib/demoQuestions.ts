export interface DemoQuestionCategory {
  id: string;
  label: string;
  questions: string[];
}

export const DEMO_QUESTION_CATEGORIES: DemoQuestionCategory[] = [
  {
    id: 'attendance',
    label: 'Attendance',
    questions: [
      'What is the minimum attendance required to be eligible for examinations?',
      'What happens if my attendance is below the required percentage?',
      'Can attendance shortages be condoned?',
      'Where can I check my attendance?',
    ],
  },
  {
    id: 'examinations',
    label: 'Examinations',
    questions: [
      'What is the examination registration process?',
      'What happens if I fail a subject?',
      'What is the revaluation process?',
      'How can I obtain my examination timetable?',
    ],
  },
  {
    id: 'placements',
    label: 'Placements',
    questions: [
      'What are the eligibility criteria for campus placements?',
      'Can students with backlogs participate in placements?',
      'How do I register for placement drives?',
      'Where can I find internship opportunities?',
    ],
  },
  {
    id: 'hostel',
    label: 'Hostel',
    questions: [
      'What is the hostel admission process?',
      'What are the hostel rules?',
      'How can I apply for hostel accommodation?',
    ],
  },
  {
    id: 'fees',
    label: 'Fees',
    questions: [
      'How can I pay my college fees?',
      'What happens if I miss the fee payment deadline?',
      'Where can I find fee details?',
    ],
  },
  {
    id: 'library',
    label: 'Library',
    questions: [
      'How can I borrow books from the library?',
      'What is the book return policy?',
      'What happens if I return a book late?',
    ],
  },
];
