# Social Media Post Scheduler

A lightweight backend service to schedule and publish social media posts using Playwright automation.

## Features
- Instant and scheduled posts
- Pluggable automation clients (see `backend/automation`)
- Simple CLI for adding and processing posts

## Prerequisites
- Python 3.11+
- Install dependencies: `pip install -r requirements.txt`
- Install Playwright browsers: `playwright install chromium`

## Setup
```bash
git clone <repo>
cd <repo>
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env
```

Note: Do not store real credentials in version control or public README. Put secrets in environment variables or a local `.env` and keep `.env` out of source control.

## Usage
```bash
# Schedule a post
python3 -m backend.main add --caption "Launch" --image "/path/to.png" --schedule-at 2025-12-01T09:00:00

# Publish immediately
python3 -m backend.main post-now --caption "Hello" --image "/path/to.png"

# Run the scheduler to process due posts
python3 -m backend.main run-scheduler
```

- Scheduled posts are persisted in `data/scheduled_posts.json`.

## Security
- Keep credentials out of the README and repository.
- Use environment variables (e.g. `INSTAGRAM_USERNAME`, `INSTAGRAM_PASSWORD`) or a local `.env` file listed in `.gitignore`.

## Tests
Run `pytest` to execute tests.

---

If you want, I can also update `.env.example` or add a `.gitignore` entry for `.env`.
