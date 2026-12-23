"""API routes — mounted at /api/v1/."""
from django.http import JsonResponse
from django.urls import path, include, re_path
from rest_framework.routers import DefaultRouter


def api_not_found(request, *args, **kwargs):
    return JsonResponse({'detail': 'This feature is not on the server yet. Restart NISDAS (double-click '
                                   '"Start NISDAS") so the server loads the latest update.',
                         'code': 'not_found'}, status=404)

from rest_framework_simplejwt.views import TokenRefreshView

from api.views.auth import LoginView, MeView, LogoutView, OtpLoginSendView, OtpLoginVerifyView, PasswordResetRequestView, PasswordResetConfirmView, AcceptPolicyView
from api.views.admin_ops import BackupStatusView, SecurityReportView, SystemInfoView
from api.views.reports_rbac import MyAccessView
from api.views.data_requests import DataSubjectRequestView
from api.views.dashboard import DashboardSummaryView, DashboardAnalyticsView
from api.views.analytics_dash import DashboardMetaView, DashboardSectionView
from api.views.ops import TerminalResultsView, TerminalRemarkView, CampaignPreviewView, CampaignSendView, AttendanceRegisterView, AttendanceSummaryView, PaperScoresView, InvoicePayView, BillingSummaryView, AnalyticsOverviewView, BulkInvoiceView, MomoCollectView, InvoiceReceiptView, HubtelCallbackView, AuditLogView, FeeReminderView
from api.views.portal import (
    PortalChildrenView, PortalPayView, PortalHomeworkSubmitView,
    PortalQuizDetailView, PortalQuizSubmitView,
)
from api.views.admissions import EnquiryOfferView
from api.views.integrations import (
    IntegrationListView, IntegrationDetailView, IntegrationTestView, IntegrationPreviewView,
    IntegrationSubmitView, IntegrationSubmissionListView, BankStatementImportView,
)
from api.views.push import PushKeyView, PushSubscribeView, PushUnsubscribeView, PushStatusView, PushTestView
from api.views.imports import StudentImportView
from api.views.students_extra import (
    StudentPhotoView, StudentHistoryView, RolloverView, IdCardsView, DisciplineViewSet,
)
from api.views.timetable import (
    SubjectLoadViewSet, SubstitutionViewSet, TimetableGenerateView, TimetableClashView,
    FreeTeachersView, CoverPlanView,
)
from api.views.system import HealthView, SystemStatusView, BackupListView, BackupDownloadView
from api.views.exports import ExportView, ReportBuilderView
from api.views.statements import DebtorsView, StudentStatementView
from api.views.smsusage import SmsUsageView
from api.views.documents import (
    TerminalReportCardView,
    InvoicePDFView, InvoicePdfEmailView, StudentReportCardPDFView,
    ExamReportCardsPDFView, ExamReportCardsEmailView,
)
from api.views.payroll import (
    PayrollProcessView, PayslipPDFView, MyPayslipsView, PayrollRunPayslipsPDFView, PayrollRunEmailView,
)
from api.views.intake import (
    ImportCapabilitiesView, ImportPreviewView, ImportCommitView,
    StudentDocumentsView, StudentDocumentDetailView, StudentDocumentDownloadView,
)
from api.views.users import (
    UserAdminView, UserAdminDetailView, RoleAccessView, MyProfileView,
    CustomRoleView, CustomRoleDetailView,
)
from api.views.finance import (
    IncomeTypeViewSet, ExpenseTypeViewSet, IncomeViewSet, ExpenseViewSet, CanteenViewSet,
    FinanceSummaryView, FinanceReportView, FinanceEntriesExportView, CanteenReportView,
)
from api.views.ledger import (
    AssetCategoryViewSet, BalanceSheetView, DepreciationView, FamilyLinkView, FixedAssetViewSet, GLAccountViewSet,
    GLRebuildView, JournalViewSet, ProfitLossView, SiblingRuleViewSet, SiblingsView, TrialBalanceView,
)
from api.views.finance_extra import (
    InvoiceCancelView, InvoiceApplyCreditView, PaymentRefundView, PaymentReceiptPDFView, StudentCreditView,
    StudentFeeItemViewSet, StudentFeeItemBulkView, FeeInstallmentViewSet, LateFeeRuleViewSet, LateFeeApplyView,
    CollectionsReportView, FinanceAccountViewSet, CashBookView, TransferViewSet, ReconciliationViewSet,
    SupplierViewSet, ExpenseDecisionView, ExpenseReceiptView, BudgetViewSet, BudgetReportView,
    IncomeStatementView, FinanceSettingsView,
)
from api.views.public import PublicSiteView, PublicApplyView, PublicOtpSendView, PublicOtpVerifyView, PublicStatusView, PublicAnnouncementListView, PublicAnnouncementDetailView, PublicAnnouncementRSSView
from api.views.alerts import AlertSubscribeView, AlertVerifyView, AlertUnsubscribeView
from api.views.ai import (
    ChatView, SuggestionsView, LessonPlanGenerateView, CurriculumView,
    LessonPlanRegenerateView, LessonPlanStreamView, LessonAnalyticsView, LessonPlanExportView,
    LessonPlanMaterialPatchView,
    LessonResourcesView, LessonImagesView, LLMStatusView, SionaiAskView, WorkflowsView, WorkflowFireView,
    PromptSnippetsView, TeacherAIProfileView,
    AIHubView, AIHubRouteView,
)
from api.views.resources import (
    SchoolProfileViewSet, CampusViewSet, AcademicYearViewSet, TermViewSet, ProgramViewSet,
    SchoolClassViewSet, GradeTypeViewSet, GradeScaleViewSet,
    UserViewSet,
    StudentViewSet, GuardianViewSet,
    FeeItemViewSet, FeeDiscountViewSet, InvoiceViewSet, PaymentViewSet,
    ExamTypeViewSet, ExamViewSet, ExamPaperViewSet, ScoreViewSet,
    SubjectViewSet, PeriodViewSet, LessonViewSet,
    AttendanceSessionViewSet, AttendanceRecordViewSet,
    AssignmentViewSet, SubmissionViewSet,
    AnnouncementViewSet,
    EventViewSet,
    SmsTemplateViewSet, SmsCampaignViewSet, SmsMessageViewSet, NotificationViewSet, EmailLogViewSet,
    ReportRemarkViewSet,
    EnquiryViewSet, VisitorLogViewSet,
    DepartmentViewSet, StaffProfileViewSet, LeaveRequestViewSet, PayrollRunViewSet,
    LibraryBookViewSet, InventoryItemViewSet,
    LibraryLoanViewSet, StockMovementViewSet,
    TransportRouteViewSet, TransportAssignmentViewSet, BoardingHouseViewSet, BoardingAllocationViewSet,
    PayslipViewSet, QuizViewSet, QuizAttemptViewSet, EnquiryDocumentViewSet,
    ConversationViewSet, MessageViewSet, LessonPlanViewSet, CommentTemplateViewSet,
)


router = DefaultRouter()

# School settings
router.register(r'school-profile', SchoolProfileViewSet)
router.register(r'campuses', CampusViewSet)
router.register(r'academic-years', AcademicYearViewSet)
router.register(r'terms', TermViewSet)
router.register(r'programs', ProgramViewSet)
router.register(r'classes', SchoolClassViewSet)
router.register(r'grades', GradeTypeViewSet)
router.register(r'grade-scales', GradeScaleViewSet)

# Users
router.register(r'users', UserViewSet)

# Students
router.register(r'students', StudentViewSet)
router.register(r'guardians', GuardianViewSet)
router.register(r'discipline', DisciplineViewSet, basename='discipline')

# Billing
router.register(r'fee-items', FeeItemViewSet)
router.register(r'fee-discounts', FeeDiscountViewSet)
router.register(r'invoices', InvoiceViewSet)
router.register(r'payments', PaymentViewSet)
router.register(r'student-fee-items', StudentFeeItemViewSet)
router.register(r'fee-installments', FeeInstallmentViewSet)
router.register(r'late-fee-rules', LateFeeRuleViewSet)

# Accounts (non-fee income, expenses, canteen)
router.register(r'finance/income-types', IncomeTypeViewSet)
router.register(r'finance/expense-types', ExpenseTypeViewSet)
router.register(r'finance/income', IncomeViewSet)
router.register(r'finance/expenses', ExpenseViewSet)
router.register(r'finance/canteen', CanteenViewSet)
router.register(r'finance/accounts', FinanceAccountViewSet)
router.register(r'finance/transfers', TransferViewSet)
router.register(r'finance/reconciliations', ReconciliationViewSet)
router.register(r'finance/suppliers', SupplierViewSet)
router.register(r'finance/budgets', BudgetViewSet)
router.register(r'finance/gl/accounts', GLAccountViewSet, basename='gl-account')
router.register(r'finance/gl/journals', JournalViewSet, basename='gl-journal')
router.register(r'finance/asset-categories', AssetCategoryViewSet)
router.register(r'finance/assets', FixedAssetViewSet)
router.register(r'billing/sibling-rules', SiblingRuleViewSet)

# Exams
router.register(r'exam-types', ExamTypeViewSet)
router.register(r'exams', ExamViewSet)
router.register(r'exam-papers', ExamPaperViewSet)
router.register(r'scores', ScoreViewSet)

# Timetable
router.register(r'subjects', SubjectViewSet)
router.register(r'periods', PeriodViewSet)
router.register(r'lessons', LessonViewSet)
router.register(r'subject-loads', SubjectLoadViewSet)
router.register(r'substitutions', SubstitutionViewSet)

# Attendance
router.register(r'attendance-sessions', AttendanceSessionViewSet)
router.register(r'attendance-records', AttendanceRecordViewSet)

# Homework
router.register(r'assignments', AssignmentViewSet)
router.register(r'submissions', SubmissionViewSet)
router.register(r'quizzes', QuizViewSet)
router.register(r'quiz-attempts', QuizAttemptViewSet, basename='quizattempt')

# News & calendar
router.register(r'announcements', AnnouncementViewSet)
router.register(r'events', EventViewSet)

# Messaging
router.register(r'sms-templates', SmsTemplateViewSet)
router.register(r'sms-campaigns', SmsCampaignViewSet)
router.register(r'sms-messages', SmsMessageViewSet)
router.register(r'notifications', NotificationViewSet, basename='notification')
router.register(r'email-logs', EmailLogViewSet)

# Results
router.register(r'report-remarks', ReportRemarkViewSet)
router.register(r'comment-bank', CommentTemplateViewSet)

# Enquiries
router.register(r'enquiries', EnquiryViewSet)
router.register(r'enquiry-documents', EnquiryDocumentViewSet)
router.register(r'visitors', VisitorLogViewSet)

# HR
router.register(r'departments', DepartmentViewSet)
router.register(r'staff', StaffProfileViewSet)
router.register(r'leave-requests', LeaveRequestViewSet)
router.register(r'payroll-runs', PayrollRunViewSet)
router.register(r'payslips', PayslipViewSet)

# School operations
router.register(r'library-books', LibraryBookViewSet)
router.register(r'inventory-items', InventoryItemViewSet)
router.register(r'library-loans', LibraryLoanViewSet)
router.register(r'stock-movements', StockMovementViewSet)
router.register(r'transport-routes', TransportRouteViewSet)
router.register(r'transport-assignments', TransportAssignmentViewSet)
router.register(r'boarding-houses', BoardingHouseViewSet)
router.register(r'boarding-allocations', BoardingAllocationViewSet)

# AI assistant
router.register(r'ai/conversations', ConversationViewSet, basename='conversation')
router.register(r'ai/messages', MessageViewSet)
router.register(r'ai/lesson-plans', LessonPlanViewSet, basename='lessonplan')


urlpatterns = [
    # Auth
    path('auth/login/', LoginView.as_view(), name='api_login'),
    path('auth/otp/send/', OtpLoginSendView.as_view(), name='api_otp_login_send'),
    path('auth/otp/verify/', OtpLoginVerifyView.as_view(), name='api_otp_login_verify'),
    path('auth/logout/', LogoutView.as_view(), name='api_logout'),
    path('auth/password-reset/', PasswordResetRequestView.as_view(), name='api_password_reset'),
    path('auth/password-reset/confirm/', PasswordResetConfirmView.as_view(), name='api_password_reset_confirm'),
    path('ops/backups/',  BackupStatusView.as_view(),   name='api_ops_backups'),
    path('ops/security/', SecurityReportView.as_view(), name='api_ops_security'),
    path('ops/system/',   SystemInfoView.as_view(),     name='api_ops_system'),
    path('auth/accept-policy/', AcceptPolicyView.as_view(), name='api_accept_policy'),
    # ─── TOTP 2FA ───
    path('auth/totp/status/',   __import__('api.views.totp', fromlist=['TotpStatusView']).TotpStatusView.as_view(),   name='api_totp_status'),
    path('auth/totp/setup/',    __import__('api.views.totp', fromlist=['TotpSetupView']).TotpSetupView.as_view(),     name='api_totp_setup'),
    path('auth/totp/confirm/',  __import__('api.views.totp', fromlist=['TotpConfirmView']).TotpConfirmView.as_view(), name='api_totp_confirm'),
    path('auth/totp/disable/',  __import__('api.views.totp', fromlist=['TotpDisableView']).TotpDisableView.as_view(), name='api_totp_disable'),
    path('auth/totp/recovery/regen/', __import__('api.views.totp', fromlist=['TotpRegenRecoveryView']).TotpRegenRecoveryView.as_view(), name='api_totp_regen'),
    path('auth/totp/verify/',   __import__('api.views.totp', fromlist=['TotpLoginVerifyView']).TotpLoginVerifyView.as_view(), name='api_totp_login_verify'),
    path('auth/totp/preauth-setup/',   __import__('api.views.totp', fromlist=['TotpPreauthSetupView']).TotpPreauthSetupView.as_view(),   name='api_totp_preauth_setup'),
    path('auth/totp/preauth-confirm/', __import__('api.views.totp', fromlist=['TotpPreauthConfirmView']).TotpPreauthConfirmView.as_view(), name='api_totp_preauth_confirm'),
    path('auth/totp/admin-reset/<int:pk>/', __import__('api.views.totp', fromlist=['TotpAdminResetView']).TotpAdminResetView.as_view(), name='api_totp_admin_reset'),
    path('auth/my-access/', MyAccessView.as_view(), name='api_my_access'),
    path('public/data-request/', DataSubjectRequestView.as_view(), name='api_public_data_request'),
    path('import/capabilities/', ImportCapabilitiesView.as_view(), name='api_import_caps'),
    path('import/preview/', ImportPreviewView.as_view(), name='api_import_preview'),
    path('import/commit/', ImportCommitView.as_view(), name='api_import_commit'),
    path('students/rollover/', RolloverView.as_view(), name='api_student_rollover'),
    path('students/id-cards/', IdCardsView.as_view(), name='api_student_id_cards'),
    path('students/<int:pk>/photo/', StudentPhotoView.as_view(), name='api_student_photo'),
    path('students/<int:pk>/history/', StudentHistoryView.as_view(), name='api_student_history'),
    path('students/<int:pk>/documents/', StudentDocumentsView.as_view(), name='api_student_docs'),
    path('student-documents/<int:pk>/download/', StudentDocumentDownloadView.as_view(), name='api_student_doc_download'),
    path('student-documents/<int:pk>/', StudentDocumentDetailView.as_view(), name='api_student_doc'),
    path('users/manage/', UserAdminView.as_view(), name='api_users_admin'),
    path('users/manage/<int:pk>/', UserAdminDetailView.as_view(), name='api_users_admin_detail'),
    path('users/role-access/', RoleAccessView.as_view(), name='api_role_access'),
    path('users/custom-roles/', CustomRoleView.as_view(), name='api_custom_roles'),
    path('users/custom-roles/<int:pk>/', CustomRoleDetailView.as_view(), name='api_custom_role'),
    path('finance/summary/', FinanceSummaryView.as_view(), name='api_finance_summary'),
    path('finance/report/', FinanceReportView.as_view(), name='api_finance_report'),
    path('finance/canteen-report/', CanteenReportView.as_view(), name='api_canteen_report'),
    path('finance/export/<str:kind>/', FinanceEntriesExportView.as_view(), name='api_finance_export'),
    path('finance/accounts/<int:pk>/book/', CashBookView.as_view(), name='api_finance_cash_book'),
    path('finance/expenses/<int:pk>/decision/', ExpenseDecisionView.as_view(), name='api_expense_decision'),
    path('finance/expenses/<int:pk>/receipt/', ExpenseReceiptView.as_view(), name='api_expense_receipt'),
    path('finance/budget-report/', BudgetReportView.as_view(), name='api_budget_report'),
    path('finance/statement/', IncomeStatementView.as_view(), name='api_finance_statement'),
    path('finance/settings/', FinanceSettingsView.as_view(), name='api_finance_settings'),
    path('finance/gl/trial-balance/', TrialBalanceView.as_view(), name='api_gl_trial_balance'),
    path('finance/gl/balance-sheet/', BalanceSheetView.as_view(), name='api_gl_balance_sheet'),
    path('finance/gl/profit-loss/', ProfitLossView.as_view(), name='api_gl_profit_loss'),
    path('finance/gl/rebuild/', GLRebuildView.as_view(), name='api_gl_rebuild'),
    path('finance/depreciation/', DepreciationView.as_view(), name='api_depreciation'),
    path('finance/depreciation/<int:pk>/', DepreciationView.as_view(), name='api_depreciation_undo'),
    path('billing/siblings/', SiblingsView.as_view(), name='api_siblings'),
    path('billing/siblings/link/', FamilyLinkView.as_view(), name='api_siblings_link'),
    path('invoices/<int:pk>/cancel/', InvoiceCancelView.as_view(), name='api_invoice_cancel'),
    path('invoices/<int:pk>/apply-credit/', InvoiceApplyCreditView.as_view(), name='api_invoice_apply_credit'),
    path('payments/<int:pk>/refund/', PaymentRefundView.as_view(), name='api_payment_refund'),
    path('payments/<int:pk>/receipt/', PaymentReceiptPDFView.as_view(), name='api_payment_receipt'),
    path('students/<int:pk>/credit/', StudentCreditView.as_view(), name='api_student_credit'),
    path('student-fee-items/bulk/', StudentFeeItemBulkView.as_view(), name='api_student_fee_items_bulk'),
    path('billing/late-fees/', LateFeeApplyView.as_view(), name='api_late_fees'),
    path('billing/collections/', CollectionsReportView.as_view(), name='api_billing_collections'),
    path('auth/profile/', MyProfileView.as_view(), name='api_my_profile'),
    path('auth/me/', MeView.as_view(), name='api_me'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='api_refresh'),

    # Module operations
    path('attendance/register/', AttendanceRegisterView.as_view(), name='api_att_register'),
    path('attendance/summary/', AttendanceSummaryView.as_view(), name='api_att_summary'),
    path('exam-papers/<int:pk>/scores/', PaperScoresView.as_view(), name='api_paper_scores'),
    path('invoices/<int:pk>/pay/', InvoicePayView.as_view(), name='api_invoice_pay'),
    path('invoices/<int:pk>/receipt/', InvoiceReceiptView.as_view(), name='api_invoice_receipt'),
    path('invoices/<int:pk>/pdf/', InvoicePDFView.as_view(), name='api_invoice_pdf'),
    path('invoices/<int:pk>/email/', InvoicePdfEmailView.as_view(), name='api_invoice_email'),
    path('exams/<int:pk>/report-cards.pdf/', ExamReportCardsPDFView.as_view(), name='api_exam_report_cards_pdf'),
    path('exams/<int:pk>/report-cards/email/', ExamReportCardsEmailView.as_view(), name='api_exam_report_cards_email'),
    path('results/report-card/<int:student_id>/pdf/', StudentReportCardPDFView.as_view(), name='api_student_report_card_pdf'),
    path('billing/bulk/', BulkInvoiceView.as_view(), name='api_billing_bulk'),
    path('billing/momo/', MomoCollectView.as_view(), name='api_billing_momo'),
    path('billing/hubtel/callback/', HubtelCallbackView.as_view(), name='api_hubtel_callback'),
    path('billing/summary/', BillingSummaryView.as_view(), name='api_billing_summary'),
    path('billing/debtors/', DebtorsView.as_view(), name='api_billing_debtors'),
    path('students/<int:pk>/statement/', StudentStatementView.as_view(), name='api_student_statement'),
    path('messaging/usage/', SmsUsageView.as_view(), name='api_sms_usage'),
    path('billing/reminders/', FeeReminderView.as_view(), name='api_billing_reminders'),
    path('payroll-runs/process/', PayrollProcessView.as_view(), name='api_payroll_process'),
    path('payroll-runs/<int:pk>/payslips.pdf/', PayrollRunPayslipsPDFView.as_view(), name='api_payroll_payslips_pdf'),
    path('payroll-runs/<int:pk>/payslips/email/', PayrollRunEmailView.as_view(), name='api_payroll_payslips_email'),
    path('payslips/mine/', MyPayslipsView.as_view(), name='api_my_payslips'),
    path('payslips/<int:pk>/pdf/', PayslipPDFView.as_view(), name='api_payslip_pdf'),
    path('audit/', AuditLogView.as_view(), name='api_audit_log'),
    path('results/terminal/', TerminalResultsView.as_view(), name='api_terminal_results'),
    path('results/terminal/report-cards/', TerminalReportCardView.as_view(), name='api_terminal_report_cards'),
    path('results/terminal/remark/', TerminalRemarkView.as_view(), name='api_terminal_remark'),
    path('analytics/overview/', AnalyticsOverviewView.as_view(), name='api_analytics_overview'),
    path('analytics/dashboard/', DashboardMetaView.as_view(), name='api_analytics_dashboard'),
    path('analytics/dashboard/<slug:section>/', DashboardSectionView.as_view(), name='api_analytics_dashboard_section'),
    path('sms-campaigns/<int:pk>/preview/', CampaignPreviewView.as_view(), name='api_campaign_preview'),
    path('sms-campaigns/<int:pk>/send/', CampaignSendView.as_view(), name='api_campaign_send'),

    # Public website (anonymous)
    path('public/site/', PublicSiteView.as_view(), name='api_public_site'),
    path('public/apply/', PublicApplyView.as_view(), name='api_public_apply'),
    path('public/apply/otp/send/', PublicOtpSendView.as_view(), name='api_public_otp_send'),
    path('public/apply/otp/verify/', PublicOtpVerifyView.as_view(), name='api_public_otp_verify'),
    path('public/apply/status/', PublicStatusView.as_view(), name='api_public_status'),
    path('public/announcements/', PublicAnnouncementListView.as_view(), name='api_public_announcements'),
    path('public/announcements/<int:pk>/', PublicAnnouncementDetailView.as_view(), name='api_public_announcement_detail'),
    path('public/announcements.rss', PublicAnnouncementRSSView.as_view(), name='api_public_announcements_rss'),
    path('public/alerts/subscribe/', AlertSubscribeView.as_view(), name='api_public_alerts_subscribe'),
    path('public/alerts/verify/',    AlertVerifyView.as_view(),    name='api_public_alerts_verify'),
    path('public/alerts/unsubscribe/<str:token>/', AlertUnsubscribeView.as_view(), name='api_public_alerts_unsubscribe'),

    # SIONAI assistant
    path('ai/chat/', ChatView.as_view(), name='api_ai_chat'),
    path('ai/suggestions/', SuggestionsView.as_view(), name='api_ai_suggestions'),
    path('ai/lesson-plan/generate/', LessonPlanGenerateView.as_view(), name='api_ai_lesson_generate'),
    path('ai/lesson-plan/resources/', LessonResourcesView.as_view(), name='api_ai_lesson_resources'),
    path('ai/lesson-plan/images/', LessonImagesView.as_view(), name='api_ai_lesson_images'),
    path('ai/llm-status/', LLMStatusView.as_view(), name='api_ai_llm_status'),
    path('ai/ask/', SionaiAskView.as_view(), name='api_ai_ask'),
    path('ai/workflows/', WorkflowsView.as_view(), name='api_ai_workflows'),
    path('ai/workflows/fire/', WorkflowFireView.as_view(), name='api_ai_workflow_fire'),
    path('ai/lesson-plan/<int:pk>/regenerate/', LessonPlanRegenerateView.as_view(), name='api_ai_lesson_regenerate'),
    path('ai/lesson-plan/stream/', LessonPlanStreamView.as_view(), name='api_ai_lesson_stream'),
    path('ai/lesson/analytics/', LessonAnalyticsView.as_view(), name='api_ai_lesson_analytics'),
    path('ai/lesson-plan/<int:pk>/export/<str:fmt>/', LessonPlanExportView.as_view(), name='api_ai_lesson_export'),
    path('ai/lesson-plan/<int:pk>/materials/', LessonPlanMaterialPatchView.as_view(), name='api_ai_lesson_patch'),
    path('ai/prompt-snippets/', PromptSnippetsView.as_view(), name='api_ai_prompt_snippets'),
    path('ai/teacher-profile/', TeacherAIProfileView.as_view(), name='api_ai_teacher_profile'),
    path('ai/hub/', AIHubView.as_view(), name='api_ai_hub'),
    path('ai/hub/route/', AIHubRouteView.as_view(), name='api_ai_hub_route'),
    path('ai/curriculum/', CurriculumView.as_view(), name='api_ai_curriculum'),

    # Dashboard summary
    path('dashboard/summary/', DashboardSummaryView.as_view(), name='api_dashboard'),
    path('dashboard/analytics/', DashboardAnalyticsView.as_view(), name='api_dashboard_analytics'),

    # Parent / student portal
    path('portal/children/', PortalChildrenView.as_view(), name='api_portal_children'),
    path('portal/pay/', PortalPayView.as_view(), name='api_portal_pay'),
    path('portal/homework/submit/', PortalHomeworkSubmitView.as_view(), name='api_portal_homework_submit'),
    path('portal/quizzes/<int:pk>/', PortalQuizDetailView.as_view(), name='api_portal_quiz_detail'),
    path('portal/quizzes/<int:pk>/submit/', PortalQuizSubmitView.as_view(), name='api_portal_quiz_submit'),
    path('enquiries/<int:pk>/offer/', EnquiryOfferView.as_view(), name='api_enquiry_offer'),

    # Bulk data import
    path('import/students/', StudentImportView.as_view(), name='api_import_students'),

    # Standard reports / CSV exports
    path('exports/builder/', ReportBuilderView.as_view(), name='api_export_builder'),
    path('exports/<str:kind>/', ExportView.as_view(), name='api_export'),

    # External integrations
    path('integrations/', IntegrationListView.as_view(), name='api_integrations'),
    path('integrations/<int:pk>/', IntegrationDetailView.as_view(), name='api_integration_detail'),
    path('integrations/<int:pk>/test/', IntegrationTestView.as_view(), name='api_integration_test'),
    path('integrations/<int:pk>/preview/', IntegrationPreviewView.as_view(), name='api_integration_preview'),
    path('integrations/<int:pk>/submit/', IntegrationSubmitView.as_view(), name='api_integration_submit'),
    path('integrations/submissions/', IntegrationSubmissionListView.as_view(), name='api_integration_submissions'),
    path('integrations/<int:pk>/submissions/', IntegrationSubmissionListView.as_view(), name='api_integration_submissions_for'),
    path('integrations/bank/import/', BankStatementImportView.as_view(), name='api_bank_import'),

    # Web Push (VAPID)
    path('push/key/', PushKeyView.as_view(), name='api_push_key'),
    path('push/subscribe/', PushSubscribeView.as_view(), name='api_push_subscribe'),
    path('push/unsubscribe/', PushUnsubscribeView.as_view(), name='api_push_unsubscribe'),
    path('push/status/', PushStatusView.as_view(), name='api_push_status'),
    path('push/test/', PushTestView.as_view(), name='api_push_test'),

    # Timetable generator, clashes and cover
    path('timetable/generate/', TimetableGenerateView.as_view(), name='api_tt_generate'),
    path('timetable/clashes/', TimetableClashView.as_view(), name='api_tt_clashes'),
    path('timetable/free-teachers/', FreeTeachersView.as_view(), name='api_tt_free_teachers'),
    path('timetable/cover/', CoverPlanView.as_view(), name='api_tt_cover'),

    # Health, system status and backups
    path('health/', HealthView.as_view(), name='api_health'),
    path('system/status/', SystemStatusView.as_view(), name='api_system_status'),
    path('system/backups/', BackupListView.as_view(), name='api_system_backups'),
    path('system/backups/<str:name>/download/', BackupDownloadView.as_view(), name='api_system_backup_download'),

    # Everything else via router
    path('', include(router.urls)),

    # Unknown API address: a short JSON answer, never Django's HTML debug page
    re_path(r'^.*$', api_not_found, name='api_not_found'),
]


# ── Least privilege: every API view also checks the access grid ──
# (see api.permissions.ModuleGate). Done here, once, so a new view cannot
# forget it.
def _add_module_gate(patterns):
    from django.urls import URLResolver
    from api.permissions import ModuleGate
    for p in patterns:
        if isinstance(p, URLResolver):
            _add_module_gate(p.url_patterns)
            continue
        cls = getattr(p.callback, 'cls', None) or getattr(p.callback, 'view_class', None)
        if cls is None or not hasattr(cls, 'permission_classes'):
            continue
        perms = tuple(cls.permission_classes)
        if ModuleGate not in perms:
            cls.permission_classes = perms + (ModuleGate,)


_add_module_gate(urlpatterns)
