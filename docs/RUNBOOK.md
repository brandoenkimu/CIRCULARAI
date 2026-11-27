# CircularAI runbook

## 1. Test real M-Pesa (STK push) on your computer
1. Register at developer.safaricom.co.ke, create an app with **Lipa na M-Pesa Sandbox**. Copy the Consumer Key, Consumer Secret and the test Passkey (shortcode 174379).
2. Install ngrok, then `ngrok http 8000`. Copy the `https://….ngrok-free.app` address.
3. In `.env`: `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_PASSKEY`, `MPESA_CALLBACK_BASE=https://….ngrok-free.app`, `MPESA_CALLBACK_SECRET=<any long random text>`, `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,….ngrok-free.app`, `CSRF_TRUSTED_ORIGINS=https://….ngrok-free.app`.
4. Restart the server. Log in as `greenloop@circularai.app`, order a listing, press **Send M-Pesa prompt**. In the sandbox use the Daraja simulator or the test phone number it shows; the page flips to "Payment received" when Safaricom calls back.
5. Mark the pickup delivered as a collector and open **Admin → Payments and payouts** to see the ledger.

## 2. Automated payouts (B2C)
In the Daraja portal, enable **B2C** on your sandbox app. Under *Test credentials* copy the Initiator Name (`testapi`) and its password, and download the **Sandbox certificate**. Set `MPESA_INITIATOR_NAME`, `MPESA_INITIATOR_PASSWORD`, `MPESA_CERT_PATH=C:\path\SandboxCertificate.cer`. `pip install cryptography`. A **Pay via M-Pesa** button then appears next to each person owed money. Production B2C needs Safaricom approval and your own shortcode.

## 3. Google and Facebook sign-in
`python manage.py oauth_check` prints the redirect URIs. Google: APIs and Services → OAuth consent screen (add yourself under Test users) → Credentials → OAuth client (Web) → add the redirect URI. Facebook: developers.facebook.com → app → Facebook Login → Settings → Valid OAuth Redirect URIs; keep the app in Development mode and sign in as an app role (Facebook may require HTTPS; use the ngrok address as `SITE_URL`).

## 4. Deploy (Render + Supabase)
Push the project to GitHub, create a *Blueprint* from `render.yaml`, fill the secret values, and set `SITE_URL` and `MPESA_CALLBACK_BASE` to the Render address. Use Supabase's **transaction pooler** (port 6543). Add the Render address to the Google/Facebook redirect URIs. Use `channels-redis` (set `REDIS_URL`) if you run more than one instance.

## 5. SMS (Africa's Talking)
Set `AT_USERNAME`, `AT_API_KEY` (sandbox username is `sandbox`) and optionally `AT_SENDER`. Members can switch SMS alerts off in their profile.
