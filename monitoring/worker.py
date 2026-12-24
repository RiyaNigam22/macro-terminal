"""Run once from Task Scheduler; no background daemon or API side effects."""
import argparse
import os
import smtplib
from email.message import EmailMessage
from .config import Config
from .service import MonitoringService
from .alert_store import AlertStore


def notify(items):
    host = os.getenv('MONITOR_SMTP_HOST')
    recipient = os.getenv('MONITOR_ALERT_TO')
    sender = os.getenv('MONITOR_ALERT_FROM')
    if not (host and recipient and sender):
        return False  # Alert persisted, but email delivery not configured.
    message = EmailMessage()
    message['Subject'] = '[Macro Terminal] New monitoring incidents'
    message['From'] = sender
    message['To'] = recipient
    message.set_content('\n'.join(f'{x["severity"]}: {x["id"]}: {x["message"]}' for x in items))
    with smtplib.SMTP(host, int(os.getenv('MONITOR_SMTP_PORT','587')), timeout=20) as smtp:
        smtp.starttls()
        user = os.getenv('MONITOR_SMTP_USER')
        password = os.getenv('MONITOR_SMTP_PASSWORD')
        if user and password:
            smtp.login(user,password)
        smtp.send_message(message)
    return True


def run_once(config=None, send_email=True):
    config = config or Config.from_env()
    snapshot = MonitoringService(config).snapshot()
    store = AlertStore(config.alert_db)
    try:
        opened = store.reconcile(snapshot.checks)
        pending = [x for x in store.list() if x['state']=='OPEN' and x['last_notified'] is None]
        if pending and send_email:
            if notify(pending):
                store.mark_notified([x['id'] for x in pending])
        return snapshot.overall_status, len(opened)
    finally:
        store.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--no-email',action='store_true')
    args=parser.parse_args()
    status, opened=run_once(send_email=not args.no_email)
    print(f'Monitoring status={status}; new/escalated incidents={opened}')
    # Warning is not an execution error; critical signals scheduler failure.
    return 2 if status=='CRITICAL' else 0

if __name__=='__main__':
    raise SystemExit(main())
