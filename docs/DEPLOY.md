# Deploying MindCare on a Hostinger VPS

Everything runs on one server with Docker Compose:

```
Internet ─► Caddy (HTTPS, ports 80/443)
              ├─ /api/*  ─► backend  (Django + chat WebSockets)
              └─ others  ─► frontend (Next.js website)
            backend ◄─► worker + beat (Celery: reminders, settlements, payouts, purges)
            Postgres (database) · Redis (chat + jobs) · nightly backup
```

Only Caddy is reachable from the internet. Files: `infra/docker-compose.prod.yml`,
`infra/Caddyfile`, `infra/.env.production.example`, `backend/Dockerfile`,
`frontend/Dockerfile`.

---

## 0. Before you start

You need:

- A domain name (e.g. `mindcare.in`) and access to its DNS settings.
- A Hostinger VPS in the **India** location, Ubuntu 24.04, at least 2 vCPU and 8 GB RAM
  (KVM 2 or above). Health data must stay in India.
- The accounts and keys listed in step 3 (Razorpay, 100ms, Google, Gmail, later MSG91).
- The company details for `frontend/lib/company.ts` and your lawyer's approval of the
  legal pages (step 8).

## 1. Point your domain at the server

In your DNS settings add:

| Type | Name | Value |
|---|---|---|
| A | `@` | your VPS IP address |
| A | `www` | your VPS IP address |

Wait until `ping your-domain` shows the VPS IP (minutes to a few hours).

## 2. Prepare the server

SSH in as root (Hostinger panel → VPS → SSH access), then:

```bash
apt update && apt upgrade -y
# Firewall: only SSH and web traffic.
ufw allow OpenSSH && ufw allow 80 && ufw allow 443/tcp && ufw allow 443/udp && ufw --force enable
# Docker (official installer).
curl -fsSL https://get.docker.com | sh
# A normal user to run the app.
adduser --disabled-password --gecos "" mindcare && usermod -aG docker mindcare
su - mindcare
git clone https://github.com/AdnanUmmer/Mindcare.git && cd Mindcare/infra
```

## 3. Fill in the settings

```bash
cp .env.production.example .env.production
chmod 600 .env.production
nano .env.production
```

Generate the secrets on the server:

```bash
python3 -c "import secrets;print(secrets.token_urlsafe(50))"                    # DJANGO_SECRET_KEY
python3 -c "import secrets;print(secrets.token_urlsafe(24))"                    # POSTGRES_PASSWORD
python3 -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())"  # each key, run 4 times
```

| Setting | Where it comes from |
|---|---|
| `DOMAIN`, `SITE_URL`, `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Your domain |
| `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` | Generated above. Put the same password inside `DATABASE_URL` |
| `MINDCARE_PII_KEYS`, `MINDCARE_DOCUMENT_KEYS`, `MINDCARE_CLINICAL_KEYS` | Generated above, written as `v1:<key>` |
| `MINDCARE_BLIND_INDEX_KEY` | Generated above (no `v1:`) |
| `RAZORPAY_*` | Razorpay Dashboard → Account & Settings → API keys; Webhooks (step 6) |
| `HMS_*` | 100ms dashboard → Developer; template with roles `doctor` and `client`, recording off, India region |
| `GOOGLE_OAUTH_*` | Google Cloud Console → Credentials → OAuth client (Web application) |
| `EMAIL_*` | Gmail/Workspace sending address and an **app password** (Google account → Security → 2-Step Verification → App passwords) |
| `MSG91_*`, `NOTIFY_SMS_ENABLED` | Leave SMS off until your DLT templates are approved |

**Copy the four encryption keys and `DJANGO_SECRET_KEY` somewhere safe and offline** (a
password manager). If they are lost, encrypted contact details, documents, notes and chat
can never be read again.

## 4. Start it

Migrations are reviewed before they are applied (project rule). See what will run:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production build
docker compose -f docker-compose.prod.yml --env-file .env.production up -d postgres redis
docker compose -f docker-compose.prod.yml --env-file .env.production run --rm backend python manage.py showmigrations
```

Then apply them and start everything:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production run --rm backend python manage.py migrate
docker compose -f docker-compose.prod.yml --env-file .env.production up -d
```

Open `https://your-domain`. Caddy gets the HTTPS certificate automatically on the first
visit (needs step 1 done).

Tip: `alias dc='docker compose -f docker-compose.prod.yml --env-file .env.production'`
then `dc ps`, `dc logs -f backend`, and so on.

## 5. Create your admin account

```bash
dc run --rm backend python manage.py create_admin --email you@your-domain --phone 98XXXXXXXX --full-name "Your Name"
```

It asks for a password. Log in at `/login`. You'll set up an authenticator app and get
10 backup codes; store them safely.

## 6. Connect the outside services

- **Razorpay**: Webhooks → add `https://your-domain/api/v1/payments/razorpay/webhook/`,
  events `payment.captured`, `payment.authorized`, `payment.failed`, `refund.processed`,
  `refund.failed`, with the secret from `RAZORPAY_WEBHOOK_SECRET`. Turn on **Route**. For
  each doctor, create a linked account and paste its `acc_...` id in Admin → doctor.
- **Google Calendar**: in the OAuth client add the redirect URI
  `https://your-domain/api/v1/doctor/calendar/callback/`. Submit the app for verification
  (the `calendar.events` scope is "sensitive").
- **Email**: send yourself a password reset from `/forgot-password` to check it arrives.

## 7. Test the whole flow with demo accounts (before launch)

Use Razorpay **test** keys for this. In `.env.production` set
`MINDCARE_ALLOW_DEMO_ACCOUNTS=true`, then:

```bash
dc up -d backend
dc run --rm backend python manage.py create_demo_accounts --domain your-domain --razorpay-account acc_YOURTESTLINKEDACCOUNT
```

It prints a demo **client**, **doctor** and **admin** with passwords (shown once). Then
check, in two browsers:

1. Visitor: home page → Find a doctor → quiz → doctor profile → pick a time → sign up → pay
   (Razorpay test card `4111 1111 1111 1111`, any future date, any CVV).
2. Client: My sessions → the booking → cancel (see the refund) → book again.
3. Doctor (demo doctor; set up the authenticator first): Sessions → open a session 10
   minutes before the start → video and chat → write a note → mark completed.
4. Client: join the same session from the other browser; leave a review afterwards.
5. Admin: Verification, Clients, Sessions (refunds, fee override), Reviews, Reports,
   Settings, Audit log; confirm you can't see notes or chat anywhere.
6. Emails: confirmation, reminders, cancellation, password reset.
7. Your data: request a copy, download it.

When you're done, **before launch** either wipe the test data completely (nothing real is
in it yet):

```bash
dc down -v          # deletes the database, uploads and certificates: test data only!
dc up -d postgres redis && dc run --rm backend python manage.py migrate && dc up -d
```

and create your real admin again (step 5); or keep the database and switch the demo
accounts off with `create_demo_accounts --domain your-domain --remove`. Set
`MINDCARE_ALLOW_DEMO_ACCOUNTS=false` either way.

### Demo site without payments

To show the site to clients before Razorpay is set up, set `MINDCARE_ALLOW_DEMO_ACCOUNTS=true`,
`MINDCARE_DEMO_PAYMENTS=true` and `DEMO_MODE=true`, rebuild (`dc up -d --build`), then:

```bash
dc exec backend python manage.py load_showcase_data
dc exec backend python manage.py create_demo_accounts --domain your-domain --reset-passwords
```

Every sample doctor and the demo doctor then take bookings that confirm at once ("Confirm
booking", no money moves). `--reset-passwords` prints fresh passwords for the demo client,
doctor and admin each time. Before launch set all three flags to `false`, rebuild, and remove
the sample data (`load_showcase_data --remove`, `create_demo_accounts --remove`).

## 8. Launch day

1. Fill in `frontend/lib/company.ts` (legal name, address, support email and phone,
   grievance officer). The "draft" banners disappear when no `[placeholder]` is left.
2. Replace the legal text with your lawyer's approved version (`frontend/app/terms`,
   `privacy-policy`, `refund-policy`), bump `policyVersion` there **and**
   `TERMS_VERSION`/`PRIVACY_VERSION` in `backend/apps/accounts/serializers.py`.
3. Check the helpline numbers in `frontend/components/crisis.tsx`.
4. Switch to Razorpay **live** keys, set `ALLOW_INDEXING=true`, then rebuild:
   `git pull && dc build && dc up -d`.
5. Add real doctors: they sign up at `/register/doctor`; you verify them in Admin.

## 9. Backups

The `backup` container writes a database dump to `infra/backups/` every night and keeps
14 days. A copy on the same server isn't enough: copy them off daily, e.g. from your
computer:

```bash
scp mindcare@YOUR_VPS_IP:Mindcare/infra/backups/*.dump ./mindcare-backups/
```

Uploaded documents are in the `media` Docker volume; back it up weekly:
`docker run --rm -v infra_media:/m -v $PWD:/out alpine tar czf /out/media.tgz -C /m .`

Restore a dump: `dc exec -T postgres pg_restore -U mindcare -d mindcare --clean < backups/mindcare-DATE.dump`

## 10. Updating

```bash
cd ~/Mindcare && git pull
cd infra && dc build
dc run --rm backend python manage.py showmigrations   # review new migrations first
dc run --rm backend python manage.py migrate
dc up -d
```

## 11. Day to day

- See what's running: `dc ps`. Logs: `dc logs -f backend worker`.
- Restart one part: `dc restart backend`.
- Disk space: `df -h` and `docker system df`. Old images: `docker image prune`.
- Hostinger's own VPS snapshots are a good extra safety net before big updates.

Known limits of a single VPS: encryption keys live in `.env.production` on the server (no
cloud key vault), and everything stops if the server does. Move Postgres to a managed
database and keys to a KMS when traffic grows.
