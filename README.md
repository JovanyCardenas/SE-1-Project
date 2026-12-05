# Spartan Academic Planner

**SJSU CMPE 131 — Software Engineering I**

The **Spartan Academic Planner (SAP)** is a student-focused academic planning and productivity web application. It is designed to help college students organize course information, automatically turn syllabi into actionable assignments and events, manage personal academic planning, synchronize calendars, and connect with classmates.

This project is being developed by Group W01 for CMPE 131 while following the software engineering process, including planning, requirements, design, implementation, testing, documentation, and deployment.

## Minimum acceptance release

The November 14 local release adds private manual assignments with optional course/date, notes,
completion, editing, cancellation, and confirmed deletion. Open Dashboard > Add Assignment
or My personal assignments. These records remain private and separate from shared calendar items.
Run migrations after updating. Run `python manage.py test` for automated checks.
The assignment submission document and acceptance setup files are distributed separately.
This iteration has not been pushed or deployed.

## Project Status

**Current Phase:** early implementation, with a local syllabus extraction and review prototype.

Implemented: account registration/login and profiles; admin controls; SJSU course creation/joining;
text-PDF syllabus extraction; private editable review drafts; publishing verified dated or undated
course items; and course, dashboard, and schedule, week, and month calendar views. The parser identifies assessments and
class schedules, and retains grading, meeting, and course information as private reference findings.
All extraction runs locally, without an external AI API.

To try syllabus parsing, sign in, open **Courses → Add or join a course**, then **Upload syllabus**.
Review the extracted rows and click **Publish selected items**. No assignments are created before review.
Run `python manage.py migrate` after installing dependencies to create the academic tables.

See [Syllabus Parsing](docs/SYLLABUS_PARSING.md) for supported formats, limits, and test instructions. Extraction is
heuristic and requires human review; it is not validated for arbitrary syllabi.
Personal grades, shared grading settings, messaging, OCR, and importing external calendar events are still planned.

## Core Idea

Students often manage academic information across syllabi, LMS pages, calendars, emails, and personal notes. SAP is intended to reduce that manual work by creating a shared course layer and a private student planning layer.

When multiple students are taking the same exact class, they can use the same course record and the same verified syllabus-generated assignments instead of independently recreating the same information.

Each student can then add their own private assignments, events, reminders, notes, completion status, grades, and study planning information.

## Planned Features

### Syllabus Parsing

- Upload a course syllabus.
- Extract assignments, quizzes, exams, projects, deadlines, grading information, and important course events.
- Review and verify parser results before publishing them.
- Automatically create shared course assignments/events from verified syllabus data.
- Reuse the parsed syllabus and shared course items for other students who join the same exact class.

### Shared Courses

A shared course record is planned to include:

- Class name
- Short name/course code
- Course section
- Semester
- Year
- Syllabus file

Students enrolled in the same exact course offering can share course-level information while keeping their personal academic data private.

### Shared vs. Personal Academic Items

**Shared course items** may include:

- Syllabus-generated assignments
- Exams
- Quizzes
- Projects
- Course deadlines
- Shared grading categories

**Personal student items** may include:

- Manually created assignments
- Study sessions
- Personal reminders
- Personal course events
- Completion status
- Personal notes
- Scores/grades
- Estimated effort

Items that were not generated from the syllabus should be clearly marked by their source, such as `MANUAL` or `CALENDAR_SYNC`.

### Calendar Integration

In **Settings → Calendar Exports**, choose all dated assignments, personal assignments, or shared
items from enrolled courses. **Download .ics** creates a snapshot for Apple Calendar, Outlook,
Google Calendar, and other apps that import iCalendar files. Downloading again creates a new
snapshot. In Google Calendar on a computer, open **Settings → Import & export**, select the file,
and choose the destination calendar. This workflow does not need a Google Cloud project or OAuth
credentials. Import into a separate calendar if you want to replace a previous snapshot easily.

Google Calendar export sends titles, due dates, and course labels as all-day events to a dedicated
**Spartan Planner** calendar. Private notes and resource links stay in the planner. Connect your Google
account and use **Sync Now** to reflect changed or removed assignments. Make edits in Spartan Planner.
Disconnecting stops future exports and leaves the existing calendar in Google. You can remove it or
revoke Spartan Planner’s Google access from your Google account.

To enable optional Google Calendar sync:

1. Enable the Google Calendar API in Google Cloud and create a **Web application** OAuth client.
   Configure the OAuth consent screen and add test users while testing. Register the exact redirect
   URI, such as `http://127.0.0.1:8000/settings/calendar/google/callback/` for local development.
   Use your deployed HTTPS origin for production.
2. Set `GOOGLE_CALENDAR_CLIENT_ID`, `GOOGLE_CALENDAR_CLIENT_SECRET`,
   `GOOGLE_CALENDAR_REDIRECT_URI`, and `GOOGLE_CALENDAR_TOKEN_KEY` in your environment.
   Generate a dedicated token encryption key with
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
   Keep the key stable and private. Changing it requires users to reconnect. Run
   `python manage.py migrate` after installing the requirements.
3. As a superuser, enable **Google Calendar Sync** under **Staff → Feature Toggles**. It is off by
   default. Turning it off pauses new syncs. Calendar file downloads remain available.
4. For periodic exports, schedule `python manage.py sync_google_calendars` in the same
   environment as the web app. Users can also sync manually from Settings.

### Weekly workload and gradebooks

Set **Estimated time (minutes)** when editing a personal assignment or under **My Time Estimate**
on a shared course item. Open **Weekly Workload** from the dashboard to see the due-date totals and
assignments that still need estimates.

Open **Gradebook** and select a course. Create categories and set their weights from the syllabus,
then add scored or ungraded items. You can link shared or personal assignments or enter a manual item.
The gradebook calculates each category by points earned over points possible, then applies the category
weights across scored categories. Use **What-If Scores** to try alternate points without saving them.

### Assignment email reminders

In **Settings → Email Reminders**, opt in, choose personal assignments, shared course items, or both,
and pick one or more reminder times. The planner sends a single digest to your account email on days
with matching assignments. Completed personal tasks and undated items are excluded.

To enable delivery, set the existing SMTP environment variables, configure DEFAULT_FROM_EMAIL for a
sender your provider accepts, and set EMAIL_REMINDERS_ENABLED=True. Schedule
python manage.py send_assignment_reminders daily in the same environment as the web app.
The command uses the application's current date (UTC by default). Use
python manage.py send_assignment_reminders --dry-run for a count without sending email.

### Public course resources

The Resources page is available without an account while **Course Resource Hub** is enabled.
Signed-in students can post a file, link, or note for a course they are enrolled in. Their
username appears on the public resource. Visitors can search by course, resource title, or author.
Use **Django Admin → Academics → Course resource folders** and **Course resources** to manage
folders and unpublish items.

Uploaded files are limited to 25 MB and stored in resource_uploads by default. For deployment,
set COURSE_RESOURCE_ROOT to a persistent storage directory outside the public media and static
roots. Use a storage path accessible to each web process serving downloads.

### Classmates, Privacy, and Communication

Students should be able to see and communicate with other students enrolled in the same course.

Users can set their account to **private**. In private mode:

- Other classmates do not see the user's identifying profile information in the normal classmate list.
- Other students cannot initiate communication with the private user.
- The private user can choose to message another student first.
- After the private user initiates contact, their identity can be shared with that student within the conversation without making the profile public to everyone else.

### Academic Planning

Additional planned planner features include:

- Calendar and upcoming-deadline views
- Weekly workload summaries
- Estimated study time
- Crunch-week indicators
- Assignment completion tracking
- Grade projections and hypothetical grade scenarios
- Customizable student planning views

## High-Level Data Concept

```text
Shared Course
├── Course information
├── Syllabus
├── Syllabus-generated assignments
├── Syllabus-generated events
└── Shared grading information

Student Enrollment
└── connects each user to the shared course

Private Student Layer
├── Completion status
├── Scores / grades
├── Personal notes
├── Manual assignments
├── Study sessions
├── Personal events
└── Calendar connections
```

The main design principle is:

> **Shared academic information should be created once, while personal planning information remains unique to each student.**

## Frameworks & Tools

Current/planned project tools include:

- Python
- Django
- HTML
- CSS
- JavaScript
- SQLite for local development
- PostgreSQL for deployment
- Docker
- GitHub
- GitHub Actions
- GitHub Wiki
- Render
- Progressive Web App setup

Additional integrations or dependencies may be added as development begins, including syllabus parsing and calendar synchronization libraries/APIs.

## Team Members

- Jovany Cardenas Vargas
- Fawad Afzal
- Terence Aung
- Aman Bose

## Repository Workflow

This repository uses a protected `main` branch.

Team workflow:

1. Pull the latest `main`.
2. Create a new branch.
3. Make changes.
4. Commit changes.
5. Push the branch.
6. Open a pull request.
7. Wait for GitHub Actions to pass.
8. Get a teammate review.
9. Merge into `main`.

Basic commands:

```bash
git checkout main
git pull origin main
git checkout -b feature/example-name

# Make changes

git add .
git commit -m "Describe the change"
git push -u origin feature/example-name
```

See the project's Git Workflow documentation for the full team workflow.

## Running the Project Locally

Clone the repository:

```bash
git clone https://github.com/JovanyCardenas/SE-1-Project.git
cd SE-1-Project
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on macOS/Linux:

```bash
source .venv/bin/activate
```

Activate it on Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and generate a unique Django secret key:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Paste the output into `SECRET_KEY` in `.env`. The local defaults use SQLite.
Email reminders, Google Calendar sync, and automatic admin creation are optional.

Run migrations:

```bash
python manage.py migrate
```

Start the development server:

```bash
python manage.py runserver
```

Open:

```text
http://127.0.0.1:8000/
```

## Running with Docker

Build and start the project:

```bash
docker compose up --build
```

Run migrations:

```bash
docker compose exec web python manage.py migrate
```

Create an admin user:

```bash
docker compose exec web python manage.py createsuperuser
```

Stop the containers:

```bash
docker compose down
```

## Documentation

Project documentation can be maintained in the repository and GitHub Wiki.

Suggested documentation areas include:

- Project Overview
- Academic Planner Specification
- Requirements
- User Stories
- Database Design
- Syllabus Parser
- Calendar Synchronization
- Privacy & Messaging
- Testing Plan
- Git Workflow
- Setup Guide
- Meeting Notes

## Deployment

The project is planned to be deployed using Render.

Deployment may include:

- Render Python web service
- Render PostgreSQL database
- Gunicorn
- WhiteNoise for static files
- Environment variables for production settings

## License

TBD
