"""Email, SMS and in-app notification triggers."""
import base64
from django.core.mail import EmailMessage
from django.utils import timezone

from api.jobs import enqueue
from messaging.models import EmailLog, Notification


def send_email_now(to, subject, body, kind='general', attachments=None):
    recipients = [to] if isinstance(to, str) else [x for x in (to or []) if x]
    log = EmailLog.objects.create(to_email=', '.join(recipients)[:500], subject=subject[:200], body=body, kind=kind, status='queued')
    if not recipients:
        log.status = 'failed'; log.error = 'No email recipient.'; log.save(update_fields=['status', 'error'])
        return log
    try:
        msg = EmailMessage(subject=subject, body=body, to=recipients)
        for filename, content, mimetype in (attachments or []):
            msg.attach(filename, content, mimetype)
        msg.send(fail_silently=False)
        log.status = 'sent'; log.sent_at = timezone.now(); log.save(update_fields=['status', 'sent_at'])
    except Exception as exc:
        log.status = 'failed'; log.error = str(exc)[:500]; log.save(update_fields=['status', 'error'])
    return log


def queue_email(to, subject, body, kind='general', attachments=None):
    payload = {'to': to if isinstance(to, list) else [to], 'subject': subject, 'body': body, 'kind': kind}
    if attachments:
        payload['attachments'] = [
            {'filename': name, 'mimetype': mime, 'content_b64': base64.b64encode(content).decode()}
            for name, content, mime in attachments
        ]
    return enqueue('email.send', payload)


def queue_sms(phone, body, recipient_name=''):
    return enqueue('sms.send', {'phone': phone, 'body': body, 'recipient_name': recipient_name})


def queue_notification(user_id=None, student_id=None, title='', body='', kind='general'):
    return enqueue('notification.create', {
        'user_id': user_id, 'student_id': student_id, 'title': title, 'body': body, 'kind': kind,
    })


def guardian_contacts(student):
    guardians = student.guardians.filter(is_primary=True) or student.guardians.all()
    phones, emails = [], []
    for g in guardians:
        if g.phone and g.phone not in phones:
            phones.append(g.phone)
        if g.email and g.email not in emails:
            emails.append(g.email)
    if not phones and not emails:
        phones = [g.phone for g in student.guardians.all() if g.phone]
        emails = [g.email for g in student.guardians.all() if g.email]
    return phones, emails


def _linked_users(student, emails):
    from accounts.models import User
    ids = []
    for email in emails:
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            ids.append(user.id)
    return ids


def notify_guardians(student, title, body, sms_body=None, kind='general'):
    phones, emails = guardian_contacts(student)
    user_ids = _linked_users(student, emails)
    for user_id in user_ids:
        queue_notification(user_id=user_id, student_id=student.id, title=title, body=body, kind=kind)
    for email in emails:
        queue_email(email, title, body, kind=kind)
    for phone in phones:
        queue_sms(phone, (sms_body or body)[:320], recipient_name=student.full_name)
    return {'phones': len(phones), 'emails': len(emails), 'notifications': len(user_ids)}


def notify_absence(student, day, status):
    status_label = 'absent' if status == 'A' else 'late'
    title = f'{student.full_name} marked {status_label}'
    body = f'{student.full_name} ({student.admission_no}) was marked {status_label} on {day:%d %b %Y}. Please contact the school if this is unexpected.'
    return notify_guardians(student, title, body, sms_body=body, kind='attendance')


def notify_fee_reminder(student, invoice):
    balance = invoice.balance
    title = f'Fee reminder · {invoice.number}'
    body = (f'Dear parent, the outstanding balance on {invoice.number} for {student.full_name} is GHS {balance:,.2f}. '
            f'Please pay by {invoice.due_date or "the due date"}. Thank you.')
    return notify_guardians(student, title, body, sms_body=body, kind='fees')


def notify_exam_published(exam):
    # notify parents of students in the exam class
    sent = 0
    for student in exam.school_class.students.filter(is_active=True):
        title = f'{exam.name} results published'
        body = f'Results for {exam.name} ({exam.school_class.name}) are now available in the parent portal.'
        notify_guardians(student, title, body, sms_body=body, kind='results')
        sent += 1
    return sent


def notify_payment_receipt(payment):
    """Tell the guardians a payment was received: SMS, in-app note, and an
    e-mail with the receipt PDF attached. Never raises: a failed notice must
    not undo a payment that was recorded."""
    try:
        from api.pdf import invoice_pdf
        inv = payment.invoice
        student = inv.student
        phones, emails = guardian_contacts(student)
        title = f'Payment received · {inv.number}'
        body = (f'Dear parent, we have received GHS {payment.amount:,.2f} for {student.full_name} '
                f'({payment.get_method_display()}) on invoice {inv.number}. '
                f'Balance now GHS {inv.balance:,.2f}. Thank you.')
        for user_id in _linked_users(student, emails):
            queue_notification(user_id=user_id, student_id=student.id, title=title, body=body, kind='fees')
        if emails:
            pdf = invoice_pdf(inv, kind='receipt')
            for email in emails:
                queue_email(email, title, body + '\n\nYour receipt is attached.', kind='receipt',
                            attachments=[(f'receipt-{inv.number}.pdf', pdf, 'application/pdf')])
        for phone in phones:
            queue_sms(phone, body[:320], recipient_name=student.full_name)
        return {'phones': len(phones), 'emails': len(emails)}
    except Exception:  # pragma: no cover - logged by the job runner / ignored
        import logging
        logging.getLogger(__name__).exception('Could not send payment receipt for payment %s', getattr(payment, 'id', None))
        return {'phones': 0, 'emails': 0}


def notify_results_submitted(exam):
    """Tell the head and administrators that results are waiting for approval."""
    from accounts.models import User, Role
    who = exam.submitted_by.full_name if exam.submitted_by else 'A teacher'
    for u in User.objects.filter(is_active=True, role__in=[Role.SUPER_ADMIN, Role.HEAD, Role.ADMIN]):
        queue_notification(user_id=u.id, title=f'Results to approve: {exam.name}',
                           body=f'{who} submitted {exam.name} ({exam.school_class.name}) for approval. '
                                'Open Exams to approve or send back.', kind='exam')
