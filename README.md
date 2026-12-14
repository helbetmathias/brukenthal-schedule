# Brukenthal Schedule · PDF scraper

This Python program converts the school’s published timetables into [timetable.json](timetable.json). The separate **orar-brukenthal-app** React frontend fetches that file from the main branch and displays a daily timetable for each class. A data update needs no frontend deployment.

## Run the tests

Use Python 3.11 and a virtual environment. On Windows activate it with `.venv\Scripts\Activate.ps1`.

```sh
python -m venv .venv
source .venv/bin/activate  # macOS or Linux
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Tests use synthetic data and mocked network boundaries. To try a live import, run `python scraper.py` from an empty scratch directory using the script’s absolute path. Leave WORKER_AUTH_KEY and FORCE_UPDATE unset. This contacts the school and can write timetable.json in your current directory.

## How updates work

[Update Schedule](.github/workflows/update.yml) runs at minute 23 every four hours on weekdays and hourly on weekends in Europe/Bucharest. These are requested start times. GitHub may delay or skip runs.

The scraper downloads school-hosted PDF links with orar in the filename and checks their SHA-256 digests. Identical inputs skip parsing. Run a manual dispatch after a parser change to reprocess unchanged files. An identical result leaves the feed untouched. Missing levels, conflicting dates, duplicate periods or tables covering fewer than half the classes fail the run before replacement. Check the original document if a special program triggers a guard.

[calendar_grid.py](calendar_grid.py) groups adjacent glyphs from the same PDF drawing command, reads vertical borders for merged cells and maps bilingual headers to dates. This assumes a text-based PDF with grid lines. Scans and uncertain layouts require review.

The updater commits changed JSON to main. An optional worker receives a notification when calendar content changes. Only maintainers configure its credential in Actions secrets.

## Feed format

A synthetic example of one class and one day follows. The full feed also carries source metadata for liceu and gimnaziu.

```json
{
  "updated_at": "01.01.2026 10:00",
  "sources": {"liceu": {"source_pdfs": ["https://example.org/demo.pdf"]}},
  "calendar": {"9A": {"2026-01-05": {"lessons": ["8:00-8:50 | Demo-XX"], "note": "Demo"}}},
  "schedule": {"9A": {"Luni": ["8:00-8:50 | Demo-XX"], "Marti": []}},
  "day_notes": {"9A": {"Luni": "Demo"}}
}
```

Keys run from Luni through Marti, Miercuri, Joi and Vineri. Each lesson contains a time range, a pipe and a subject with an optional teacher code. The calendar maps class and ISO date to lessons and an optional note. A missing date means unavailable. A published empty list is a free day for that class. The schedule and day_notes fields remain for older clients and represent a single week. The timestamp uses Bucharest time.

## Community impact

The [school’s timetable page](https://brukenthal.ro/orar-elevi/) credits the student who built [Brukenthal Schedule](https://orar.mathy.li/), links to the class view and offers a feedback form.

In the 30 days ending December 14, 2026, Vercel Analytics recorded **517 visitors and 775 page views** for the web app, including 45 referrals from the school website. Mobile accounted for 96% of traffic and Romania for 97%. The last seven days of that period saw 144 visitors.

These figures come from the maintainer’s analytics snapshot. They measure site traffic. They cannot establish how many visitors were students or how many people use the source code.

## Contributing and reuse

Read [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). School documents, timetable content, names, branding and third-party assets are outside any permission granted for original code. Check the repository license before reuse.
