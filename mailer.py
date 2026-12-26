"""Build and send Vermicelli's email over SMTP. Settings live in core.py; nothing here reads them."""
import re
import smtplib
import socket
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from html import escape

TIMEOUT = 10  # seconds for each step of the conversation with the mail server

SECURITY_STARTTLS = 'starttls'
SECURITY_TLS = 'ssl'
SECURITY_NONE = 'none'
SECURITY_PORTS = {SECURITY_STARTTLS: 587, SECURITY_TLS: 465, SECURITY_NONE: 25}

ADDRESS_PATTERN = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*$")
HOST_PATTERN = re.compile(r'^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$|^[0-9A-Fa-f:]*:[0-9A-Fa-f:.]*$')


class MailError(Exception):
    """The message was not sent; the text is meant for people."""


def is_address(value):
    return bool(value) and len(value) <= 254 and bool(ADDRESS_PATTERN.match(value))


def is_host(value):
    return bool(value) and len(value) <= 253 and bool(HOST_PATTERN.match(value))


def build_message(config, to, subject, paragraphs, link=None, footer=''):
    """A plain-text message with an HTML alternative. link is a (label, url) pair shown as a button."""
    message = EmailMessage()
    message['Subject'] = ' '.join(subject.split())
    message['From'] = formataddr((config.get('from_name') or '', config['from_address']))
    message['To'] = to
    message['Date'] = formatdate(localtime=False)
    message['Message-ID'] = make_msgid(domain=config['from_address'].rpartition('@')[2])
    message['Auto-Submitted'] = 'auto-generated'  # no out-of-office replies

    parts = list(paragraphs) + ([f'{link[0]}: {link[1]}'] if link else []) + ([f'-- \n{footer}'] if footer else [])
    message.set_content('\n\n'.join(parts) + '\n')
    body = ''.join(f'<p style="margin:0 0 16px">{escape(text)}</p>' for text in paragraphs)
    if link:
        url = escape(link[1], quote=True)
        body += (f'<p style="margin:24px 0"><a href="{url}" style="display:inline-block;padding:10px 18px;border-radius:6px;'
                 f'background:#8a5a00;color:#ffffff;font-weight:600;text-decoration:none">{escape(link[0])}</a></p>'
                 f'<p style="margin:0 0 16px;font-size:13px;color:#6b6459;word-break:break-all">{url}</p>')
    if footer:
        body += f'<p style="margin:24px 0 0;padding-top:16px;border-top:1px solid #e5dfd3;font-size:13px;color:#6b6459">{escape(footer)}</p>'
    message.add_alternative(
        '<!doctype html><html><body style="margin:0;padding:24px;font:15px/1.5 -apple-system,\'Segoe UI\',Roboto,Arial,sans-serif;color:#2b2620">'
        f'<div style="max-width:560px">{body}</div></body></html>', subtype='html')
    return message


def _server_reply(code, text):
    if isinstance(text, bytes):
        text = text.decode('utf-8', 'replace')
    text = ' '.join(str(text or '').split())[:200]
    return f' Server reply: {code} {text}'.rstrip()


def describe_error(error):
    """What went wrong, in words an admin can act on."""
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return 'The mail server refused the username or password.' + _server_reply(error.smtp_code, error.smtp_error)
    if isinstance(error, smtplib.SMTPSenderRefused):
        return 'The mail server refused the sender address.' + _server_reply(error.smtp_code, error.smtp_error)
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        code, text = next(iter(error.recipients.values()), ('', ''))
        return 'The mail server refused the recipient.' + _server_reply(code, text)
    if isinstance(error, smtplib.SMTPNotSupportedError):
        return 'The mail server does not support this encryption or sign-in. Check the encryption and the port.'
    if isinstance(error, ssl.SSLCertVerificationError):
        return "The mail server's certificate could not be verified. Use the host name the certificate was issued for."
    if isinstance(error, (ssl.SSLError, smtplib.SMTPServerDisconnected)):
        return 'The connection was closed. Check that the encryption matches the port: STARTTLS is usually 587, SSL/TLS 465.'
    if isinstance(error, smtplib.SMTPResponseException):
        return 'The mail server refused the message.' + _server_reply(error.smtp_code, error.smtp_error)
    if isinstance(error, socket.gaierror):
        return 'The mail server address was not found. Check the host.'
    if isinstance(error, TimeoutError):
        return 'The mail server did not answer in time. Check the host, the port and the firewall.'
    if isinstance(error, ConnectionRefusedError):
        return 'The mail server refused the connection. Check the host and the port.'
    if isinstance(error, UnicodeError):
        return 'The mail server username and password can contain only English letters, digits and symbols.'
    return 'The mail server could not be reached. Check the host and the port.'


def send(config, messages):
    """Send the messages over one connection. Raises MailError when one of them is not accepted."""
    context = ssl.create_default_context()
    try:
        if config['security'] == SECURITY_TLS:
            server = smtplib.SMTP_SSL(config['host'], config['port'], timeout=TIMEOUT, context=context)
        else:
            server = smtplib.SMTP(config['host'], config['port'], timeout=TIMEOUT)
        with server:
            if config['security'] == SECURITY_STARTTLS:
                server.starttls(context=context)
            if config.get('username'):
                server.login(config['username'], config.get('password') or '')
            failure = None
            for message in messages:
                try:
                    server.send_message(message)
                except smtplib.SMTPRecipientsRefused as error:  # one bad address must not stop the others
                    failure = error
            if failure:
                raise failure
    except (smtplib.SMTPException, OSError, UnicodeError) as error:
        raise MailError(describe_error(error)) from error
