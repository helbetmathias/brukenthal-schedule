# Brukenthal Schedule · Timetable scraper

[![Checks](https://github.com/helbetmathias/brukenthal-schedule/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/helbetmathias/brukenthal-schedule/actions/workflows/ci.yml) [![Update Schedule](https://github.com/helbetmathias/brukenthal-schedule/actions/workflows/update.yml/badge.svg?branch=main)](https://github.com/helbetmathias/brukenthal-schedule/actions/workflows/update.yml) [![MIT license](https://img.shields.io/badge/code-MIT-18745e)](LICENSE)

Brukenthal Schedule turns the school-wide PDF timetable at Colegiul Național „Samuel von Brukenthal” in Sibiu into a daily schedule for each class. This repository contains the Python scraper and the JSON feed used by the mobile web app.

**[Open the timetable](https://orar.mathy.li/)** · [View the feed](timetable.json) · [Read the format](docs/feed.md) · [Contribute](CONTRIBUTING.md)

## Community impact

The [school’s timetable page](https://brukenthal.ro/orar-elevi/) credits Helbet Christoph Mathias for building the class view, links directly to the app and offers a feedback form.

In the 30 days ending December 14, 2026, the app recorded **517 visitors and 775 page views**, including 45 referrals from the school website. Mobile devices accounted for 96% of traffic and Romania for 97%. The final seven days saw 144 visitors.

_Source: the maintainer’s Vercel Analytics snapshot for orar.mathy.li. Visitor counts measure web traffic and don’t identify individual students._

## From PDF to phone

```mermaid
flowchart LR
    A["School PDFs"] --> B["Python scraper"]
    B --> C["timetable.json"]
    C --> D["React web app"]
    D --> E["Offline cache"]
```

The school publishes separate timetables for **gimnaziu** (grades 5–8) and **liceu** (grades 9–12). The React frontend lives in a separate repository, `orar-brukenthal-app`. It reads [the latest JSON](https://raw.githubusercontent.com/helbetmathias/brukenthal-schedule/refs/heads/main/timetable.json) directly from this repository. A timetable change needs no app deployment.

- [scraper.py](scraper.py) discovers school-hosted timetable links, checks file hashes and combines revisions by date.
- [calendar_grid.py](calendar_grid.py) reads Romanian and German weekday headings, keeps adjacent letters together across column borders and identifies shared activities from merged cells.
- Each date has its own entries. A second Monday in the same PDF stays separate from the first.

<p align="center">
  <img src="docs/lessons.png" width="42%" alt="Monday example with the current German lesson highlighted and a free period at 11:00">
  &nbsp;
  <img src="docs/activities.png" width="42%" alt="Tuesday example with a robotics workshop, museum visit and reading club">
</p>

<p align="center"><em>Mobile views with sample lessons and invented teacher codes.</em></p>

## Run the tests

Use Python 3.11. From a terminal in the cloned repository, create an isolated environment.

```sh
python -m venv .venv
source .venv/bin/activate
```

In Windows PowerShell, replace the activation line with `.\.venv\Scripts\Activate.ps1`. Then run the same commands on either platform.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Tests use synthetic data and mocked requests. [The contributor guide](CONTRIBUTING.md) explains how to try a live import outside the checkout without sending notifications.

## Updates and limitations

The [Cloudflare scheduler](scheduler/) requests a check at minute 23 every three hours on weekdays (starting at 00:23) and hourly on weekends. [GitHub Actions](.github/workflows/update.yml) also schedules a daily backup check at 05:47. All times use Europe/Bucharest. Runs can start late. The scraper downloads the linked PDFs and skips parsing when their URLs and hashes match the last import. Manual runs reparse by default. Clear the reparse checkbox to check for changes only.

The updater checks both school levels before replacing the feed. Missing levels, conflicting periods and unusually sparse tables stop publication. Unchanged results leave the timestamp alone. An optional worker receives a notification when calendar content changes.

The parser expects selectable text and visible grid lines. Scans, new layouts or unusual school events can require manual review. If a lesson looks wrong, compare it with the original PDF linked in the app.

## Contributing

Start with the [contributor guide](CONTRIBUTING.md). Use invented examples in bug reports. For sensitive issues, follow the [private reporting instructions](SECURITY.md).

## License

The [MIT License](LICENSE) covers original source code in this repository. School documents, timetable content, names, branding and third-party assets are excluded. Dependencies and third-party materials retain their own licenses.
