"""Best-effort minimization, not guaranteed anonymization."""
import re


def redact(text):
    if not isinstance(text,str): return ''
    text=re.sub(r'(?i)\b(?:https?://|www\.)[^\s<>]+','[URL]',text)
    text=re.sub(r'(?<![\w])(?:\$|₹|\bRs\.?|\bINR|\bUSD)\s*\d[\d,]*(?:\.\d+)?','[AMOUNT]',text,flags=re.I)
    text=re.sub(r'(?i)(?<![\w.+-])[\w.+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+(?![\w.-])','[EMAIL]',text)
    text=re.sub(r'(?i)(?<![\w.+-])[\w.+-]+@[a-z0-9_-]+(?![\w.-])','[UPI_ID]',text)
    text=re.sub(r'\b[A-Z]{5}\d{4}[A-Z]\b','[PAN_ID]',text,flags=re.I)
    # Bank alerts: a reference after its label (UTRs mix letters and digits),
    # a bank branch code, an account or card ending, a masked number.
    text=re.sub(r'(?i)\b(utr(?:\s*(?:no\.?|number))?|rrn|ref(?:erence)?\.?(?:\s*(?:no\.?|number))?|transaction\s+(?:id|number)|'
                r'authori[sz]ation\s+code|approval\s+code|sihub\s+id)(\s*(?:is\s*)?[:#-]?\s*)'
                r'(?=[A-Z0-9]*\d)[A-Z0-9]{5,24}\b',r'\1\2[REFERENCE]',text)
    text=re.sub(r'\b[A-Z]{4}0[A-Z0-9]{6}\b','[IFSC]',text)
    text=re.sub(r'(?i)\b(ending(?:\s+(?:in|with))?\s*[:-]?\s*)[xX*•]*\d{3,6}\b',r'\1[ACCOUNT_NUM]',text)
    text=re.sub(r'(?<![\w*•])(?:[xX*•]{2,16}\d{2,6}|[xX]\d{4})\b','[ACCOUNT_NUM]',text)
    text=re.sub(r'(?<!\w)(?:\+?\d[\d ()-]{6,}\d)(?!\w)','[ACCOUNT_NUM]',text)
    return text


def external_email(sender,subject,body):
    # Display names are arbitrary identifiers; omit the sender entirely. An
    # investment record is replaced by a neutral description first.
    from .investment_privacy import guard_text, shield
    subject,body=shield(sender,subject,body)
    return {'sender':'[SENDER]', 'subject':guard_text(redact(subject)),'body':guard_text(redact(body))}


def safe_subject(sender,subject):
    """A subject that can be shown to a provider or sent in an alert."""
    from .investment_privacy import shield
    return redact(shield(sender,subject,'')[0])


def provider_email_text(subject,body,sender=None):
    """The exact email text a cloud provider sees.

    Provider evidence quotes this minimized text (for example '[AMOUNT]'), so
    anything that grounds provider output must check against it, not the
    original email.
    """
    from .email_text import format_email_text
    minimized=external_email(sender or '',subject,body)
    return format_email_text(minimized['subject'],minimized['body'])
