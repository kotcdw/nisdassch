"""Small database-backed background job queue.

In development/tests jobs run inline by default so behaviour is immediate and
predictable. In production run `python manage.py process_jobs --loop` as a
worker; the trigger endpoints then return as soon as the job is queued.
"""
import base64
from django.conf import settings
from django.utils import timezone

from api.models import BackgroundJob


def _email_handler(payload):
    from api.notifications import send_email_now
    attachments = []
    for att in payload.get('attachments') or []:
        attachments.append((att['filename'], base64.b64decode(att['content_b64']), att.get('mimetype') or 'application/pdf'))
    return send_email_now(
        payload.get('to') or [], payload.get('subject') or '', payload.get('body') or '',
        kind=payload.get('kind') or 'general', attachments=attachments or None,
    )


def _sms_handler(payload):
    from django.utils import timezone as tz
    from messaging.hubtel_sms import send_sms
    from messaging.models import SmsMessage
    phone = (payload.get('phone') or '').strip()
    body = (payload.get('body') or '').strip()
    if not phone or not body:
        raise ValueError('SMS requires phone and body.')
    res = send_sms(phone, body)
    msg = SmsMessage.objects.create(
        phone=phone, recipient_name=(payload.get('recipient_name') or '')[:140], body=body,
        status='sent' if res.get('ok') else 'failed', provider_id=res.get('provider_id', ''),
        provider_response=str(res.get('response', ''))[:200], sent_at=tz.now(),
    )
    if not res.get('ok'):
        raise RuntimeError(str(res.get('response') or 'SMS provider failed'))
    return msg.id


def _notification_handler(payload):
    from messaging.models import Notification
    from messaging.webpush import send_push_to_user
    from accounts.models import User

    n = Notification.objects.create(
        user_id=payload.get('user_id'), student_id=payload.get('student_id'),
        title=(payload.get('title') or '')[:160], body=payload.get('body') or '',
        kind=payload.get('kind') or 'general',
    )
    user_id = payload.get('user_id')
    if user_id:
        try:
            user = User.objects.filter(pk=user_id).first()
            if user:
                url = '/portal' if user.role in ('parent', 'student') else '/dashboard'
                send_push_to_user(user, n.title, n.body, url=url, kind=n.kind)
        except Exception:
            pass
    return n.id


HANDLERS = {
    'email.send': _email_handler,
    'sms.send': _sms_handler,
    'notification.create': _notification_handler,
}


def run_job(job):
    handler = HANDLERS.get(job.task)
    job.status = BackgroundJob.Status.RUNNING
    job.attempts += 1
    job.started_at = timezone.now()
    job.error = ''
    job.save(update_fields=['status', 'attempts', 'started_at', 'error'])
    try:
        if not handler:
            raise ValueError(f'Unknown job task: {job.task}')
        handler(job.payload or {})
        job.status = BackgroundJob.Status.DONE
    except Exception as exc:  # job failure is captured, not raised
        job.status = BackgroundJob.Status.FAILED
        job.error = str(exc)[:2000]
    job.finished_at = timezone.now()
    job.save(update_fields=['status', 'error', 'finished_at'])
    return job


def enqueue(task, payload=None, run_inline=None):
    job = BackgroundJob.objects.create(task=task, payload=payload or {})
    inline = settings.BACKGROUND_JOBS_INLINE if run_inline is None else run_inline
    if inline:
        run_job(job)
    return job


def process_queued(limit=25):
    jobs = list(BackgroundJob.objects.filter(status=BackgroundJob.Status.QUEUED).order_by('created_at')[:limit])
    for job in jobs:
        run_job(job)
    return len(jobs)
