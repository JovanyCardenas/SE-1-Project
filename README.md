# Spartan Academic Planner

**SJSU CMPE 131 — Software Engineering I**

Spartan Academic Planner is a Django web app for turning course syllabi into shared deadlines and organizing private assignments, workload estimates, and grades. Group W01 built it for San José State University's CMPE 131 Software Engineering I course.

## What you can do

- Join a course by code, section, and term. Upload a text-based syllabus, review the extracted dates, and publish the verified items to enrolled classmates.
- View assignments in Schedule, Week, or Month. Add personal assignments, mark personal or shared items complete, and estimate your remaining workload. Completion and estimates are private.
- Build a private course gradebook with weighted categories and use What-If Scores to test hypothetical results.
- Browse public course resources, save bookmarks, and post materials for courses you’ve joined.
- Download calendar files, set appearance preferences, and optionally enable email reminders or one-way Google Calendar sync.

## Instructor walkthrough

Follow [Running the project locally](#running-the-project-locally) first. Then register a student account, or create a superuser with `python manage.py createsuperuser` and use **Staff → Admin Tools → Create Demo**. The admin page shows the generated password for the `demo` student account and offers **Login as Demo**. The demo starts with sample personal assignments. Use a regular student account to try publishing resources.

1. **Dashboard and calendar.** Add a dated personal assignment with a time estimate. Find it in the calendar, check the **This Week** dashboard panel, and mark the assignment complete.
2. **Shared syllabus items.** Add or join a course, upload a text-based PDF, review the proposed items, and publish the rows you want to share. The [syllabus parsing guide](docs/SYLLABUS_PARSING.md) describes supported formats.
3. **Gradebook.** Add syllabus categories and weights. Enter a saved score for one item and a hypothetical score for another to compare the two results.
4. **Resources.** Publish a note, link, or file while signed in and enrolled in the course. Bookmark it and look for it under **Saved Resources** on the dashboard.

Email delivery and direct Google sync are optional. File export and the rest of the walkthrough work with local defaults.

## Feature details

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
assignments that still need estimates. Mark items complete from the dashboard or the assignment page to remove them from remaining workload.

Open **Gradebook** and select a course. Create categories and set their weights from the syllabus,
then add scored or ungraded items. You can link shared or personal assignments or enter a manual item.
The gradebook calculates each category by points earned over points possible, then applies the category
weights across scored categories. Use **What-If Scores** to try alternate points without saving them.

### Assignment email reminders

In **Settings → Email Reminders**, opt in, choose personal assignments, shared course items, or both,
and pick one or more reminder times. The planner sends a single digest to your account email on days
with matching assignments. Completed assignments and undated items are excluded.

To enable delivery, set the existing SMTP environment variables, configure DEFAULT_FROM_EMAIL for a
sender your provider accepts, and set EMAIL_REMINDERS_ENABLED=True. Schedule
python manage.py send_assignment_reminders daily in the same environment as the web app.
The command uses the application's current date (UTC by default). Use
python manage.py send_assignment_reminders --dry-run for a count without sending email.

### Public course resources

The Resources page is available without an account while **Course Resource Hub** is enabled.
Signed-in students can post a file, link, or note for a course they are enrolled in. Their
username appears on the public resource. Visitors can search by course, resource title, or author.
Signed-in users can bookmark published items and open them later from the dashboard or **Saved Resources**.
Use **Django Admin → Academics → Course resource folders** and **Course resources** to manage
folders and unpublish items.

Uploaded files are limited to 25 MB and stored in resource_uploads by default. For deployment,
set COURSE_RESOURCE_ROOT to a persistent storage directory outside the public media and static
roots. Use a storage path accessible to each web process serving downloads.

## Roadmap

The [academic planner specification](ACADEMIC_PLANNER_SPEC.md) records the broader design. Future work includes classmate messaging, OCR for scanned syllabi, study-block scheduling, shared grading configuration, and inbound calendar sync.

## Frameworks & Tools

The project uses:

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
- Progressive Web App setup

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

Create a virtual environment with Python 3.12 or 3.13:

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

Run the local checks with `python manage.py check` and `python manage.py test`.

## Running with Docker

Create `.env` using the same instructions above, then build and start the project:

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
