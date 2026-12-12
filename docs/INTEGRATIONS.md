# Google Sheets and WhatsApp setup

All secrets go in `.env` on the server. They are never entered or shown in the browser.
Restart the web app **and** the automation processes after changing `.env`.

## Google Sheets
1. <https://console.cloud.google.com> → create a project → enable **Google Sheets API**.
2. *IAM & Admin → Service Accounts* → create one → *Keys → Add key → JSON*.
3. Put the file in a `credentials/` folder inside the project (never share or commit it).
4. Create an empty Google Sheet. **Share** it with the service account's e-mail as **Editor**.
5. In `.env`:
   ```
   GOOGLE_SERVICE_ACCOUNT_FILE=credentials/service-account.json
   GOOGLE_SHEET_ID=the-long-id-from-the-sheet-url
   ```
   Use a full path if you start the app from another folder. With Docker use
   `/app/credentials/service-account.json`.
6. Open **Google Sheets** in the app → **Test connection** → **Full re-sync**.

The 13 tabs are created automatically. Column A is the unique ID, so repeating a sync never
duplicates rows. Don't sort or insert rows while a sync is running, and don't edit column A.
Failed records retry with increasing delays; after 8 attempts use **Retry failed**.
The sheet holds personal data and staff salaries: share it only with people who should see them.

## WhatsApp Business Cloud API
1. <https://developers.facebook.com> → create a Business app → add **WhatsApp**.
2. Register your sending number. Create a **System User permanent token** with
   `whatsapp_business_messaging` and `whatsapp_business_management`.
3. In `.env`:
   ```
   WHATSAPP_ACCESS_TOKEN=...
   WHATSAPP_PHONE_NUMBER_ID=...
   WHATSAPP_APP_SECRET=...            # for delivery status
   WHATSAPP_VERIFY_TOKEN=any-random-text-you-choose
   ```
   If Meta says the API version is retired, set `WHATSAPP_API_VERSION` to a current one.
4. In *WhatsApp Manager → Message templates*, create the templates below (category *Utility*,
   language *English* `en`). Meta must approve them. Meta may re-categorise some as Marketing,
   which changes the price.
5. For delivered/read status, set the webhook (public HTTPS needed) to
   `https://your-domain/whatsapp/webhook/` with your verify token, and subscribe to `messages`.
6. In the app: **WhatsApp → Test connection**. Then register a test member with your own number.

Only message people who agreed to it (there is a checkbox on the member form).
Messages that waited more than 2 days (for example, queued before you added credentials) are
skipped instead of being sent late.

### Templates (names and variable order must match)

#### `gym_welcome` — New member welcome
Variables: member name, gym name, member ID, plan, expiry date
```
Hello {{1}}! 👋

Welcome to {{2}}. Your Member ID is {{3}}.
Your {{4}} membership is valid until {{5}}.

See you at the gym!
```

#### `gym_payment` — Payment confirmation
Variables: member name, amount, gym name, pending balance
```
Hello {{1}},

We have received your payment of ₹{{2}} at {{3}}.
Pending balance: ₹{{4}}.

Thank you!
```

#### `gym_receipt` — Payment receipt
Variables: member name, receipt number, amount, invoice number, gym name
```
Hello {{1}},

Receipt {{2}} for ₹{{3}} (invoice {{4}}) has been issued by {{5}}.

Thank you!
```

#### `gym_expiry` — Expiry reminder
Variables: member name, gym name, expiry date, fee, member ID
```
Hello {{1}}! 👋

Your gym membership at {{2}} is going to expire on {{3}}.

Please renew your membership on time.

Membership Fee: ₹{{4}}

Member ID: {{5}}

Thank you!
```

#### `gym_pending` — Pending fee reminder
Variables: member name, pending amount, gym name, invoice number
```
Hello {{1}},

A fee of ₹{{2}} is pending at {{3}} for invoice {{4}}.

Please pay at reception. Thank you!
```

#### `gym_expired` — Membership expired
Variables: member name, gym name, expiry date, member ID
```
Hello {{1}},

Your membership at {{2}} expired on {{3}}.

Renew to continue your training. Member ID: {{4}}
```

#### `gym_renewal` — Renewal confirmation
Variables: member name, gym name, plan, expiry date
```
Hello {{1}},

Your membership at {{2}} has been renewed.
Plan: {{3}}
Valid until: {{4}}

Stay strong!
```

The separate receipt message is off by default, because the payment confirmation already covers it.
