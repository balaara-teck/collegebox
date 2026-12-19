# CollegeBox

CollegeBox is a Django platform for educational resources and exam practice. It
combines a marketplace for lesson plans and action research with Q-Quix, a
timed multiple-choice examination system.

## What the project provides

### Educational resource marketplace

- Browse and search lesson plans and action research resources.
- Staff can review and approve uploaded resources.
- Users can purchase resources through Paystack and access their purchases in
  My Store.
- Purchased PDFs can be personalized; action research copies also receive a
  learning-use watermark.

### Q-Quix exam practice

- Staff organize questions by category and subject.
- Signed-in users can take timed exams, save progress, resume an active attempt,
  and review results and question history.
- Questions and answer options are shuffled for each attempt; each question's
  option order is saved so it remains stable when the student resumes.
- Question history retains the question's original number from the exam.
- Personal dashboards and public profiles show Q-Quix activity and rankings.
- Leaderboards are available overall, by category, by subject, and by
  question. Within each scope, users are ranked by points, resolved questions
  seen, total time, then user ID. Total time is shown on leaderboards.
- A configurable free-question allowance is followed by monthly or yearly
  subscriptions, processed through Paystack. The default allowance is 30
  distinct questions; prices and the allowance can be changed in the Django
  admin by a superuser.

## Technology and layout

The project uses Django, Django templates, SQLite by default, optional
PostgreSQL, django-allauth for accounts, Jazzmin for the Django admin, and
Paystack for payments. Static assets are in `static/`; uploaded files are stored
under `media/`.

```text
CollegeBox/
|-- manage.py
|-- requirements.txt
|-- engine/                 # Django settings and root URL configuration
|-- base_app/               # Main site and educational resource marketplace
|-- q_quix/                 # Exams, subscriptions, rankings, and staff tools
|-- legal/                  # Policy pages
|-- templates/              # Shared templates
|-- static/                 # CSS, JavaScript, and images
|-- media/                  # User-uploaded files (runtime data)
`-- README.md
```

Useful implementation files:

- `engine/settings.py` and `engine/urls.py` configure the project.
- `base_app/models.py`, `base_app/views.py`, and `base_app/urls.py` implement
  resource listings, purchases, and delivery.
- `q_quix/models.py` defines exam, profile, and subscription records.
- `q_quix/exam_engine.py` manages exam progression and finalization.
- `q_quix/rankings.py` calculates scores and scoped leaderboard positions.
- `q_quix/subscriptions.py` contains subscription and free-question checks.
- `q_quix/views.py` connects the Q-Quix flows to templates and requests.

## Main URLs

| URL | Purpose |
| --- | --- |
| `/` | CollegeBox home |
| `/all_lesson_plan` | Lesson plan catalogue |
| `/all_action_research` | Action research catalogue |
| `/search/` | Search resources |
| `/my-store/` | The signed-in user's purchases |
| `/q-quix/` | Q-Quix home |
| `/q-quix/exam/` | Choose an exam |
| `/q-quix/question-history/` | Question history |
| `/q-quix/leaderboards/` | Overall leaderboard and ranking filters |
| `/q-quix/dashboard/` | Signed-in user's Q-Quix dashboard |
| `/q-quix/subscription/` | Q-Quix subscription plans |
| `/q-quix/staff/` | Staff Q-Quix management |
| `/accounts/` | Account and authentication pages |
| `/legal/` | Legal and policy pages |
| `/admin/` | Django/Jazzmin administration |

Purchases and exam participation require an account. Staff management pages
require staff status; the personal Q-Quix dashboard is available to signed-in
users.

## Getting started

Use a Python version supported by the packages pinned in `requirements.txt`.
From the project directory, create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create a `.env` file in the project root. Do not commit real credentials:

```dotenv
SECRET_KEY=replace-with-a-private-secret
DEBUG=True

# Paystack, required for payments
PAYSTACK_PUBLIC_KEY=
PAYSTACK_SECRET_KEY=

# SMTP account and sender address
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=

# Optional: set POSTGRES_DB to use PostgreSQL instead of local SQLite
POSTGRES_DB=
POSTGRES_USER=
POSTGRES_PASSWORD=
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
```

Then apply database migrations, create an administrator, and start the
development server:

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Add resource and Q-Quix content through the
Django admin or the relevant staff dashboards.

## Exam scoring and rankings

Each correct answer adds 3 points, each wrong answer subtracts 1 point, each
timed-out unanswered question adds 0.3 points, and a skipped question adds
zero. Exam progress and per-question outcomes are stored so users can resume
attempts and review their history.

Leaderboard scoring and tie-break statistics use the selected scope (overall,
category, subject, or question). Ties are resolved by:

1. More total points.
2. More questions seen.
3. Less total time spent on those questions.
4. Lower user ID.

Users with the same points, question count, and time are marked as having
similar performance; user ID still determines their display order.

## Configuration and deployment

- If `POSTGRES_DB` is unset, the project uses `db.sqlite3`. Set `POSTGRES_DB`,
  `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, and `POSTGRES_PORT`
  to use PostgreSQL.
- Email is configured for Gmail SMTP using `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, and `DEFAULT_FROM_EMAIL`. Account email verification
  is mandatory.
- With `DEBUG=False`, WhiteNoise serves static files using compressed,
  manifest-based storage. Run `python manage.py collectstatic` during
  deployment.
- Configure persistent media-file storage and delivery for the hosting
  platform. Local media serving is intended for development.
- Set production secrets and payment/email credentials in the hosting
  environment. Restrict `ALLOWED_HOSTS` in `engine/settings.py` before
  deploying publicly; the current setting allows all hosts.
- Paystack checkout and verification require valid API keys and a reachable
  callback URL.

## Useful commands

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test
python manage.py collectstatic
```

## Data and security notes

- `media/` contains uploaded documents and profile images; treat it as runtime
  data and back it up separately from source code.
- Keep `.env`, payment credentials, and production secrets private.
- Paystack payment references and amounts are verified before a purchase or
  subscription is activated.
- Do not use `DEBUG=True` or the wildcard `ALLOWED_HOSTS` setting in a public
  deployment.
