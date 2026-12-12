# What was tested, and what was not

Tested on Linux with Python 3.13, Django 6.1, Celery 5.7 and a real Redis server.

## Automated tests (`python manage.py test apps`): 55 pass
Registration and unique IDs, editing and deletion, personal QR and card downloads, portal login
and isolation between members, full/partial/pending payments, edit and void audit, GST
calculation, four invoice templates, share links, renewals, freeze/extend/cancel, kiosk
check-in/out, duplicate prevention, 60-minute checkout, personal QR scanning, WhatsApp payloads,
2-day reminder, de-duplication, retries and signed webhook, Sheets upsert and retry, every
report in print/PDF/Excel/CSV, role permissions, CSRF, rate limits, backup and restore.

## Checked on a running system
- Web server + Redis + Celery worker + Beat: checkout happened with no browser open; manual
  checkout revoked the pending task; after stopping the worker and wiping the queue, the visit
  was still closed on restart. (The wait was shortened to 1 minute for these runs.)
- Chromium at 1440, 820 and 390 px wide: no script errors; one overflow found and fixed.
- A member QR image decoded by the in-browser scanner, then checked in.
- Invoices print on one A4 page in all four templates with logo, stamp, signature and GST.

## NOT verified — please check these yourself
- **Google Sheets against a real spreadsheet** (no credentials here; a stand-in was used).
- **WhatsApp sending, delivery status and template approval** (no Meta account here).
- Real iPhone, Android and Safari devices, and a live camera.
- Windows batch files, Docker files and PostgreSQL.
- Load with many simultaneous users.
- An independent security audit.
