# Application autofill

Fills Greenhouse, Ashby and Lever application forms in Edge from `profile.json`, attaches your resume, and fills essay answers from a per-job answers file. Other sites (Workday, company portals) get a best-effort pass.

## One-time setup (Windows, about 5 minutes)

1. Install Python 3.12 or newer from https://www.python.org/downloads/ and tick **Add python.exe to PATH** in the installer.
2. Put this `autofill` folder somewhere, for example `C:\Users\muham\autofill`.
3. Open PowerShell in that folder and run:
   ```
   pip install -r requirements.txt
   ```
   No browser download is needed. The tool uses the Edge you already have.
4. Check `profile.json`. Street address and zip are blank on purpose, so forms that need them will flag them for you.

The first run opens a separate Edge window with its own profile, kept in `%LOCALAPPDATA%\autofill-edge-profile`. Sign in to Google or MyGreenhouse there once if a site asks, and it remembers.

## Daily use

- One job: `python autofill.py <job URL> --answers answers\acme-ml-intern.md --resume mle`
- A batch: add rows to `jobs.csv` (url, answers file, mle or swe), then double-click `run.bat`. The next 4 jobs load in other tabs while one is being filled (`--parallel N` to change).
- Just see the questions: `python autofill.py <job URL> --dump`, then send `runs\<job>.md` to Claude to write answers.

## Submitting

`auto_submit` is on in `profile.json`. A form is submitted right after filling only if nothing required is left and no CAPTCHA is showing. Otherwise the tab stays open, fields that need you are outlined red (green = filled), and the terminal lists them. Use `--no-submit` to review everything first.

The tool never solves or works around CAPTCHAs or bot checks. Solve those yourself in the tab.

## What it writes

- `applied.csv`: one row per job (date, company, role, URL, resume, status, fields that needed you). Paste it into the tracker sheet or send it to Claude.
- `runs\<job>.md`: field-by-field report, plus any essay questions without answers.

## Answers files

Markdown, one `## Question` heading per question, answer underneath. Short answers can be bullets like `- Year of graduation: 2028`. Questions are matched loosely, so the heading doesn't have to be word-for-word. An answer containing a placeholder like `[Ali: ...]` is never filled; the field is flagged instead.

Default answers (sponsorship = Yes, authorized to work = Yes, relocate = Yes, co-op enrolled = No, EEO = decline, etc.) live in the `qa` list in `profile.json`. Edit them there.
