import { registerTours, type Tour } from './tour'

/**
 * NISDAS guided-tour definitions.
 * Every screen gets one short, plain-English tour. Copy stays in one place so the
 * Help menu and the auto-start engine always agree.
 */
const T: Tour[] = [
  {
    id: 'home', title: 'Home & launcher', version: 1, route: '/home',
    area: 'Start here', icon: 'grip', minutes: 1,
    description: 'Find any module and filter the launcher by area.',
    steps: [
      { title: 'Welcome to NISDAS 👋', body: 'This is your launcher. Every module is one click away. The short tour below shows how the app is organised.' },
      { target: 'home.filters', title: 'Find any app', body: 'Type an app name or task — for example “fees”, “attendance” or “library” — to filter the tiles instantly.' },
      { target: 'home.grid', title: 'Your apps', body: 'Every school module sits in one tile with a clear icon. Open any tile to start work — each module has its own walkthrough the first time you visit.' },
      { target: 'nav.sidebar', title: 'The sidebar', body: 'Every module is also one click away in the sidebar. Use it to jump anywhere without opening the launcher.' },
      { target: 'nav.help', title: 'Need a reminder?', body: 'Open Help to replay this tour or restart every tour.' },
    ],
  },
  {
    id: 'dashboard', title: 'Dashboard', version: 1, route: '/dashboard',
    area: 'Start here', icon: 'table-columns', minutes: 1,
    description: 'Read the day at a glance — attendance, fees, enquiries and what needs attention.',
    steps: [
      { title: 'Your daily snapshot', body: 'The dashboard answers one question: what needs attention today? Cards update live from school data.' },
      { target: 'dash.setup', title: 'School setup', body: 'Open the School tab for a quick health check of your years, terms, classes, subjects and grading scale.', optional: true },
      { target: 'dash.modules', title: 'Jump into a module', body: 'Your most-used areas sit here. The launcher under Home lists everything else.', optional: true },
      { target: 'nav.help', title: 'Replay this tour', body: 'Open Help whenever you need a refresher, or restart the tours for this page.' },
    ],
  },
  {
    id: 'students', title: 'Students', version: 1, route: '/students',
    area: 'Students', icon: 'users', minutes: 1,
    description: 'Search, filter and open a student profile, or add a new student.',
    steps: [
      { target: 'students.toolbar', title: 'Find anyone fast', body: 'Search by name or admission number, or filter by class and stage. Filters combine.' },
      { target: 'students.table', title: 'Open a profile', body: 'Click a row to see guardians, admission details and quick links to the student’s fees and results.' },
      { target: 'students.add', title: 'Add a student', body: 'New admissions are added here. Leave the admission number blank and NISDAS generates it.', action: 'click', actionLabel: 'Click “Add student” to continue', optional: true },
      { title: 'That’s the directory', body: 'Tip: an enrolled website application can be converted here — you’ll find the family’s details already in Enquiries.' },
    ],
  },
  {
    id: 'enquiries', title: 'Enquiries & admissions', version: 1, route: '/enquiries',
    area: 'Students', icon: 'inbox', minutes: 1,
    description: 'Move website applications and walk-ins from first contact to enrolment.',
    steps: [
      { target: 'enq.board', title: 'Your admissions pipeline', body: 'Website applications land here as New. Click a row to open it, then click a stage to move it along.' },
      { title: 'Inside a card', body: 'Call or WhatsApp the parent in one tap, add dated notes, and see whether their phone was verified by SMS when they applied.' },
      { title: 'Enrolment creates the student', body: 'Marking an application “Enrolled” creates the student record and primary guardian automatically — no double entry.' },
    ],
  },
  {
    id: 'billing', title: 'Fees & billing', version: 1, route: '/billing',
    area: 'Finance', icon: 'receipt', minutes: 1,
    description: 'Find who owes, open an invoice and record a payment.',
    steps: [
      { target: 'billing.filters', title: 'Chase the right people', body: 'Filter to Overdue or Partially paid to see who still owes. Search works on invoice number, student or admission number.' },
      { target: 'billing.table', title: 'Open an invoice', body: 'Click a row to see fee lines, payment history and the running balance.', action: 'click', actionLabel: 'Click any invoice to continue' },
      { target: 'billing.pay', title: 'Record a payment', body: 'Enter the amount and method (MoMo, cash, bank…). The balance and status update instantly and over-payments are blocked.', optional: true },
      { target: 'billing.charts', title: 'Trends', body: 'Collections over six months and the split by payment method are on Fees & billing › Fees overview.', optional: true },
    ],
  },
  {
    id: 'attendance', title: 'Attendance', version: 1, route: '/attendance',
    area: 'Academics', icon: 'check', minutes: 1,
    description: 'Take the daily register class by class, with reasons for absences.',
    steps: [
      { target: 'att.class', title: 'Choose the class', body: 'Pick a class from the list (✓ means today’s register is taken, % is its 30-day attendance). The date defaults to today.' },
      { target: 'att.roster', title: 'Mark each student', body: 'P present · L late · A absent · E excused. Absent and excused rows open a reason box.' },
      { target: 'att.markall', title: 'Speed it up', body: '“Mark rest present” fills everyone you haven’t touched, so you only click the exceptions.' },
      { target: 'att.save', title: 'Save the register', body: 'Saving records who took it and when. You can re-open and correct a register the same day.' },
      { target: 'att.heat', title: '30-day attendance', body: 'This class’s attendance rate over the last 30 days.' },
    ],
  },
  {
    id: 'timetable', title: 'Timetable', version: 1, route: '/timetable',
    area: 'Academics', icon: 'calendar', minutes: 1,
    description: 'Build and adjust the weekly class timetable in place.',
    steps: [
      { target: 'tt.class', title: 'One class at a time', body: 'Switch classes here. The subtitle shows how full the week is.' },
      { target: 'tt.grid', title: 'Click any slot', body: 'Empty slots show a +. Click to add a lesson; click a filled slot to change the subject, teacher or room, or remove it.' },
    ],
  },
  {
    id: 'homework', title: 'Homework', version: 1, route: '/homework',
    area: 'Academics', icon: 'book', minutes: 1,
    description: 'Set assignments, collect submissions and award marks.',
    steps: [
      { target: 'hw.new', title: 'Set homework', body: 'Pick the class, subject, due date and marks. Publish now or save as a draft.' },
      { target: 'hw.table', title: 'Track and grade', body: 'Open an assignment to see submissions and award marks with feedback — all in one panel.' },
    ],
  },
  {
    id: 'exams', title: 'Exams', version: 1, route: '/exams',
    area: 'Academics', icon: 'file-pen', minutes: 1,
    description: 'Plan papers, enter scores and publish results.',
    steps: [
      { target: 'exams.new', title: 'Plan an exam', body: 'Create the exam with its papers (subject, total marks, pass mark). You can add papers later too.' },
      { target: 'exams.table', title: 'Open an exam', body: 'Click an exam to see its papers and how many scores have been entered per paper.', action: 'click', actionLabel: 'Click an exam to continue' },
      { title: 'Enter scores by paper', body: 'Inside the exam, click a paper to get the score grid: type marks straight down the list (Tab moves to the next student). Scores above the total are rejected and below-pass rows are tinted.' },
      { title: 'Publish', body: 'Once marking is done, Publish makes the results visible in Results and on report cards.' },
    ],
  },
  {
    id: 'results', title: 'Results & report cards', version: 2, route: '/results',
    area: 'Academics', icon: 'graduation-cap', minutes: 1,
    description: 'Read the broadsheet, fill in the remarks and print the term\u2019s cards.',
    steps: [
      { target: 'results.pick', title: 'Pick the term and class', body: 'Every marked exam in that term is combined into one terminal result \u2014 class score and exam score, weighted the way School settings says.' },
      { target: 'results.table', title: 'The broadsheet', body: 'Every pupil ranked by average, one column per subject, red for below pass. Click a pupil to open their report card.', action: 'click', actionLabel: 'Click a pupil to continue' },
      { target: 'results.report', title: 'Print as PDF or Word', body: 'Choose the format, then take one card or the whole class. Fill in conduct, interest, attitude and the two remarks first \u2014 saved remarks are printed on the card.', optional: true },
    ],
  },
  {
    id: 'news', title: 'News & announcements', version: 1, route: '/news',
    area: 'Communication', icon: 'megaphone', minutes: 1,
    description: 'Publish announcements to parents, staff or the public website.',
    steps: [
      { target: 'news.new', title: 'Publish news', body: 'Announcements marked “Everyone” also appear on the public website. Choose Parents or Staff to keep them internal.', optional: true },
      { target: 'news.cards', title: 'Pin, edit, archive', body: 'Pinned items stay at the top for parents. Archive removes without deleting.' },
    ],
  },
  {
    id: 'calendar', title: 'Calendar', version: 1, route: '/calendar',
    area: 'Communication', icon: 'calendar-day', minutes: 1,
    description: 'Keep term dates, events and breaks in one shared calendar.',
    steps: [
      { target: 'cal.grid', title: 'Term dates and events', body: 'Double-click any day to add an event. Multi-day events (breaks, exams) span their dates. Click an event to edit it.' },
      { target: 'cal.upcoming', title: 'Coming up', body: 'The next eight events, colour-coded by type.' },
    ],
  },
  {
    id: 'messaging', title: 'Messaging / SMS', version: 1, route: '/messaging',
    area: 'Communication', icon: 'envelope', minutes: 1,
    description: 'Send SMS campaigns to parents or staff and check delivery.',
    steps: [
      { target: 'sms.new', title: 'Compose a message', body: 'Choose the audience (all parents, one class, parents with fees owing, staff or specific numbers) and write once — {name} personalises each SMS.' },
      { target: 'sms.table', title: 'Campaigns', body: 'Every campaign shows recipients, sent and failed counts. Open one to see who received it. Templates and the Delivery log are under Messaging / SMS in the sidebar.' },
      { title: 'Preview before you send', body: 'Always use “Preview audience” first — it shows exactly who will receive the message. Sending cannot be undone.' },
    ],
  },
  {
    id: 'hr', title: 'Staff & HR', version: 1, route: '/hr',
    area: 'Administration', icon: 'id-badge', minutes: 1,
    description: 'Manage staff profiles, payroll details and leave requests.',
    steps: [
      { target: 'nav.sidebar', title: 'Staff, Leave and Payroll', body: 'Open Staff & HR in the sidebar to switch between the staff directory, leave requests and payroll runs.' },
      { target: 'hr.table', title: 'Staff profiles', body: 'Open a staff member for contact, payroll and leave history. Bank details are masked.' },
    ],
  },
  {
    id: 'analytics', title: 'Intelligent dashboard', version: 2, route: '/analytics',
    area: 'Administration', icon: 'chart-line', minutes: 1,
    description: 'Live dashboards for settings, students, fees, bill items, notices, income, enquiries and staff.',
    steps: [
      { target: 'an.filters', title: 'Pick the term and period', body: 'Choose a term and a date range; every card and chart follows. Export saves the dashboard as Excel, PDF or Word, or prints it. Pick a dashboard from the row of buttons under the title.' },
    ],
  },
  {
    id: 'settings', title: 'School settings', version: 1, route: '/settings',
    area: 'Administration', icon: 'school', minutes: 1,
    description: 'Set up the school profile, terms, classes, fees and grading scale.',
    steps: [
      { target: 'set.tabs', title: 'Set up once, use everywhere', body: 'School profile feeds the website and report cards. Terms drive billing and exams. Classes, fee items and the grading scale power the rest of the app.' },
      { target: 'set.panel', title: 'Inline editing', body: 'Most tables save as you leave a field — no separate save button.' },
    ],
  },
  {
    id: 'ai', title: 'SIONAI assistant', version: 1, route: '/ai',
    area: 'Administration', icon: 'robot', minutes: 1,
    description: 'Ask SIONAI about school data, the app itself, or draft a lesson note.',
    steps: [
      { target: 'ai.head', title: 'Meet SIONAI', body: 'Your assistant for school data and app help. Staff also get a lesson-note builder.', placement: 'bottom' },
      { target: 'ai.rail', title: 'Start from a prompt', body: 'Open a topic and pick a suggested question, or start a blank conversation. Recent chats stay here.' },
      { target: 'ai.main', title: 'Ask in plain English', body: 'Type a question such as “fees outstanding” or “attendance today”. Answers use your live school data, scoped to your role.' },
      { target: 'ai.tabs', title: 'Lesson notes', body: 'Staff can switch to the Lesson Note Builder to draft a complete lesson from the curriculum.', optional: true },
    ],
  },
]
registerTours(T)
export default T
