# CircularAI (Django)

AI-driven circular economy platform: waste image recognition, material recovery estimates, marketplace with M-Pesa payments,
collection route optimisation, relationship-based real-time chat, support tickets and an admin console (audit log, error tracker,
health, analytics, data warehouse, data mining, model training).

## Run it (5 minutes)
```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                     # edit later for M-Pesa / social sign-in
python manage.py migrate
python manage.py seed_demo                               # demo users (password demo1234) + sample data
python manage.py import_model ml_models/v1 --activate    # the trained classifier (92.6% validation accuracy)
python -m daphne -b 127.0.0.1 -p 8000 config.asgi:application   # HTTP + WebSockets (chat)
```
Open http://localhost:8000. Set `SHOW_DEMO_LOGINS=1` in `.env` to show one-click demo chips on the login page and the staff code on screen (otherwise the code is only printed in the terminal). Demo logins: amina@circularai.app (generator), kevin@ (collector), greenloop@ (buyer), help@ (support),
admin@ (admin, needs the 6-digit code: in DEBUG it is shown on the page and printed in the console). All `@circularai.app`, password `demo1234`.
Camera scanning needs HTTPS or `localhost`; on a phone use ngrok or the Upload photo button (opens the camera).

Run tests: `python manage.py test apps` (21 tests: auth, OTP, lockout, chat rules + WebSocket, real-model scan, M-Pesa flow, routing, audit chain, warehouse).

## M-Pesa (Daraja sandbox)
1. Create an app at https://developer.safaricom.co.ke, enable "Lipa Na M-Pesa Sandbox", copy Consumer Key/Secret and the test Passkey.
2. Expose your server: `ngrok http 8000` and put the https URL in `.env` as `MPESA_CALLBACK_BASE` (and add it to `DJANGO_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`).
3. Fill `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_PASSKEY`, keep `MPESA_SHORTCODE=174379`, set a long random `MPESA_CALLBACK_SECRET`.
4. Buyer opens an order -> Pay -> enter a sandbox test number (e.g. 254708374149) -> approve with the sandbox PIN in the Daraja simulator.
Callback URL used: `<MPESA_CALLBACK_BASE>/payments/mpesa/callback/<MPESA_CALLBACK_SECRET>/`. If the callback is late, the status page falls back to STK Query.
Going live later: `MPESA_ENV=production`, your paybill/till shortcode and Go-Live credentials.

## Image recognition and training
* Camera page: `/scan/` (getUserMedia -> resized JPEG -> `POST /api/scan/` -> ONNX model -> class, confidence, occlusion heat map, recovery estimate).
* Model: MobileNetV2 (ImageNet-pretrained, frozen) + trained head, exported as one ONNX file served with onnxruntime. Classes: cardboard, glass, metal, paper, plastic, trash.
* Retrain: `scripts/fetch_dataset.sh` then Admin > Model training (or `python manage.py train_waste_model --epochs 40 --activate`). Needs `pip install torch onnx pytorchcv`.
  User corrections on scans are stored in `data/feedback/<class>/` and included in the next training run.
* Limits: trained on TrashNet (plain-background photos), so cluttered real-world scenes score lower. Collect corrected scans to close that gap.
  Recovery rates, prices and CO2e factors are indicative defaults editable in Django admin (Material).

## Social sign-in
Google and Facebook use OAuth 2.0 when `GOOGLE_CLIENT_ID/SECRET` or `FACEBOOK_APP_ID/SECRET` are set (redirect URI `SITE_URL/auth/<provider>/callback/`). Apple needs an Apple developer account and is not wired.

## Production checklist
`DJANGO_DEBUG=0`, strong `DJANGO_SECRET_KEY`, PostgreSQL (`DB_*`, Supabase works), Redis (`REDIS_URL`, install channels-redis) for chat across processes,
real email backend for staff codes, `collectstatic`, serve `/media` from object storage, move training to a worker (Celery/RQ).

## Collector dispatch and maps

- **Real map**: Leaflet with OpenStreetMap tiles (vendored in `static/vendor/leaflet`). Road geometry and ETA come from the public OSRM demo server in the browser, with a straight-line fallback. Both have fair-use limits; use a paid tile/routing provider before heavy traffic.
- **Locations**: listings, user profiles and collectors all carry a lat/lon, set by clicking the map or "Use my location".
- **Auto-dispatch** (`apps/logistics/dispatch.py`): each request goes to the collector with the lowest cost `km + 6 × open jobs + 0.02 × kg`, inside the collector's radius and vehicle capacity, so work spreads across the fleet instead of piling on one driver. Set `AUTO_DISPATCH=0` in `.env` to leave requests for the admin.
- **Admin** → *Dispatch and routes*: map of collectors, pending and assigned pickups colour-coded per collector, workload bars, suggested collector per request, manual assign/move, auto-assign and re-optimise all.
- **Collector** → *Route planner*: stops ordered by nearest-neighbour + 2-opt, drawn on the map, km/ETA, duty switch, vehicle capacity/radius, mark collected/delivered, open in Google Maps.
- **Profile**: every user can change their password (social-login users can set one), and set their location.

## Firms, products and payments

- **Manufacturers** sign up with the *Manufacturer / firm* role, register the firm with a map pin, a service radius and the materials they buy, and wait for admin verification (Admin → Firms). Only verified firms are public.
- **Range rule**: directories and product lists show firms whose radius covers the member first, nearest first. A firm can only buy material listed inside its own radius.
- **Product marketplace**: firms list reusable products; any member can order and pay by M-Pesa.
- **Ledger** (`apps/payments/ledger.py`, table `Transaction`): the buyer pays the platform once. On delivery, the collector gets the delivery fee, the seller gets the price minus the platform fee (`PLATFORM_FEE`). For products, the firm is paid after hand-over. Every shilling is recorded.
- **Collector pay** uses one public formula for everyone: `TARIFF_BASE + TARIFF_PER_KG × kg + TARIFF_PER_KM × km`, fixed when the order is placed.
- **Payouts**: *Admin → Payments and payouts* lists what each user is owed; send by M-Pesa, then record the transaction code. Automated B2C payouts need Safaricom B2C approval and can replace that step.
- **Social login**: `python manage.py oauth_check` prints the exact redirect URIs to register. Open the site on `SITE_URL` (default `http://localhost:8000`), not `127.0.0.1`.

## Phase 3 additions

- **Layout/motion**: one wide container shared by navbar, pages and footer (`--maxw`, `--gut` in `theme.css`); scroll reveals, count-up numbers, button ripple, scroll progress bar (`static/js/motion.js`, respects reduced-motion).
- **Payouts**: *Pay via M-Pesa* (B2C) in Admin → Payments, or record a manual M-Pesa code. See `docs/RUNBOOK.md`.
- **Reviews and disputes** (`apps/trust`): 1 to 5 star ratings after delivered jobs (shown on collectors, firms), problem reports resolved by admin/support.
- **Live tracking**: collectors switch on *Share live location* in the Route planner; generators open *Track* on their pickup.
- **Product delivery**: buyers can ask for door delivery; open deliveries appear for collectors in range, paid by the same tariff.
- **SMS**: Africa's Talking (`AT_*` env vars); members can switch it off in Profile.
- **Reports**: Admin → Reports (CSV: ledger, earnings, recovered material, orders; print to PDF).
- **Security**: per-user rate limits on payments, orders, reviews and reports (`apps/core/ratelimit.py`).
- **Scan accuracy**: user corrections are saved to `data/feedback/` and included automatically in the next training run (Admin → Model training).
- **Deploy**: `Procfile` and `render.yaml`; `docs/RUNBOOK.md` for ngrok/M-Pesa, OAuth, Render and SMS steps.

## Phase 4 additions
- **Accounts:** password reset by email (`/forgot/`), email verification (payments require a verified email), generic responses so emails can't be enumerated.
- **Marketplace:** search, filters, sort, and a map view of listings with distance.
- **Dashboards:** weekly charts for generators, buyers, collectors, manufacturers and admins.
- **Installable app (PWA):** manifest + service worker (never caches payments, API, chat or login). Add to home screen from the browser menu. Push notifications are not implemented.
- **Swahili:** language toggle in the navbar (cookie `lang`). Covers navigation, footer, sidebar, login and key buttons; extend the dictionary in `apps/core/i18n.py`.
- **Admin:** bulk user actions with search, `System and backup` page (health checks + gzip JSON backup; restore with `loaddata`), and admin alerts (in-app/SMS) when a new error type first appears.
- **Email:** set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` in `.env`; without them emails print to the console.

## Real email, sign-in codes and staff accounts
- Set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` in `.env`, restart, then check delivery from the Django shell: `from apps.accounts.recovery import mail_ok; mail_ok('you@gmail.com','Test','Hello')` returns True when sent. Failures are logged, never silent.
- Gmail: turn on 2-step verification, create an **App password**, use `smtp.gmail.com`, port 587, TLS 1. Brevo, Mailgun or Zoho SMTP work the same way.
- Staff sign-in codes (support and admin) are emailed to the account's own address, last 5 minutes, allow 3 tries, and can be re-sent after 30 seconds. The code boxes lock and show "Verifying…" once six digits are entered.
- The seeded `@circularai.app` addresses are demo inboxes. For real staff, an admin uses **Console > Users > Add a staff member**: the person gets an email with a one-time link to choose their own password. **Send reset link** on any user row sends a fresh link. Anyone can also use **Forgot password** on the sign-in page.

### Emails still printing in the terminal?
1. Run `python manage.py email_check you@gmail.com`. It shows which settings are loaded and sends a real test.
2. If it says "console", `.env` has no `EMAIL_HOST` (or the file is not the one in the project root, or the server was not restarted).
3. Placeholder staff addresses (`admin@circularai.app`, `help@circularai.app`) have no inbox. Set `OWNER_EMAIL=your@gmail.com` and every code or link addressed to them is delivered to you, with the subject prefixed `[for admin@circularai.app]`. For real staff, add them under Console > Users > Add a staff member with their own address.

## Phase 5: mobile API

`apps/api` serves the Flutter app at `/api/v1/` with hashed bearer tokens. Staff accounts cannot use it. See `docs/API.md`.
The Flutter project lives in `../circularai_app` (its README has the setup steps). Run `python manage.py migrate` once for the new token table.
For an emulator or phone, add its address to `DJANGO_ALLOWED_HOSTS` and start the server with `runserver 0.0.0.0:8000`.
