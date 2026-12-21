/**
 * Central registry of every exportable report in NISDAS SMS v2.
 * Each entry renders as a thumbnail on /reports and resolves to the
 * backend endpoint /exports/<kind>/.
 */
export type ReportTone = 'navy' | 'royal' | 'green' | 'amber'
export type ReportGroup = 'students' | 'finance' | 'canteen' | 'hr' | 'academics' | 'compliance'

export interface ReportDef {
  kind: string
  title: string
  icon: string
  tone: ReportTone
  desc: string
  meta: string
  group: ReportGroup
  dates?: boolean
}

export const exportsList: ReportDef[] = [
  // ───── Students ─────
  { kind: 'students', title: 'Student directory', icon: 'fa-user-graduate', tone: 'royal', desc: 'Admission details, class, stage, guardian phone and fee category.', meta: 'Students', group: 'students' },
  { kind: 'scholarships', title: 'Scholarship students', icon: 'fa-award', tone: 'green', desc: 'Students on a scholarship, bursary or discount, with its value and term.', meta: 'Students', group: 'students', dates: false },
  { kind: 'enquiries', title: 'Enquiries pipeline', icon: 'fa-envelope-open-text', tone: 'navy', desc: 'Admission enquiries by status, source and class.', meta: 'Students', group: 'students' },

  // ───── Finance ─────
  { kind: 'debtors', title: 'Debtors list', icon: 'fa-user-clock', tone: 'amber', desc: 'Every student who still owes fees, with guardian phone, amount paid and amount owing.', meta: 'Finance', group: 'finance', dates: false },
  { kind: 'invoices', title: 'Invoices & balances', icon: 'fa-file-invoice-dollar', tone: 'green', desc: 'Every invoice with term, issue date, discount, amount paid, balance and status.', meta: 'Finance', group: 'finance' },
  { kind: 'payments', title: 'Paid fees report', icon: 'fa-money-bill-transfer', tone: 'amber', desc: 'Fees received in the date range, with method, reference, cashier and a total.', meta: 'Finance', group: 'finance', dates: true },
  { kind: 'income_expense', title: 'Income & expenditure', icon: 'fa-scale-balanced', tone: 'green', desc: 'Receipts and payments in the date range, grouped by type with a running net.', meta: 'Finance', group: 'finance', dates: true },
  { kind: 'cashbook', title: 'Cashbook', icon: 'fa-book', tone: 'navy', desc: 'All receipts and payments on a cash basis, with running balance.', meta: 'Finance', group: 'finance', dates: true },
  { kind: 'trial_balance', title: 'Trial balance', icon: 'fa-list-check', tone: 'navy', desc: 'Debit and credit balances for every ledger account at a point in time.', meta: 'Finance', group: 'finance' },
  { kind: 'balance_sheet', title: 'Balance sheet', icon: 'fa-scale-unbalanced', tone: 'royal', desc: 'Assets, liabilities and equity on the chosen date.', meta: 'Finance', group: 'finance' },
  { kind: 'account_ledger', title: 'Account ledger', icon: 'fa-book-open-reader', tone: 'navy', desc: 'Full ledger activity per account, with running balance.', meta: 'Finance', group: 'finance', dates: true },
  { kind: 'journals', title: 'Journal entries', icon: 'fa-pen-to-square', tone: 'amber', desc: 'All manual journal entries posted in the period.', meta: 'Finance', group: 'finance', dates: true },

  // ───── Canteen ─────
  { kind: 'canteen_sales', title: 'Canteen sales', icon: 'fa-bowl-food', tone: 'green', desc: 'Daily canteen receipts with items, quantities and totals.', meta: 'Canteen', group: 'canteen', dates: true },
  { kind: 'canteen_summary', title: 'Canteen summary', icon: 'fa-chart-pie', tone: 'amber', desc: 'Canteen income and expenditure for the period, net of supply costs.', meta: 'Canteen', group: 'canteen', dates: true },

  // ───── HR & Payroll ─────
  { kind: 'staff', title: 'Staff register', icon: 'fa-id-badge', tone: 'royal', desc: 'Staff numbers, roles, departments, salary and SSNIT records.', meta: 'HR', group: 'hr' },
  { kind: 'payslips', title: 'Payroll & payslips', icon: 'fa-money-bill-wave', tone: 'green', desc: 'Processed payroll with gross, SSNIT, PAYE and net pay per staff member.', meta: 'HR', group: 'hr', dates: true },
  { kind: 'leave_register', title: 'Leave register', icon: 'fa-calendar-check', tone: 'navy', desc: 'Approved, pending and rejected leave for the period.', meta: 'HR', group: 'hr', dates: true },

  // ───── Academics ─────
  { kind: 'attendance', title: 'Attendance register', icon: 'fa-clipboard-check', tone: 'navy', desc: 'Daily class attendance marks with status and reasons.', meta: 'Academics', group: 'academics', dates: true },
  { kind: 'exam_results', title: 'Exam results', icon: 'fa-graduation-cap', tone: 'royal', desc: 'Class results per exam with subject scores and grades.', meta: 'Academics', group: 'academics' },
  { kind: 'homework', title: 'Homework summary', icon: 'fa-pen-ruler', tone: 'green', desc: 'Assignments issued, submitted, graded and outstanding.', meta: 'Academics', group: 'academics', dates: true },

  // ───── Compliance ─────
  { kind: 'ges_enrolment', title: 'GES enrolment return', icon: 'fa-school', tone: 'navy', desc: 'Enrolment by class with boys, girls, total and active counts for GES returns.', meta: 'GES', group: 'compliance' },
  { kind: 'waec_candidates', title: 'WAEC candidates (JHS 3)', icon: 'fa-id-card', tone: 'royal', desc: 'Candidate list with admission number, gender, class, date of birth and guardian.', meta: 'WAEC', group: 'compliance' },
  { kind: 'audit_trail', title: 'Audit trail', icon: 'fa-shield-halved', tone: 'amber', desc: 'All sensitive actions in the period, with actor, before/after and IP.', meta: 'Audit', group: 'compliance', dates: true },
]

export const GROUP_LABELS: Record<ReportGroup, string> = {
  students: 'Students',
  finance: 'Finance',
  canteen: 'Canteen',
  hr: 'HR & Payroll',
  academics: 'Academics',
  compliance: 'Compliance & regulatory',
}

export const GROUP_ORDER: ReportGroup[] = ['students', 'finance', 'canteen', 'hr', 'academics', 'compliance']

export function reportsByGroup(): { group: ReportGroup; label: string; items: ReportDef[] }[] {
  return GROUP_ORDER.map(g => ({
    group: g,
    label: GROUP_LABELS[g],
    items: exportsList.filter(r => r.group === g),
  })).filter(section => section.items.length > 0)
}

export function findReport(kind: string): ReportDef | undefined {
  return exportsList.find(r => r.kind === kind)
}
