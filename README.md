# CollegeBox Project Study Guide

This document describes the complete CollegeBox codebase as it exists in this repository. It is intended as a practical study guide for understanding the project structure, database, request flow, and feature implementation.

## 1. Project Summary

CollegeBox is a Django educational resource platform with three main areas:

1. **Resource marketplace**
   - Action research documents
   - Lesson plans
   - Approval, filtering, search, purchase, delivery, and PDF personalization

2. **Q-Quix examination system**
   - Examination categories
   - Subjects
   - Multiple-choice questions
   - Timed attempts
   - Saved progress
   - Results
   - History
   - User dashboards
   - Leaderboards
   - Staff question management

3. **Legal and account support**
   - Terms and policy pages
   - Django account authentication
   - Email and social-account support through django-allauth

The project uses:

- Django 6.1.3
- SQLite for local development
- PostgreSQL when `POSTGRES_DB` is configured
- Django Templates for server-rendered HTML
- django-allauth for accounts and authentication
- django-jazzmin for the admin interface
- Paystack for resource payments
- PyMuPDF for PDF personalization and watermarking
- Plain CSS and JavaScript in addition to templates

---

# 2. Top-Level Structure

```text
CollegeBox/
|-- manage.py                    # Django command-line entry point
|-- db.sqlite3                   # Local SQLite database
|-- requirements.txt             # Python dependencies
|-- README.md                    # Currently a short/empty project placeholder
|
|-- engine/                      # Django project configuration
|   |-- settings.py
|   |-- urls.py
|   |-- wsgi.py
|   `-- asgi.py
|
|-- base_app/                    # Main website and resource marketplace
|   |-- models.py
|   |-- views.py
|   |-- urls.py
|   |-- forms.py
|   |-- admin.py
|   |-- decorators.py
|   |-- sitemaps.py
|   |-- migrations/
|   `-- tests.py
|
|-- q_quix/                      # Examination, ranking, and staff quiz system
|   |-- models.py
|   |-- views.py
|   |-- urls.py
|   |-- forms.py
|   |-- exam_engine.py
|   |-- rankings.py
|   |-- admin.py
|   |-- migrations/
|   |-- management/
|   `-- templates/q_quix/
|
|-- legal/                       # Policy pages
|   |-- views.py
|   |-- urls.py
|   |-- models.py
|   |-- admin.py
|   `-- migrations/
|
|-- templates/                   # Shared and base-app templates
|-- static/                      # CSS, JavaScript, and images
|-- media/                       # Uploaded documents and images
|-- staticfiles/                 # Collected static files if collectstatic is run
`-- v/                            # Local Python virtual environment
```

The `v/` directory is an environment directory and should not be committed as project source.

---

# 3. Request Routing

## 3.1 Root URL Configuration

[engine/urls.py](engine/urls.py) is the master router.

```text
/admin/                         Django/Jazzmin admin
/q-quix/                        Q-Quix application
/accounts/                      django-allauth authentication
/legal/                         Legal/policy application
/                               base_app website and marketplace
/media/...                      Uploaded media files in development
```

The application is therefore organized using Django URL inclusion:

```text
Browser request
    -> engine/urls.py
    -> app-level urls.py
    -> app view function
    -> ORM/model operation
    -> template and/or HTTP response
```

## 3.2 Main Marketplace Routes

[base_app/urls.py](base_app/urls.py) includes:

- `/` — home page
- `/all_action_research` — action research catalogue
- `/all_lesson_plan` — lesson plan catalogue
- `/search/` — search
- `/all_topics/` — subject/topic listing
- `/action-research/<id>/view/` — research preview/payment
- `/lesson-plan/<id>/view/` — lesson plan preview/payment
- `/view_or_download_any_file/...` — authorized document delivery
- `/buy/action-research/<id>/` — start research purchase
- `/buy/lesson-plan/<id>/` — start lesson plan purchase
- `/paystack/callback/` — verify Paystack payment
- `/my-store/` — paid purchases for the current user
- `/action_research_dashboard/` — staff research management
- `/lesson_plan_dashboard/` — staff lesson plan management

## 3.3 Q-Quix Routes

[q_quix/urls.py](q_quix/urls.py) includes:

- `/q-quix/` — Q-Quix home
- `/q-quix/exam/` — exam selection
- `/q-quix/exam/start/` — start or switch an attempt
- `/q-quix/exam/<uuid>/` — take/resume exam
- `/q-quix/exam/<uuid>/result/` — results
- `/q-quix/question-history/` — latest question history
- `/q-quix/leaderboards/` — overall leaderboard
- Category, subject, and question leaderboard views
- `/q-quix/dashboard/` — user dashboard
- `/q-quix/users/<id>/` — public profile
- `/q-quix/staff/` — staff dashboard
- `/q-quix/staff/manage/<resource>/` — staff list/create/edit flows

---

# 4. Database Configuration

## 4.1 Local Database

If `POSTGRES_DB` is not set, Django uses:

```text
CollegeBox/db.sqlite3
```

This is appropriate for local development and makes database models easy to inspect.

## 4.2 PostgreSQL Configuration

If `POSTGRES_DB` is set, Django uses PostgreSQL. Relevant environment variables:

- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `POSTGRES_HOST`
- `POSTGRES_PORT`

## 4.3 Environment-Based Settings

The project loads `.env` using `python-dotenv`. Important settings include:

- `SECRET_KEY`
- `DEBUG`
- `PAYSTACK_PUBLIC_KEY`
- `PAYSTACK_SECRET_KEY`
- `EMAIL_HOST_USER`
- `EMAIL_HOST_PASSWORD`
- `DEFAULT_FROM_EMAIL`
- `POSTGRES_*`
- `Q_QUIX_RANKING_BENCHMARK_CORRECT_ANSWERS`

The settings allow every host through `ALLOWED_HOSTS = ["*"]`, which is convenient for development but should be restricted in production.

---

# 5. Database Models

The Django ORM adds a primary key to each model unless one is explicitly declared. Django's built-in `auth_user` model is also used.

## 5.1 Built-In Django Models

The project uses Django built-in tables for:

- `auth_user`
- `auth_group`
- `auth_permission`
- `django_session`
- `django_admin_log`
- `django_content_type`
- `django_migrations`
- `django_site`
- Account-email records
- Social-account records

The custom models relate primarily to `auth_user`.

---

## 6. base_app Database

[base_app/models.py](base_app/models.py) contains the marketplace models.

## 6.1 ActionResearchModel

Represents an action research document.

Important fields:

- `topic`
- `subject`
- `researcher`
- `file`
- `price`
- `chapter`
- `date_uploaded`
- `updated_at`
- `is_approved`

File storage location:

```text
media/uploads/
```

The model defines an absolute URL for its read view. The `is_approved` field indicates whether staff have approved it for public use.

## 6.2 LessonPlanModel

Represents a lesson plan.

Important fields:

- `subject`
- `class_level`
- `term`
- `week`
- `strand`
- `sub_strand`
- `indicator`
- `file`
- `price`
- `uploaded_by`
- `is_approved`
- `created_at`
- `updated_at`

File storage location:

```text
media/lesson_plans/
```

Supported class levels include KG 1 through Basic 9. Terms are First, Second, or Third Term.

## 6.3 PurchaseModel

Represents a payment for exactly one paid resource.

Fields:

- `user` — foreign key to `auth_user`
- `action_research` — optional foreign key
- `lesson_plan` — optional foreign key
- `amount`
- `reference`
- `status`
- `purchased_at`
- `paid_at`

Statuses:

- `PENDING`
- `PAID`
- `FAILED`

Relationships:

```text
auth_user 1 ---- many PurchaseModel
ActionResearchModel 1 ---- many PurchaseModel
LessonPlanModel 1 ---- many PurchaseModel
```

`clean()` prevents a purchase from containing both documents or neither document. The database and views use the `reference` as a unique Paystack transaction key.

Purchase foreign keys use `PROTECT`, preventing deletion of a purchased resource. The user foreign key uses `CASCADE`, so deleting a user deletes that user's purchases.

---

# 7. Q-Quix Database

[q_quix/models.py](q_quix/models.py) contains the examination models.

## 7.1 ExamCategory

Represents an examination group, for example BECE or WASSCE-style categories.

Fields:

- `name`
- `slug`
- `description`
- `is_active`
- `created_by`
- `created_at`
- `updated_at`

Relationship:

```text
ExamCategory 1 ---- many Subject
```

Category names are unique without regard to letter case.

## 7.2 Subject

Represents a subject inside a category.

Fields:

- `category`
- `name`
- `slug`
- `description`
- `is_active`
- `created_by`

Constraints:

- A subject slug is unique within a category.
- A subject name is unique without regard to letter case within a category.

## 7.3 Question

Represents one multiple-choice question.

Fields:

- `subject`
- `text`
- `image`
- `option_a`
- `option_b`
- `option_c`
- `option_d`
- `option_e`
- `correct_option`
- `time_limit_seconds`
- `explanation`
- `is_active`
- `created_by`
- timestamps

Only A-D are required. E is optional and is required only when E is selected as the correct answer.

Questions use `PROTECT` against deletion when related records depend on them. This preserves exam history.

## 7.4 ExamAttempt

An exam attempt has a UUID primary key.

Fields:

- `id`
- `user`
- `subject`
- `status`
- `started_at`
- `submitted_at`
- `current_position`
- `total_questions`
- `correct_answers`
- `wrong_answers`
- `unanswered_questions`
- `skipped_questions`
- `final_score`
- `score_applied`
- `accuracy_percent`

Statuses:

- `in_progress`
- `submitted`
- `timed_out`

Deleting a user removes their attempts. Changing or deleting a subject is protected if attempts use it.

## 7.5 AttemptQuestion

This is the link between an exam attempt and one question.

Fields:

- `attempt`
- `question`
- `position`
- `time_limit_seconds`
- `question_started_at`
- `question_expires_at`
- `status`
- `selected_option`
- `is_correct`
- `answered_at`
- `left_at`

Statuses:

- `pending`
- `answered`
- `skipped`
- `timed_out`

Constraints ensure:

- A question appears only once per attempt.
- A position is unique within an attempt.

Deleting an attempt deletes its attempt-question records. Deleting a question is protected.

## 7.6 QQuixProfile

Stores cumulative Q-Quix information for a user.

Fields:

- `user` — one-to-one
- `profile_picture`
- `joined_at`
- `updated_at`
- `cumulative_points`
- `cumulative_correct_answers`
- `cumulative_wrong_answers`
- `cumulative_unanswered_questions`
- `cumulative_skipped_questions`
- `completed_examinations`

The profile has a one-to-one relationship with `auth_user`.

---

# 8. Database Relationship Map

```text
auth_user
  |
  | 1-to-many
  +-- PurchaseModel
  |     +-- ActionResearchModel OR LessonPlanModel
  |
  | 1-to-many
  +-- ExamAttempt
  |     +-- Subject
  |           +-- ExamCategory
  |           +-- Question
  |                 +-- AttemptQuestion
  |
  | 1-to-one
  +-- QQuixProfile
```

Detailed database relationships:

```text
ActionResearchModel --< PurchaseModel >-- auth_user
LessonPlanModel     --< PurchaseModel >-- auth_user

ExamCategory --< Subject --< Question --< AttemptQuestion
                                 \           ^
                                  \           |
                                   +-- ExamAttempt -- auth_user
```

The `AttemptQuestion` table is the exam transaction record. It preserves:

- Which questions were assigned
- Their positions
- Answer selection
- Correctness
- Timeout and skip state
- Timer information

This is the key table for history and rankings.

---

# 9. Marketplace Data Flow

## 9.1 Browse Documents

```text
GET catalogue page
    -> base_app view
    -> filter/sort is_approved or other fields
    -> catalogue template
```

Public document listings are built from `ActionResearchModel` and `LessonPlanModel`.

Staff can filter, search, approve, upload, and edit documents in the custom dashboards. Public templates depend on approval fields even though no central public query helper forces filtering in every view.

## 9.2 Document Preview and Purchase Decision

```text
User opens preview
    -> preview view loads document
    -> free document or already purchased?
       |-- yes -> document delivery view
       |-- no  -> document payment preview
```

For paid documents:

1. The user must authenticate.
2. A successful `PurchaseModel` status must exist for the user and document.
3. Only after that does delivery proceed.

## 9.3 Paystack Initialization

The purchase flow begins in [base_app/views.py](base_app/views.py).

```text
User clicks Buy
    -> login required
    -> load document
    -> check for existing PAID purchase
    -> check price
    -> confirm email
    -> for PDF, confirm first and last name
    -> create PENDING PurchaseModel
    -> initialize transaction with Paystack
    -> redirect to Paystack authorization URL
```

The transaction reference is stored in `PurchaseModel.reference`.

The amount is converted to pesewas because Paystack receives `amount * 100`.

## 9.4 Paystack Verification

```text
Paystack redirects to callback
    -> load PurchaseModel by reference and user
    -> verify with Paystack API
    -> compare:
       status = success
       reference = stored reference
       amount = stored amount in pesewas
       currency = GHS
    -> PAID: set paid_at
    -> FAILED: mark failed
    -> generate/download document
    -> send document by email
```

The callback cannot confirm ownership for an arbitrary reference belonging to another user because it queries with both reference and current user.

If a failed email send occurs after successful payment, access remains available in My Store and an error message explains that the email did not arrive.

## 9.5 Document Delivery

```text
Document delivery view
    -> validate status/action_research or lesson_plan
    -> load file
    -> if paid:
       require authentication
       require PAID purchase
    -> read original uploaded file
    -> if paid PDF:
       personalize copy
       -> replace Name:
       -> replace Email:
       -> optionally add action-research watermark
    -> return inline or attachment response
```

The original uploaded PDF is never modified. A personalized copy is generated in memory using PyMuPDF.

Action research PDFs receive:

```text
DO NOT SUBMIT THIS FILE AS YOUR PROJECT, ONLY LEARN FROM IT
```

as a diagonal watermark on every page.

---

# 10. Q-Quix Data Flow

## 10.1 Start an Exam

```text
User selects category and subject
    -> POST /q-quix/exam/start/
    -> validate ExamSelectionForm
    -> find active attempt
    -> if no active attempt:
       create ExamAttempt
       select active questions
       exclude already resolved questions
       shuffle questions
       create AttemptQuestion rows
       start first question timer
    -> redirect to exam page
```

A question is considered resolved for future exam selection if it is:

- Answered
- Skipped
- Timed out

This prevents a user repeatedly receiving a resolved question.

## 10.2 Active Attempt Rule

A user may have at most one `in_progress` attempt.

If the user submits a new subject while an attempt is active, the system switches the subject rather than creating a second attempt. It:

1. Keeps completed rows before the current position.
2. Removes unresolved rows from the current position onward.
3. Loads active questions from the selected subject.
4. Excludes already resolved questions and questions used earlier in the attempt.
5. Shuffles the new questions.
6. Updates the subject and total question count.

## 10.3 Timer Flow

Every `AttemptQuestion` can have:

- `question_started_at`
- `question_expires_at`
- `time_limit_seconds`

The timer starts:

- When the first question is created
- When advancing to the next question
- When a question is first rendered and has no existing timer

If time expires:

```text
status = timed_out
selected_option = empty
is_correct = null
```

The timeout reveal page then requires a continue action.

## 10.4 Answer Actions

An exam POST can represent:

- `answer`
- `skip`
- `leave`
- `timeout`
- `continue`

Answer flow:

```text
Validate selected option
    -> compare against correct_option
    -> status = answered
    -> is_correct = true/false
    -> answered_at = now
    -> advance current_position
```

Skip flow:

```text
status = skipped
selected_option = empty
is_correct = null
advance current_position
```

Leaving a pending exam saves progress and lets the user resume it later.

## 10.5 Finalization

Finalization is triggered when the current position passes the total question count.

It runs transactionally and:

1. Locks the attempt.
2. Locks or creates the user's Q-Quix profile.
3. Loads all attempt questions.
4. Converts unresolved pending questions to timed out.
5. Calculates correct, wrong, unanswered, and skipped counts.
6. Calculates final score.
7. Calculates accuracy.
8. Marks the attempt submitted.
9. Updates cumulative profile totals.
10. Prevents a second application of the score.

The `score_applied` field protects against applying the same attempt more than once.

## 10.6 Scoring

The attempt score formula is:

```text
score =
    correct_answers * 3
    - wrong_answers
    + unanswered_questions * 0.3
```

Skipped questions add zero points.

The accuracy formula is:

```text
accuracy = correct_answers / (correct_answers + wrong_answers) * 100
```

Unanswered and skipped questions are excluded from the accuracy denominator.

## 10.7 Cumulative Profile

Finalization adds results to `QQuixProfile`:

- `cumulative_points`
- `cumulative_correct_answers`
- `cumulative_wrong_answers`
- `cumulative_unanswered_questions`
- `cumulative_skipped_questions`
- `completed_examinations`

## 10.8 Ranking Flow

Rankings are calculated from resolved `AttemptQuestion` rows rather than a separate ranking table.

For each active user, ranking code counts:

- Correct answered questions
- Wrong answered questions
- Timed-out questions
- Skipped questions
- Completed examinations

It then calculates points and sorts users by:

1. Total points
2. Correct answer count
3. Attempted answer count

Users receive a competition rank. If multiple users have exactly the same score, the next rank skips according to their position in the ordered list.

Leaderboards exist for:

- Overall platform
- Category
- Subject
- Individual question

---

# 11. User Dashboard and Profiles

The user dashboard requires login.

It shows:

- Cumulative profile totals
- Overall ranking
- Category rankings
- Subject rankings
- Active exam state
- Profile picture upload

Profile pictures are stored in:

```text
media/q_quix/profiles/
```

The upload form limits images to 5 MB.

Public profiles show rankings only for users who have attempted at least one question. Public profiles do not expose all private account fields.

---

# 12. Question History

Question history displays the latest resolution of each question for the current user.

It includes:

- Answered
- Skipped
- Timed out

The latest record is selected using timestamps and attempt/question ordering. It supports:

- Category filtering
- Subject filtering
- Pagination
- AJAX partial loading

The history template can display every option and mark:

- Correct option
- Selected option

---

# 13. Staff Administration

CollegeBox has two staff management areas.

## 13.1 Django/Jazzmin Admin

Available in `/admin/`.

Jazzmin registers:

- Action research
- Lesson plans
- Purchases
- Examination categories
- Subjects
- Questions
- Exam attempts
- Attempt questions
- Q-Quix profiles
- Permissions

## 13.2 Custom Staff Dashboard

The custom resource staff dashboard manages Q-Quix categories, subjects, and questions.

It supports:

- Listing
- Search
- Category/subject filtering
- Creation
- Editing
- Question preview
- Question active/inactive toggling

Staff views use `staff_member_required`, meaning the user must have staff status.

The base-app staff dashboards require `staff_member_required` and support:

- Action research overview and file lists
- Lesson plan overview and file lists
- Upload
- Edit
- Approval state
- Search and filters

---

# 14. Authentication and Account Flow

Authentication is handled by Django plus django-allauth.

Settings:

- Login is by email.
- Sign-up fields are email and password.
- Login redirects to `/`.
- Logout redirects to `/`.
- Site ID is `1`.

Authentication middleware and allauth middleware must be present in the request stack.

Protected features:

- Purchase flow
- Document downloads
- My Store
- Complete Profile
- Q-Quix exam selection
- Q-Quix exams
- Q-Quix dashboard
- Staff pages

---

# 15. Templates and Front-End Structure

## 15.1 Shared Templates

The project has templates in:

- `templates/pages/`
- `templates/account/`
- `templates/dashboard/`
- `templates/legal/`
- `templates/q_quix/`
- `q_quix/templates/q_quix/`

Django template directories include both:

1. The top-level `templates/` directory.
2. Templates inside installed apps.

## 15.2 Static Assets

Static assets are under `static/`:

- Brand styles
- Home styles
- Q-Quix styles
- Dashboard styles
- Admin customization
- JavaScript for home and Q-Quix behavior

With `DEBUG=False`, Django uses compressed manifest storage and WhiteNoise.
Run `python manage.py collectstatic` before deployment; generated URLs include
content hashes and receive long-lived immutable cache headers. Development keeps
ordinary static storage so local asset edits do not require collection.

On PythonAnywhere, the `/static/` mapping can point directly to `STATIC_ROOT`
after collection to serve assets outside the Django workers. Such a mapping
bypasses WhiteNoise; the hashed URLs still ensure changed assets get new URLs.

Uploaded files are under `media/`.

---

# 16. Email and External Services

## 16.1 SMTP

The project uses Gmail SMTP for:

- Email backend
- Password reset/account emails
- Purchased document delivery

Relevant environment variables:

- `EMAIL_HOST_USER`
- `EMAIL_HOST_PASSWORD`
- `DEFAULT_FROM_EMAIL`

Email delivery for purchases attaches the personalized document.

## 16.2 Paystack

Paystack endpoints used:

- Initialize: `https://api.paystack.co/transaction/initialize`
- Verify: `https://api.paystack.co/transaction/verify/<reference>`

The secret key must be configured before a payment can initialize.

---

# 17. Migration History

The project is migration-driven.

Migration history indicates:

- `base_app` has migrations 0001 through 0025.
- `q_quix` has migrations 0001 through 0019.
- Django built-in apps have migrations.
- `legal` is configuration-only in the current code and has no migrations.

The migration state was checked and no missing model migrations were detected.

To create and apply migrations:

```powershell
python manage.py makemigrations
python manage.py migrate
```

---

# 18. Development Commands

## Run the server

```powershell
python manage.py runserver
```

## Open Django shell

```powershell
python manage.py shell
```

## Check configuration

```powershell
python manage.py check
```

## Migration check

```powershell
python manage.py makemigrations --check --dry-run
```

## Apply migrations

```powershell
python manage.py migrate
```

## Run tests

```powershell
python manage.py test
```

## Collect static files

```powershell
python manage.py collectstatic
```

---

# 19. Recommended Reading Order

To study the project in an efficient order:

1. [engine/settings.py](engine/settings.py)
2. [engine/urls.py](engine/urls.py)
3. [base_app/models.py](base_app/models.py)
4. [base_app/urls.py](base_app/urls.py)
5. [base_app/views.py](base_app/views.py)
6. [base_app/forms.py](base_app/forms.py)
7. [q_quix/models.py](q_quix/models.py)
8. [q_quix/urls.py](q_quix/urls.py)
9. [q_quix/exam_engine.py](q_quix/exam_engine.py)
10. [q_quix/rankings.py](q_quix/rankings.py)
11. [q_quix/views.py](q_quix/views.py)
12. [q_quix/forms.py](q_quix/forms.py)
13. Template directories
14. [legal/views.py](legal/views.py)

---

# 20. Major Cross-App Flows

## 20.1 Account to Purchase

```text
django-allauth account
    -> auth_user
    -> complete profile updates name
    -> preview document
    -> Paystack
    -> PurchaseModel PAID
    -> document delivery
    -> My Store
```

## 20.2 Staff Upload to Public Resource

```text
Staff member
    -> custom dashboard or Django admin
    -> upload resource
    -> file saved under media/
    -> is_approved set
    -> public catalogue/view
```

## 20.3 Account to Exam Attempt

```text
auth_user
    -> QQuixProfile
    -> ExamSelectionForm
    -> ExamAttempt
    -> AttemptQuestion records
    -> result
    -> profile cumulative updates
    -> ranking queries
```

---

# 21. Important Model and Table Names

## base_app

- `base_app_actionresearchmodel`
- `base_app_lessonplanmodel`
- `base_app_purchasemodel`

## q_quix

- `q_quix_examcategory`
- `q_quix_subject`
- `q_quix_question`
- `q_quix_examattempt`
- `q_quix_attemptquestion`
- `q_quix_qquixprofile`

## django built-in

- `auth_user`
- `django_session`
- `django_migrations`
- `django_admin_log`
- `django_content_type`
- `auth_permission`

---

# 22. Important Invariants

These rules are central to the application:

1. A purchase must contain one and only one document.
2. A paid purchase requires a `PAID` record tied to the correct user and document.
3. Paystack verification must match the stored reference, amount, currency, and success status.
4. Original PDF files are not changed.
5. A paid PDF copy is personalized for the purchaser.
6. A user has at most one `in_progress` exam attempt.
7. A resolved question is excluded from future attempts.
8. A question can occur only once in an exam attempt.
9. An attempt position can occur only once in an attempt.
10. Finalization applies cumulative score only once.
11. Scores use 3 points for correct, -1 for wrong, and 0.3 for unanswered/timed-out.
12. Skips earn no points.
13. Staff pages require staff status.

---

# 23. Current Configuration Notes

- Django system checks currently report no errors.
- Django reports two Jazzmin warnings: `sidebar_nav_compact` and `button_small_text` are not recognized by the installed Jazzmin configuration.
- `makemigrations --check --dry-run` reports no model changes missing migrations.
- Legal has no database migrations because its current content is code-based.
- The virtual environment is stored in `v/` and should not be treated as application source.

---

# 24. Suggested Next Study Exercises

1. Trace `/buy/action-research/<id>/` from URL to Paystack callback.
2. Inspect a `PurchaseModel` record and explain every field.
3. Start a Q-Quix attempt and map its records to `ExamAttempt` and `AttemptQuestion`.
4. Answer, skip, and time out questions; compare the database states.
5. Finalize an attempt and identify exactly what changes in `QQuixProfile`.
6. Use Django shell to calculate a user's overall and subject rank.
7. Inspect a paid PDF before and after personalization.
8. Use the Django admin to upload and approve a document.
9. Add a category, subject, and question in the custom staff area.
10. Diagram one complete browser request from URL resolver through ORM to template response.

