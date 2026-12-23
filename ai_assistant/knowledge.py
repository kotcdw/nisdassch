"""NISDAS AI knowledge base:
   1. NISDAS app how-to answers
   2. GES curriculum reference (KG, Primary, JHS)
   3. GES-format lesson plan generator
"""


# ====================================================================
# 1. NISDAS APP KNOWLEDGE — how to do things in the NISDAS app
# ====================================================================

NISDAS_HELP = {
    'take_attendance': (
        '**How to take attendance**\n\n'
        '1. From the sidebar, open **Academics → Attendance** or go to `/attendance/`.\n'
        '2. Click **Take register** on the class row for today.\n'
        '3. Every student is pre-marked Present. Click the **A / L / E** chip on any row to flip to Absent / Late / Excused.\n'
        '4. Use the **Quick Action ▾** menu to mark the whole class Absent at once (for cancelled lessons).\n'
        '5. Attendance auto-saves on each chip click (HTMX) — no Save button needed.\n'
        '6. The daily index shows live **%** per class with a green/amber/red color code.'
    ),
    'add_student': (
        '**How to add a student**\n\n'
        '1. Open **Student Information → Students** (`/students/`).\n'
        '2. Click **+ New student** (top right).\n'
        '3. Fill in: Full name, admission number, date of birth, gender, class, programme.\n'
        '4. Save — the student is pre-created with a Submission slot in any open homework and a Record slot for today\'s attendance.\n\n'
        'For many students at once, use **Import Students** → upload a CSV. Download the template first.'
    ),
    'create_exam': (
        '**How to create an exam and enter scores**\n\n'
        '1. Open **Academics → Exams** (`/exams/`).\n'
        '2. Click **+ New exam** — pick exam type (Class Test / Mid-term / End-of-term / Mock), term, class, dates.\n'
        '3. A paper is auto-created for every Subject in your catalogue.\n'
        '4. Click **Enter scores** on any paper → mark sheet opens with one row per student.\n'
        '5. Type the raw score → tab out → row refreshes with %, grade and pass/fail.\n'
        '6. Use the **Absent** checkbox to skip a student.\n'
        '7. When done, change the exam status pill → **Published** to release results to parents.'
    ),
    'publish_results': (
        '**How to publish exam results**\n\n'
        '1. Open **Academics → Exam Results** (`/results/`).\n'
        '2. Click **Open broadsheet** on the exam — review the full matrix.\n'
        '3. Click **Publish** top-right. The exam status flips and parents see the results in `/portal/results/` immediately.\n'
        '4. For each student, click **Open** to see the printable A4 report card.\n'
        '5. Scroll down to add class-teacher remark, head-teacher remark, conduct and promotion status, then **Save remarks** — they appear on the printed report.'
    ),
    'take_homework': (
        '**How to assign and grade homework**\n\n'
        '1. Open **Academics → Homework** (`/homework/`).\n'
        '2. Click **+ New assignment** → fill Subject, Class, Teacher, Due date, Total marks, Instructions.\n'
        '3. On save, a submission slot is auto-created for every active student in that class.\n'
        '4. Open the assignment → change each student\'s status via the dropdown (Pending → Submitted → Late / Missing).\n'
        '5. Type the mark in the Marks column → auto-saves and flips the status to **Graded**.\n'
        '6. The **status pill ▾** at the top controls visibility (Draft / Published / Closed).'
    ),
    'send_sms': (
        '**How to send bulk SMS to parents**\n\n'
        '1. Open **Account Management → Messaging / SMS** (`/messaging/`).\n'
        '2. Click **+ New campaign**.\n'
        '3. Give it a name, pick a template, choose scope: *All parents / One class / Parents with overdue fees / Custom list*.\n'
        '4. Live char counter at the bottom shows SMS parts (1 part = 160 chars).\n'
        '5. Click **Send now** — simulation mode by default; when live Hubtel keys are set in Render env, messages go out through the Hubtel SMS API.'
    ),
    'billing_momo': (
        '**How to collect fees via Mobile Money**\n\n'
        '1. Open **Bills Settings → Billing** (`/billing/`).\n'
        '2. Click **+ Issue invoice** → pick student, term, check the fee items, Save.\n'
        '3. On the invoice detail, click the **Mobile Money** tab.\n'
        '4. Enter phone number (233...), provider (MTN / Vodafone / AirtelTigo), confirm amount → Send.\n'
        '5. The parent gets a USSD prompt. When they confirm, Hubtel posts a callback to `/billing/hubtel/callback/` and a Payment is auto-recorded; the invoice balance updates live.\n'
        '6. In simulation (no keys), use **Confirm as paid** to log it manually.'
    ),
    'build_timetable': (
        '**How to build a weekly timetable**\n\n'
        '1. Open **Academics → Timetable** (`/timetable/`).\n'
        '2. Click **Build / Edit timetable** on a class.\n'
        '3. The grid shows Period rows × Monday–Friday columns, with Break / Lunch rows amber-tinted.\n'
        '4. Click any empty cell → modal opens — pick Subject, Teacher, optional Room → Save. Only that cell refreshes.\n'
        '5. To see a teacher\'s weekly schedule, go to `/timetable/teacher/<id>/`.'
    ),
    'add_fee_item': (
        '**How to add a fee item**\n\n'
        '1. Open **Bills Settings → Fee Items** (`/billing/fee-items/`).\n'
        '2. Click **+ Add fee item** → name, category (Tuition / PTA / ICT / Sports / Books / Feeding / Other), amount in GHS.\n'
        '3. Optionally scope to a specific class.\n'
        '4. Mark **Recurring per term** to make it appear on every new term\'s invoice generator.\n'
        '5. Save. The item is now available when issuing any invoice.'
    ),
    'portal_login': (
        '**How parents/students log into the portal**\n\n'
        'The parent portal lives at `/portal/`. Role gating is automatic:\n\n'
        '• User role = **parent** → portal shows the children linked by `Guardian.email == user.email`.\n'
        '• User role = **student** → portal shows their own profile via `User.student_profile` FK.\n'
        '• Any other role → redirected back to the admin dashboard.\n\n'
        'Parents with multiple children get a dropdown picker in the header to switch between them.'
    ),
    'add_event': (
        '**How to add an event to the calendar**\n\n'
        '1. Open **Main School Settings → Academic Calendar** (`/calendar/`).\n'
        '2. Click **+ New event**.\n'
        '3. Type: Academic / Holiday / Exam / Sports / PTA / Trip / General / Other — each has its own colour.\n'
        '4. For an all-day event, leave the All Day checkbox on. Otherwise set start/end times.\n'
        '5. Target classes: leave empty for school-wide, or pick specific ones.\n'
        '6. Save — the event appears on the month grid, the upcoming-events sidebar, and the dashboard\'s "Coming up" strip.'
    ),
    'navigation': (
        '**Navigating the NISDAS app**\n\n'
        'The sidebar is grouped like this:\n\n'
        '• **Students** — Students, Enquiries & admissions\n'
        '• **Academics** — Attendance, Timetable, Homework, Exams, Results\n'
        '• **Finance** — Fees & billing (invoices, payments, debtors, statements, sibling discount), Accounts (income, expenses, canteen, double-entry ledger, balance sheet, fixed assets, finance reports)\n'
        '• **Operations** — Library, Inventory\n'
        '• **Communication** — News & announcements, Calendar, Messaging / SMS\n'
        '• **Administration** — Staff & HR, Reports & exports, Audit trail, Analytics\n'
        '• **SIONAI** — this assistant\n\n'
        '**School settings**, **Users & roles**, Bulk import and Integrations are on your **profile menu** (click your name at the top right).'
    ),
    'add_staff': (
        '**Add, edit or delete a staff member**\n\n'
        '1. Open **Administration → Staff & HR**.\n'
        '2. Click **+ Add staff**. Enter the name, email, phone, role, department, job title and salary details. '
        'Set a first password if they will sign in (they can also sign in with a one-time SMS code).\n'
        '3. Click any staff row to open their record. Use **Edit** to change details or role, and **Delete** to remove the record.\n\n'
        'Staff who already have payslips cannot be deleted (payroll history has to stay); set their status to **Left** instead. '
        'Deleting a staff record switches off their sign-in.'
    ),
    'assign_classes': (
        '**Assign classes and subjects to a teacher**\n\n'
        '1. Open **Staff & HR** and click the teacher.\n'
        '2. In **Classes & subjects**, tick the classes they are **class teacher** of.\n'
        '3. Under **Subjects taught**, add each class + subject pair (and periods per week).\n'
        '4. Click **Save assignments**.\n\n'
        'Teachers only see the students, attendance and exams of classes they teach or are class teacher of. '
        'The same subject list feeds the timetable generator.'
    ),
    'roles': (
        '**Roles and access**\n\n'
        '• Built-in roles: Super Administrator, Head, Administrator, Bursar, Teacher, Parent, Student.\n'
        '• To **create a new role** (e.g. "Accounts clerk" or "Exams officer"): profile menu → **Users & roles** → **Custom roles** → **+ New role**. '
        'Pick the built-in role it is based on and tick the modules it may open.\n'
        '• To **assign a role**: in **Users & roles** pick the role (built-in or custom) for the account, or edit the staff member in **Staff & HR**.\n'
        '• The **module access** grid there decides what each built-in role can open. Only the Super Administrator can change roles and access.'
    ),
    'scholarship': (
        '**Scholarships and discounts**\n\n'
        '1. Profile menu → **School settings → Fee items**, scroll to **Discounts & scholarships**.\n'
        '2. Pick the student, name the scholarship, choose **Percent** or **Fixed GHS**, enter the value and (optionally) the term.\n'
        '3. Click **Add discount**. It is applied automatically to the student\'s bills when invoices are generated.\n\n'
        'The **list of all students on scholarship** is in **Reports & exports → Students on scholarship** (Excel, PDF or CSV).'
    ),
    'debtors': (
        '**Debtors list**\n\n'
        '1. Open **Finance → Fees & billing** and click **Debtors**.\n'
        '2. Filter by class or term if you need to. Each student shows what was billed, paid and what is still owing.\n'
        '3. Click **Print** for a PDF or **Excel** to download it. **Send reminders** texts every guardian with a balance.\n\n'
        'You can also ask me *"who owes fees?"* for the top balances.'
    ),
    'statement': (
        '**Student fee statement (account history)**\n\n'
        '1. In **Fees & billing**, open any invoice of the student and click **Statement**, or open the student in **Students** and click **Fee statement**.\n'
        '2. You see every bill, scholarship and payment in date order with a running balance.\n'
        '3. Click **Print** for a PDF to hand to the parent.'
    ),
    'edit_payment': (
        '**Edit or delete a payment**\n\n'
        '1. Open **Fees & billing** and click the invoice.\n'
        '2. In **Payments**, click the pencil next to the payment to correct the amount, method, reference or date, or the bin to delete it.\n'
        '3. The invoice balance and status update straight away, and the change is written to the **Audit trail**.'
    ),
    'receipt': (
        '**Receipts**\n\n'
        'Every payment recorded in **Fees & billing** gets a receipt. Open the invoice and click **Receipt** to print it or **Email** to send it. '
        'Guardians also get an SMS and e-mail receipt automatically when a payment is recorded.'
    ),
    'expenses': (
        '**Income and expenses (Accounts)**\n\n'
        '1. Open **Finance → Accounts**.\n'
        '2. First, in **Income & expense types**, create your types (e.g. income: *Uniform sales*; expense: *Student desks*).\n'
        '3. In **Income**, click **+ Add income** to record money received (e.g. from uniform sales).\n'
        '4. In **Expenses**, click **+ Add expense** to record money paid out (e.g. buying student desks).\n'
        '5. **Dashboard** shows income, expenses and net for today, this week, this month, this term and overall, plus expenses by type.\n'
        '6. **Finance reports** groups income or expenses by day, week, month or overall. Print it or download it as Excel or PDF.'
    ),
    'ledger': (
        '**Double-entry books (ledger, trial balance, balance sheet)**\n\n'
        '1. Open **Finance → Accounts → Ledger & balance sheet**.\n'
        '2. Every bill, payment, refund, advance payment, income, expense, transfer, payroll run and fixed asset is posted '
        'automatically as debits and credits. Nothing extra to type.\n'
        '3. **Trial balance** shows each account\'s debit or credit balance and checks the ledger against the bills, student credit and cash books.\n'
        '4. **Balance sheet** shows what the school owns, what it owes and the fund; **Income & expenditure (accrual)** counts fees when billed.\n'
        '5. **Journals** lists every posting. Click **New journal** for adjustments, e.g. paying salaries, PAYE or SSNIT from the bank, or bank charges. Debits must equal credits.\n'
        '6. **Chart of accounts** lets you add or rename accounts. Each bank account, income type, expense type and asset category gets its own account.'
    ),
    'assets': (
        '**Fixed-asset register and depreciation**\n\n'
        '1. Open **Finance → Accounts → Fixed assets**. In **Categories** click **Add common categories** (or make your own with a life in years or a yearly rate).\n'
        '2. In **Asset register** click **Add asset**: name, category, location, custodian, date bought, cost and how it was paid for '
        '(from a school account, on credit, already owned or donated). Each asset gets a tag like FA-00001.\n'
        '3. Each month open **Depreciation**, choose the month and click **Charge depreciation**. It is posted to the ledger.\n'
        '4. When an asset is sold, scrapped or lost, open it and record it under **Sold, scrapped or lost?**. Any gain or loss is worked out for you.\n'
        '5. **Excel** or **Print** gives the register with cost, depreciation and book value.'
    ),
    'siblings': (
        '**Automatic sibling discount**\n\n'
        '1. Open **Finance → Fees & billing → Sibling discount**.\n'
        '2. Add rules, e.g. *2nd child 10%*, *3rd child and later 15% of tuition*. Choose whether the eldest or the child with the highest fees pays full fees.\n'
        '3. Brothers and sisters are found from shared guardian phone numbers or e-mails. For others, give them the same **family code**; '
        'tick **Leave out** for a pupil who should not count.\n'
        '4. The discount is added automatically when bills are generated. To fix bills already made, choose the term and click **Update bills**.'
    ),
    'canteen': (
        '**Canteen money**\n\n'
        '1. Open **Finance → Accounts → Canteen**.\n'
        '2. Click **Record canteen money**: pick the class, the number of pupils who paid and the amount.\n'
        '3. The page shows today, this week and this month, plus totals by day and by class. **Print report** gives a PDF.'
    ),
    'notices': (
        '**Send a notice**\n\n'
        '1. Open **Communication → News & announcements** and click **+ New announcement**.\n'
        '2. Under **Who sees it** choose Everyone, Parents & students, Parents only, Students only, Staff only or specific classes.\n'
        '3. Publish. Families see it in the portal; staff see it on their dashboard. Use the pencil to edit, or the bin to delete.\n\n'
        'For a text message instead, use **Messaging / SMS → New campaign**.'
    ),
    'approve_results': (
        '**Results approval**\n\n'
        '1. The teacher enters scores in **Academics → Exams**, then clicks **Submit for approval**.\n'
        '2. The head (or an administrator) gets a notification, opens the exam and checks the results in **Results**.\n'
        '3. The head clicks **Approve & publish**, which releases the results to parents, or **Send back** with a note.\n\n'
        'Teachers cannot publish results themselves.'
    ),
    'comments': (
        '**Report-card comments (comment bank)**\n\n'
        '• In **Academics → Results**, open a student\'s report and pick Conduct, Attitude, Interest, Class teacher\'s and Headmaster\'s remarks from the ready-made lists, or type your own.\n'
        '• Administrators manage the lists in **School settings → Comment bank**: add, edit, switch off or delete comments in each category.'
    ),
    'enquiries': (
        '**Enquiries**\n\n'
        '1. Open **Students → Enquiries & admissions** and click **+ New enquiry** to record a prospective family.\n'
        '2. Use the status, source and **From / To date** filters to find enquiries, e.g. everything received this month.\n'
        '3. Open an enquiry to log follow-ups, set a screening date, make an offer or enrol the child.'
    ),
    'grade_scale': (
        '**Grading scales**\n\n'
        '1. Profile menu → **School settings → Grading**.\n'
        '2. The **default scale** is used by every class without its own. Add, edit or delete grade types (A1, B2… with mark ranges and remarks).\n'
        '3. To give some classes a different scale (e.g. BECE 1–9 for JHS), click **+ New scale**, add its grade types, then tick the classes that use it.'
    ),
    'academic_setup': (
        '**Academic years, terms, programs and classes**\n\n'
        'Profile menu → **School settings**:\n'
        '• **Academic years & terms** — **+ New academic year**, then **+ Add term** inside it. Click **Make current** on the running term.\n'
        '• **Programs & classes** — **+ New program** (e.g. JHS), then **+ Add class** (e.g. JHS 1A) with capacity, class teacher and grading scale. '
        'Classes and programs with no students can be deleted.'
    ),
    'sms_settings': (
        '**SMS settings and usage**\n\n'
        '• **Sender ID**: profile menu → **School settings → School profile → SMS sender ID** (up to 11 letters, as approved by your SMS provider).\n'
        '• **Usage**: **Messaging / SMS → Usage** shows messages and SMS units sent today, this month, this term and in total, failures, and usage by campaign.'
    ),
    'exports': (
        '**Exports (Excel, PDF, CSV)**\n\n'
        '• **Students → Export**: the student list (filtered by class or program) as Excel or PDF.\n'
        '• **Reports & exports**: every standard report (students, paid fees, debtors, scholarships, attendance, staff, payroll, GES/WAEC returns). Choose Excel, PDF or CSV.\n'
        '• **Accounts → Finance reports**: income and expense reports by day, week, month or overall.'
    ),
}


# ====================================================================
# 2. GES CURRICULUM REFERENCE (Standards-Based Curriculum - SBC, and
#    Common Core Programme - CCP, which NaCCA/GES uses)
# ====================================================================

GES_SUBJECTS = {
    'kg':      ['Numeracy', 'Language and Literacy', 'Our World Our People', 'Creative Arts', 'Physical Development'],
    'primary': ['Mathematics', 'English Language', 'Science', 'Our World Our People',
                'Religious & Moral Education', 'Ghanaian Language', 'Creative Arts', 'Physical Education',
                'Computing / ICT', 'History'],
    'jhs':     ['Mathematics', 'English Language', 'Integrated Science', 'Social Studies',
                'Religious & Moral Education', 'Ghanaian Language', 'French', 'Computing',
                'Career Technology', 'Creative Arts & Design', 'Physical Education'],
}

GES_STRANDS = {
    # Primary / Basic 1-6 — Mathematics
    ('Mathematics', 'primary'): [
        ('Number', ['Count, read and write numbers', 'Place value', 'Operations (add, subtract, multiply, divide)', 'Fractions', 'Money']),
        ('Algebra', ['Patterns and relations', 'Equations']),
        ('Geometry', ['Shape and space', 'Position and transformation']),
        ('Measurement', ['Length', 'Mass', 'Capacity', 'Time', 'Area and perimeter']),
        ('Data', ['Collecting and presenting data', 'Probability']),
    ],
    ('Mathematics', 'jhs'): [
        ('Number', ['Sets and real numbers', 'Fractions, decimals and percentages', 'Ratio and proportion', 'Powers and roots']),
        ('Algebra', ['Algebraic expressions', 'Equations and inequalities', 'Variation', 'Mapping, relations and functions']),
        ('Geometry', ['Angles, lines and polygons', 'Constructions', 'Transformation', 'Trigonometry']),
        ('Measurement', ['Mensuration — area, volume, capacity', 'Scales and bearings']),
        ('Data', ['Statistics', 'Probability']),
    ],
    # English Language
    ('English Language', 'primary'): [
        ('Oral Language', ['Listening comprehension', 'Conversation', 'Rhymes and songs']),
        ('Reading', ['Phonics', 'Vocabulary', 'Comprehension', 'Reading aloud']),
        ('Grammar', ['Nouns', 'Verbs', 'Adjectives', 'Punctuation', 'Sentence types']),
        ('Writing', ['Handwriting', 'Composition', 'Letters', 'Narrative writing']),
        ('Literature', ['Nursery rhymes', 'Short stories', 'Folktales']),
    ],
    ('English Language', 'jhs'): [
        ('Oral Language', ['Discussion and debate', 'Giving talks and speeches']),
        ('Reading', ['Vocabulary building', 'Comprehension strategies', 'Study skills']),
        ('Grammar & Usage', ['Parts of speech', 'Phrases and clauses', 'Tense', 'Direct and indirect speech', 'Active and passive voice']),
        ('Composition', ['Essay types — narrative, descriptive, argumentative, expository', 'Letter writing — formal and informal', 'Articles']),
        ('Literature', ['Prose', 'Poetry', 'Drama']),
    ],
    # Science
    ('Integrated Science', 'jhs'): [
        ('Diversity of Matter', ['Materials and their properties', 'Mixtures and separation', 'Acids, bases and salts', 'Metals and non-metals']),
        ('Cycles', ['Life cycles of plants and animals', 'Water cycle', 'Rock cycle', 'Nutrient cycles']),
        ('Systems', ['Ecosystems and food chains', 'Human body systems — digestive, circulatory, respiratory, reproductive', 'Plant and animal cells']),
        ('Forces and Energy', ['Simple machines', 'Light and sound', 'Electricity and magnetism', 'Heat energy', 'Motion and work']),
        ('Humans and the Environment', ['Health and nutrition', 'Diseases', 'Agriculture and food production', 'Climate change']),
    ],
    ('Science', 'primary'): [
        ('Diversity of Matter', ['Living and non-living things', 'States of matter', 'Soil']),
        ('Cycles', ['Plant life cycle', 'Water cycle', 'Day and night']),
        ('Systems', ['Parts of plants and animals', 'The human body', 'The solar system']),
        ('Forces and Energy', ['Push and pull', 'Light, shadow and sound', 'Magnets', 'Simple circuits']),
        ('Humans and the Environment', ['Personal hygiene', 'Healthy food', 'Caring for the environment', 'Common diseases']),
    ],
    # Social Studies
    ('Social Studies', 'jhs'): [
        ('Environment', ['Our environment', 'Natural disasters', 'Resources of Ghana']),
        ('Governance, Politics & Stability', ['Democracy and good governance', 'Ghana\'s constitution', 'Rights and responsibilities']),
        ('Social & Economic Development', ['Population', 'Agriculture', 'Industry and trade', 'Infrastructure']),
    ],
    ('Our World Our People', 'primary'): [
        ('All About Us', ['My family', 'My school', 'My body', 'My community']),
        ('All Around Us', ['My environment', 'Weather and seasons', 'Our country Ghana']),
        ('Our Beliefs and Values', ['Family values', 'Religious beliefs', 'Festivals']),
        ('Our Nation Ghana', ['National symbols', 'Leaders of Ghana', 'Regions of Ghana']),
        ('My Global Community', ['Africa', 'Other continents']),
    ],
    # RME
    ('Religious & Moral Education', 'primary'): [
        ('God, His Creation and Attributes', ['God the creator', 'God\'s attributes']),
        ('Religious Practices and their Moral Implications', ['Worship', 'Prayer', 'Religious festivals']),
        ('The Family, Authority and Obedience', ['The family', 'Obedience to authority']),
    ],
    ('Religious & Moral Education', 'jhs'): [
        ('God, His Creation and Attributes', ['Attributes of God', 'Creation story']),
        ('Religious Practices', ['Worship', 'Prayer', 'Religious leaders']),
        ('The Family, Values and Moral Life', ['Family values', 'Moral virtues — honesty, respect, discipline']),
    ],
    # Creative Arts
    ('Creative Arts', 'primary'): [
        ('Performing Arts', ['Music', 'Dance', 'Drama']),
        ('Visual Arts', ['Drawing', 'Painting', 'Printing', 'Weaving', 'Modelling']),
    ],
    # Computing / ICT
    ('Computing / ICT', 'primary'): [
        ('Introduction to Computing', ['Parts of a computer', 'Uses of ICT']),
        ('Productivity Tools', ['Word processing', 'Paint program']),
        ('Communication Networks', ['Internet basics', 'Email']),
    ],
    ('Computing', 'jhs'): [
        ('Introduction to Computing', ['History and generations of computers', 'Hardware and software']),
        ('Productivity Tools', ['Word processing', 'Spreadsheets', 'Presentations']),
        ('Communication Networks', ['Internet and email', 'Online safety']),
        ('Programming', ['Introduction to algorithms', 'Flowcharts', 'Scratch / block coding']),
    ],
}

CORE_COMPETENCIES = [
    'Critical Thinking and Problem Solving (CP)',
    'Creativity and Innovation (CI)',
    'Communication and Collaboration (CC)',
    'Cultural Identity and Global Citizenship (CG)',
    'Personal Development and Leadership (PL)',
    'Digital Literacy (DL)',
]


# ====================================================================
# 3. LESSON PLAN GENERATOR (GES format)
# ====================================================================

# Subject-specific pedagogical templates
SUBJECT_TEMPLATES = {
    'Mathematics': {
        'tlms_default': 'Place-value charts, counters, number cards, flashcards, multiplication tables, graph paper, geometric shapes, measuring instruments',
        'intro': 'Begin with a warm-up: mental math drill (5 oral questions on {rpk}). Ask learners to share real-life examples where {sub_strand} is used — shopping, cooking, time, sports. Introduce {indicator} by posing a problem on the board and asking learners to predict the solution method. State the lesson objective clearly.',
        'main':  'Model → Guided Practice → Independent Practice:\n  • I DO: Teacher demonstrates ONE worked example on the board, thinking aloud at each step so learners see the reasoning.\n  • WE DO: Together with the class, work through a second example — learners call out what to do next.\n  • YOU DO (pairs): Learners solve 2-3 similar problems in pairs using {tlms}. Teacher circulates to spot errors.\n  • Group discussion: Two or three pairs come to the board to present their method. Peers ask questions.\n  • Common misconceptions addressed (write them explicitly on the board, cross them out).\n  • Independent practice: Learners solve 4-5 problems silently in their exercise books.',
        'closure': 'Call on 3-4 learners to summarise what they learned in their own words. Do a quick exit ticket: 2 problems on the board — learners write the answers on a slip of paper and submit. Assign 5 exercise book problems as homework from the pupil\'s textbook. Preview next lesson (one sentence).',
        'assess':  'FORMATIVE:\n  • Observation during pair work (checklist: engagement, method accuracy)\n  • Oral questions during Model phase\n  • Exit ticket (2 problems) — gives data on who mastered the indicator\n\nSUMMATIVE (end of week):\n  • Short written test — 5 problems covering this and previous indicators.',
    },
    'English Language': {
        'tlms_default': 'Pictures, flash cards, newspapers, story books, poems, dictionaries, learner charts, audio clips, sentence strips',
        'intro': 'Share a short, lively anecdote related to {sub_strand} to grab attention. Ask open-ended questions: "Have you ever...? What did you notice when...?" Link learners\' responses to the day\'s indicator: {indicator}. Pre-teach 3-5 key vocabulary words on the board with meanings.',
        'main':  'Communicative approach:\n  • TEACHER MODELS the target language use through a short read-aloud or demonstration.\n  • PAIR PRACTICE: Learners practise with a partner using {tlms} — one speaks, the other listens, then swap.\n  • GROUP TASK: Small groups (3-4) complete a structured task (role-play, brainstorm, mini-debate, or paragraph writing) related to {indicator}.\n  • PRESENTATION: 2-3 groups present to the class. Peers listen for specific target features (grammar, vocabulary, pronunciation).\n  • TEACHER FEEDBACK: focused, positive, with ONE clear correction per group.',
        'closure': 'Learners complete 2-sentence written reflections: "Today I learned... I can now..." Collect for marking. Give a short homework task to practise the target language at home (e.g. "write 5 sentences about your family using the adjectives we learned"). Preview next lesson.',
        'assess':  'FORMATIVE:\n  • Oral accuracy during pair work\n  • Participation in group presentations\n  • Written reflections (collected)\n\nSUMMATIVE:\n  • End-of-week dictation + short essay on the week\'s theme.',
    },
    'Integrated Science': {
        'tlms_default': 'Charts, diagrams, real specimens, models, bottles for simple experiments, water, soil, leaves, magnifying glass, bulbs, wires, batteries',
        'intro': 'Hook learners with a demonstration or a "wow" fact related to {sub_strand}. Ask: "What do you think will happen when...?" Elicit predictions. Share the day\'s objective: by the end of the lesson you will be able to {indicator}. Review key vocabulary (chlorophyll, respiration, force — whatever applies).',
        'main':  'Scientific method approach:\n  • OBSERVE: Teacher demonstrates the phenomenon using {tlms}. Learners note what they see in their exercise books.\n  • QUESTION: Learners write 2 questions each about what they observed. Share with partners.\n  • HYPOTHESIS: Groups form a hypothesis to explain the observation.\n  • INVESTIGATE: Groups carry out a simple test or discussion to support/refute their hypothesis.\n  • CONCLUDE: Each group presents findings. Teacher consolidates the scientific explanation on the board with a labelled diagram.\n  • Common misconceptions explicitly addressed.',
        'closure': 'Learners draw and label the key diagram in their exercise books. Three learners share their most important finding. Assign a short home investigation (observe something at home related to the topic). Preview next lesson.',
        'assess':  'FORMATIVE:\n  • Quality of observation notes\n  • Group hypothesis and reasoning\n  • Labelled diagram at the end\n\nSUMMATIVE:\n  • End-of-topic 10-question quiz (5 objective + 5 short answer).',
    },
    'Social Studies': {
        'tlms_default': 'Maps, charts, pictures, newspaper cuttings, Ghana flag, pictures of leaders, cultural artefacts, timeline poster',
        'intro': 'Start with a current-affairs snippet connected to {sub_strand} (read a 3-sentence news item). Ask: "Why do you think this matters?" Bring in learners\' own experiences. Share the day\'s indicator: {indicator}. Write 3 key terms on the board.',
        'main':  'Discussion-led learning:\n  • TEACHER PRESENTS key facts using {tlms} — maps, pictures, simple timeline.\n  • SOCRATIC QUESTIONING: Open-ended questions — "What do you think caused this? What might have happened if...? How is this different from today?"\n  • GROUP ANALYSIS: Small groups analyse a case, scenario or picture; each group reports one insight.\n  • VALUES DISCUSSION: Link content to values — honesty, respect, patriotism, responsibility.\n  • CONSOLIDATION: Teacher draws main points together on the board; learners copy into exercise books.',
        'closure': 'Each learner writes 3 points learned on an exit slip. Call on 3-4 to share aloud. Assign a short reflection to bring back: "Ask someone at home what they know about [topic]". Preview next lesson.',
        'assess':  'FORMATIVE:\n  • Participation in Socratic dialogue\n  • Quality of group analysis\n  • Exit-slip answers\n\nSUMMATIVE:\n  • End-of-week PEE essay (Point, Explain, Example) on a related question.',
    },
    'Religious & Moral Education': {
        'tlms_default': 'Bible, Qur\'an, traditional symbols, pictures of religious leaders, poster of moral values, song lyrics',
        'intro': 'Open with a short prayer or reflection appropriate to the school ethos. Share a brief story or parable linked to {sub_strand}. Ask learners what moral lesson they draw from it. Share the day\'s indicator: {indicator}.',
        'main':  'Story-and-discuss approach:\n  • NARRATIVE: Teacher tells a complete story from Christianity, Islam OR traditional African beliefs that illustrates the indicator.\n  • DISCUSSION: "What did the main character do? Was it right? What would you have done? How does this apply to your life?"\n  • COMPARATIVE: Briefly reference how another faith addresses the same value.\n  • APPLICATION: Pair work — learners list 3 real-life situations where they can apply the moral lesson.\n  • CONSOLIDATION: Teacher writes the key value and 2-3 practical applications on the board.',
        'closure': 'Learners write one personal promise linked to the lesson in their exercise books (e.g., "This week I will..."). Share one aloud if comfortable. Close with a short prayer/reflection.',
        'assess':  'FORMATIVE:\n  • Engagement in discussion\n  • Depth of personal application\n  • Written promises\n\nSUMMATIVE:\n  • End-of-term essay on a chosen moral value.',
    },
    'Creative Arts': {
        'tlms_default': 'Coloured pencils, crayons, paint, brushes, paper, clay, recycled materials, musical instruments, costumes, mirror',
        'intro': 'Show a finished example of the kind of work learners will create today (a drawing, song, dance step, model). Allow brief appreciation. Introduce today\'s focus: {indicator}. Demonstrate the first step at the front.',
        'main':  'Explore → Create → Share:\n  • EXPLORE: Learners experiment freely with {tlms} for 5 minutes (test colours, movements, sounds).\n  • CREATE: Each learner (or small group) creates their own piece guided by the indicator.\n  • TEACHER supports — asking "What are you trying to show?" rather than correcting technique.\n  • GALLERY WALK: Learners display their work; peers walk around and silently appreciate.\n  • SHARE: 3-4 learners talk about their work — what they tried, what they are proud of.',
        'closure': 'Pack away materials together. Each learner notes one technique they learned. Encourage practice at home with simple available materials. Preview next lesson.',
        'assess':  'FORMATIVE:\n  • Effort and experimentation\n  • Final piece against the indicator criteria\n  • Ability to describe their own work\n\nSUMMATIVE:\n  • Portfolio of 3-5 pieces across the term, assessed against a simple rubric.',
    },
}

def _pick_template(subject):
    """Pick the right pedagogical template based on subject (fuzzy match)."""
    s = (subject or '').lower()
    for key in SUBJECT_TEMPLATES:
        if key.lower() in s or any(w in s for w in key.lower().split()):
            return SUBJECT_TEMPLATES[key]
    # Default template for subjects we don\'t have specific templates for
    return {
        'tlms_default': 'Pictures, charts, real objects, exercise books, chalkboard',
        'intro': 'Review the previous lesson on {rpk}. Ask 3 quick recall questions. Introduce today\'s topic ({indicator}) by connecting it to something learners already know. State the lesson objective clearly.',
        'main':  'Teacher-led instruction + guided practice:\n  • Teacher presents the main content using {tlms} — explanation + examples.\n  • Learners ask clarifying questions.\n  • Pair/group work: learners practise the new skill or discuss a scenario.\n  • Teacher circulates to support and extend.\n  • Selected learners share their work with the class.\n  • Teacher consolidates and addresses misconceptions.',
        'closure': 'Summarise the key points. Ask 3-4 learners to say one new thing they learned today. Assign short homework to reinforce. Preview next lesson.',
        'assess':  'FORMATIVE:\n  • Observation during pair/group work\n  • Oral questions\n  • Written class exercise\n\nSUMMATIVE:\n  • Short end-of-week quiz on the indicator.',
    }


def generate_lesson_plan(*, class_name, subject, strand, sub_strand, indicator,
                        week, period, duration='60 min', date='',
                        teacher_name='', core_competencies=None, rpk='', tlms='',
                        activities=None):
    """Generate a GES-format lesson plan with subject-aware pedagogical templates."""
    core_competencies = core_competencies or ['CP', 'CC']
    activities = activities or {}
    tmpl = _pick_template(subject)

    # Use what the teacher typed, or fall back to subject-specific defaults
    effective_tlms = tlms or tmpl['tlms_default']
    fmt_ctx = {
        'rpk': rpk or 'the previous lesson',
        'sub_strand': sub_strand or strand or 'this topic',
        'indicator': indicator or 'the day\'s objective',
        'tlms': effective_tlms,
    }

    def _fill(text):
        try: return text.format(**fmt_ctx)
        except (KeyError, IndexError): return text

    phase1 = activities.get('phase1') or _fill(tmpl['intro'])
    phase2 = activities.get('phase2') or _fill(tmpl['main'])
    phase3 = activities.get('phase3') or _fill(tmpl['closure'])
    assessment = activities.get('assessment') or _fill(tmpl['assess'])

    plan = {
        'school': 'Naylor International S.D.A School',
        'date': date, 'week': week, 'period': period, 'duration': duration,
        'class': class_name, 'subject': subject,
        'strand': strand, 'sub_strand': sub_strand, 'indicator': indicator,
        'core_competencies': core_competencies,
        'teacher': teacher_name,
        'rpk': rpk, 'tlms': tlms,
        'phase1': phase1, 'phase2': phase2, 'phase3': phase3,
        'assessment': assessment,
    }

    # Enrich with free external resources: NaCCa curriculum links,
    # GES/WAEC portals, a Wikipedia background summary and CC-licensed images.
    # All sources are free of charge; failures (no network, source down) are
    # silently swallowed so the core plan still renders.
    try:
        from .curriculum_sources import enrich_for_lesson
        from .images import search_for_lesson
        level = _infer_level_from_class(class_name)
        plan['resources'] = enrich_for_lesson(
            level=level, subject=subject,
            strand=strand, sub_strand=sub_strand, indicator=indicator,
        )
        plan['images'] = search_for_lesson(
            subject=subject, strand=strand, sub_strand=sub_strand,
            indicator=indicator, level=level, n=3,
        )
    except Exception:
        plan['resources'] = {}
        plan['images'] = []

    return plan


def _infer_level_from_class(class_name):
    """Guess KG / Primary / JHS / SHS from a class name like 'JHS 1A' or 'B7'."""
    s = (class_name or '').strip().upper()
    if not s:
        return 'JHS'
    if s.startswith('KG') or 'CRECHE' in s or 'NURSERY' in s:
        return 'KG'
    if s.startswith('JHS') or s.startswith('B7') or s.startswith('B8') or s.startswith('B9') or s.startswith('JUNIOR'):
        return 'JHS'
    if s.startswith('SHS') or s.startswith('S1') or s.startswith('S2') or s.startswith('S3') or s.startswith('SENIOR'):
        return 'SHS'
    if s.startswith('P') or s[:1] == 'B' or 'PRIMARY' in s:
        return 'Primary'
    return 'JHS'


# ====================================================================


# ====================================================================
# 4. STUDENT STUDY HELPERS
# ====================================================================

STUDY_TIPS = {
    'math':    "**Study tips for Mathematics (BECE / WASSCE)**\n\n1. **Master the basics first** — place value, the four operations, fractions and decimals are the foundation.\n2. **Practice daily, not weekly** — 30 minutes every day beats 5 hours on a Saturday.\n3. **Show every step** — WAEC markers reward method marks even when the final answer is wrong.\n4. **Keep a formula notebook** — write every formula you meet in one small exercise book; review on the trotro.\n5. **Do past questions** — work through the last 10 years of BECE / WASSCE maths papers. Patterns repeat.\n6. **Study with a friend** — explaining a problem to someone else is the best test of your own understanding.",

    'english': "**Study tips for English Language**\n\n1. **Read every day** — a newspaper, a short story, a chapter of a novel. Your vocabulary grows automatically.\n2. **Keep a new-words notebook** — write 5 new words a day with meaning and a sentence using it.\n3. **Practise writing essays** — write at least one essay a week. Give it to your teacher to mark.\n4. **Master the 4 essay types** — narrative, descriptive, argumentative, expository.\n5. **Letter-writing format** — commit heading, salutation, body, closing to memory.\n6. **Watch BBC / CNN 15 minutes a day** — exposes you to good spoken English.",

    'science': "**Study tips for Integrated Science / Biology / Chemistry / Physics**\n\n1. **Draw every diagram** — plant cell, eye, digestive system. Label everything. WAEC tests this heavily.\n2. **Memorise key formulas** — F = ma, V = IR, PV = nRT. Write them 10 times each.\n3. **Understand before memorising** — if you know WHY, you can rebuild the facts.\n4. **Do experiments at home** — grow beans in cotton wool, test pH with lemon juice.\n5. **Study the syllabus** — WAEC publishes it online. Tick each topic as you master it.\n6. **Flash cards for vocabulary** — photosynthesis, osmosis, enzymes. 20 minutes a day.",

    'social':  "**Study tips for Social Studies**\n\n1. **Know Ghana's history timeline** — Independence 1957, Republic 1960, 4th Republic 1992.\n2. **Understand the 1992 Constitution** — 3 arms of government, President's powers, the 16 regions.\n3. **Current affairs** — read Graphic / Daily Guide 3 days a week.\n4. **Draw maps** — Ghana's 16 regions, major rivers (Volta, Pra, Densu), capitals.\n5. **Values matter** — honesty, respect, tolerance tested as scenario questions.\n6. **Use PEE paragraphs** — Point · Explain · Example.",

    'rme':     "**Study tips for RME**\n\n1. **Know stories from all 3 faiths** — Christianity, Islam, Traditional.\n2. **Memorise key verses / hadiths** — short quotes drop into essays.\n3. **Moral values** — honesty, obedience, respect for elders, hard work. Give real-life examples.\n4. **Festivals** — know Homowo, Odwira, Damba and their significance.\n5. **Family roles** — father, mother, child, extended family — each has duties.\n6. **Link beliefs to behaviour** — WAEC wants HOW your faith guides what you do.",

    'general': "**General study tips for BECE and WASSCE success**\n\n• **Make a timetable** — allocate time to every subject every week. Weak subjects get MORE time.\n• **Study in short bursts** — 45 min focused work, 10 min break. Repeat.\n• **Sleep 7-8 hours** — your brain files memories at night. No sleep = no learning.\n• **Eat light before studying** — heavy food sends blood to your stomach, not your brain.\n• **Use past questions** — the single most important study tool. Time yourself.\n• **Form a study group** — 3-5 serious friends. Meet twice a week. Teach each other.\n• **Ask when you don't understand** — no question is stupid.\n• **Pray and stay calm** — you've prepared. Trust yourself.",
}


HOMEWORK_HELP = {
    'math_fractions': "**Help with fractions**\n\n• **Same denominator?** Just add or subtract the top numbers. 3/5 + 1/5 = 4/5\n• **Different denominators?** Find the LCM of the bottoms, convert both, then add.\n  Example: 1/2 + 1/3 → LCM of 2 and 3 is 6. So 3/6 + 2/6 = 5/6.\n• **Multiplication:** top × top, bottom × bottom. 2/3 × 4/5 = 8/15.\n• **Division:** flip the second one and multiply. 2/3 ÷ 4/5 = 2/3 × 5/4 = 10/12 = 5/6.",

    'math_algebra': "**Help with simple algebra**\n\n• An equation has an **equals sign** (=). Both sides must balance.\n• Whatever you do to one side, do to the other.\n\nTo solve  2x + 5 = 13:\n  Step 1: Subtract 5 from both sides → 2x = 8\n  Step 2: Divide both sides by 2 → x = 4\n  Check: 2(4) + 5 = 8 + 5 = 13 ✓",

    'english_essay': "**How to structure an essay**\n\nA good essay has **5 paragraphs**:\n1. **Introduction** — state the topic clearly and your main point\n2. **Body paragraph 1** — Point · Explain · Example\n3. **Body paragraph 2** — Point · Explain · Example\n4. **Body paragraph 3** — Point · Explain · Example\n5. **Conclusion** — restate your main point, give a final thought\n\nUse linking words: **Firstly, Secondly, Furthermore, However, In conclusion**.",

    'english_letter': "**How to write an informal letter**\n\n• Your address (top right)\n• Date (below address)\n• Dear [Name], (salutation)\n• Opening paragraph — ask how they are, mention reason for writing\n• Body — 2-3 paragraphs on the topic\n• Closing — send greetings, say goodbye\n• Yours sincerely, / Your friend,\n• [Your name]",

    'science_cells': "**Help with cells — plant vs animal**\n\n**Both** have: cell membrane, cytoplasm, nucleus, mitochondria.\n\n**Plant cell also has:**\n• **Cell wall** (rigid outer layer, made of cellulose)\n• **Chloroplasts** (contain chlorophyll — for photosynthesis)\n• **Large central vacuole** (stores water)\n\n**Animal cell** has lysosomes which plant cells usually do not.",

    'science_photo': "**Photosynthesis — the equation**\n\nCarbon dioxide + Water  →  (sunlight + chlorophyll) →  Glucose + Oxygen\n\n6CO₂ + 6H₂O → C₆H₁₂O₆ + 6O₂\n\n**Where:** in the chloroplasts of green plant cells.\n**Why it matters:** plants make their own food AND release the oxygen we breathe.",
}


PAST_QUESTIONS = {
    'bece':   "**BECE Past Question Resources (NaCCA / WAEC)**\n\nThe BECE is written in June each year. Download real past papers at:\n• **WAEC Ghana official**: waecgh.org (past questions section)\n• Core subjects: English, Maths, Integrated Science, Social Studies, RME, Ghanaian Language, French, BDT, ICT\n\n**My study plan for BECE candidates:**\n1. Term 1 — finish the syllabus with your teacher.\n2. Term 2 — revise every topic, start weekly timed past-question practice.\n3. Term 3 — mock exams. Do a full paper every weekend.\n\nAsk me any specific past-question topic by subject — e.g. 'BECE Math 2024 question 3 on fractions'.",

    'wassce': "**WASSCE Past Question Resources (SHS)**\n\nWASSCE is written in May/June and November. Download from:\n• **WAEC Ghana**: waecgh.org\n• **MyJoyOnline / Modern Ghana education sections**\n\n**My WASSCE strategy:**\n• **Core subjects** — do at least 10 years of past questions.\n• **Electives** — focus on big recurring topics. Chemistry: acids/bases, electrochem. Biology: cells, genetics. Physics: mechanics, electricity.\n• **Essay questions** — practise under timed conditions. 45 min per essay.\n• **Objective** — eliminate wrong answers first. Never leave blank; a guess has a 1 in 4 chance.",
}
