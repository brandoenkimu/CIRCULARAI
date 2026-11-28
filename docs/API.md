# Mobile API (v1)

Base: `/api/v1/`. JSON in and out (photo uploads use multipart). Errors: `{"error": "text", "code": "...", "fields": {...}}`.
Send `Authorization: Bearer <token>` on every call except `meta/`, `auth/login/`, `auth/signup/`,
`listings/` (public, richer with a token) and `products/`.

- Tokens are random, shown once, stored hashed, valid 90 days. Logging out or changing the password revokes them.
- Staff roles (support, developer, maintenance, analyst, hr, admin) cannot use the app API: they sign in on the website with an emailed code.
- Session cookies never authenticate API calls, so CSRF does not apply.
- Per-user rate limits on sign-in, scan, buy, pay, chat and listing creation. Five wrong passwords lock an account for 15 minutes.
- Other people's emails, phone numbers and exact pin positions are never returned.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | meta/ | areas, materials, tariff |
| POST | auth/login/ `{ident, password}` | email or phone + password -> `{token, user}` |
| POST | auth/signup/ | create generator / collector / buyer / manufacturer |
| POST | auth/logout/, auth/password/, auth/verify-resend/ | session and account |
| GET/PATCH | me/ | profile |
| POST | me/delete/ `{password}` | delete account (blocked while money is owed) |
| GET | me/export/ | JSON copy of your data |
| GET | dashboard/ | counts and balance |
| GET/POST | notifications/, notifications/read/ | alerts |
| POST | scan/ (multipart `image`, `kg`, `quality`) | classify + value estimate |
| POST | scan/<id>/feedback/ `{label}` | correct the label (feeds retraining) |
| GET | listings/?material=&q=&sort=&page= | marketplace |
| GET | listings/<id>/ | one listing |
| POST | listings/new/ (multipart) | generators publish |
| GET | listings/mine/, POST listings/<id>/cancel/ | own listings |
| POST | listings/<id>/buy/ | buyers and firms create an order |
| POST | listings/<id>/pickup/ | request a pickup |
| GET | orders/, orders/<id>/ | orders you are part of |
| POST | orders/<id>/pay/ `{phone}` -> `{payment_id}` | M-Pesa STK push |
| GET | payments/<id>/status/ | poll until `success` or `failed` |
| GET/POST | products/, products/<id>/, products/<id>/buy/, product-orders/, product-orders/<id>/pay/ | firm products |
| GET | pickups/ | generator: mine. collector: open nearby + mine |
| POST | pickups/<id>/accept/, pickups/<id>/advance/ | collector workflow |
| GET | routes/, PATCH collector/settings/ | optimised stops, duty, vehicle, GPS |
| GET | chat/ | conversations + people you may start with |
| POST | chat/start/<user>/ | open a conversation (relationship rules apply) |
| GET | chat/<id>/messages/?after= | poll messages, state, presence, typing |
| POST | chat/<id>/send/ `{body, reply_to}`, chat/<id>/typing/ | send |
| POST | chat/message/<id>/delete/, chat/message/<id>/react/ `{emoji}` | delete own / react |
| GET/POST | tickets/ | support tickets |
| GET | wallet/ | balance and activity |
| POST | devices/ `{token, platform}` | register or remove (DELETE) a phone for push notifications |
| GET/POST | reviews/<kind>/<ref>/ | rate the other side of a finished job (`kind`: pickup, order, product) |
| POST | disputes/<kind>/<ref>/ `{reason}` | report a problem |
| GET | firms/, firms/<id>/ | verified firm directory (distance and range when signed in) |
| GET/POST | firm/ | manufacturer's own firm: register, update, supply in range |
| POST | firm/products/new/, firm/products/<id>/edit/ (multipart) | manage products |
| GET | product-orders/all/, product-orders/<id>/ | orders you placed and received |
| POST | product-orders/<id>/handover/ | seller marks a self-collected order handed over |
| GET | deliveries/ | collector: open and own product deliveries |
| POST | deliveries/<id>/accept/, deliveries/<id>/done/ | collector workflow |
| GET | pickups/<id>/where/ | live collector position for the generator |
| GET | payments/<id>/receipt/ | receipt data |
| GET | impact/, certificate/ | recovery totals and certificate data |
| GET/POST | survey/, help/ | usability survey and FAQ |

## Staff API (`/api/v1/staff/...`)

Staff sign in with a password **and** an emailed 6-digit code, exactly like the website. A staff token lasts 12 hours and is a different kind of token from a member token: a member token is refused on staff endpoints and the reverse. Endpoints marked "any" (me, logout, password, notifications, devices, chat) accept either.

| Method | Path | Notes |
|---|---|---|
| POST | staff/auth/login/ `{ident, password}` | returns `{challenge, email_hint, expires_in}` (and `dev_code` in developer mode) |
| POST | staff/auth/verify/ `{challenge, code, device}` | returns `{token, user, tools}`; 3 tries per code |
| POST | staff/auth/resend/ `{challenge}` | new code, at most every 30 s |
| GET | staff/portal/ | profile, today's attendance, month hours, latest payslips, `tools` allowed for this role |
| POST | staff/clock/ | clock in, then clock out |
| GET | staff/payslips/, staff/payslips/<id>/ | own approved or paid payslips |

Roles: **hr** (and admin) use `staff/hr/people/`, `hr/people/<id>/`, `hr/attendance/?month=YYYY-MM`, `hr/payroll/?month=` (POST creates drafts), `hr/payslips/<id>/` (PATCH edit draft, POST `{action: approve|pay, reference}`), `hr/jobs/`, `hr/applications/`. Nobody can approve, pay or edit their own payslip.

**support** (and admin): `staff/tickets/`, `staff/disputes/` (POST `{id, resolution}`).

**admin**: `staff/overview/`, `users/` (+ `users/invite/`, `users/<id>/` PATCH `{role, active}`, `users/<id>/reset/`), `audit/`, `errors/`, `health/`, `system/`, `payments/` (POST `{user, reference}` or `{user, mode: "b2c"}`), `firms/`, `dispatch/` (POST `{action: auto|assign|replan}`), `models/`.

**analyst** (and admin): `staff/analytics/`, `warehouse/?rows=&cols=&measure=` (POST runs ETL), `mining/?k=`, `model-eval/`, `surveys/`.

**developer / maintenance**: `staff/errors/` (developer), `staff/health/`.

Every change is written to the audit log with "(app)" in the detail.
