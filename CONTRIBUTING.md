# Contributing to Brukenthal Schedule

Start here if the [feed](docs/feed.md) differs from the school PDF. If the JSON is correct and the app renders it incorrectly, describe the display issue and mention the browser.

Use invented examples. Keep student and teacher details, screenshots of real schedules, school PDFs, analytics exports and credentials out of issues and patches. [Report sensitive concerns privately](SECURITY.md).

## Make a change

1. Fork the repository and clone your fork. Leave scheduled updates disabled in the fork. Follow the [setup instructions](README.md).
2. Work on a focused branch. A good first change is a synthetic test for a new bilingual heading in [test_calendar.py](tests/test_calendar.py).
3. Reproduce the problem before changing the implementation. Keep the smallest example that catches it.
4. Run `python -m unittest discover -s tests -v`. Keep generated JSON out of the diff. Explain how any feed change affects older readers.
5. Open a pull request against `main`. Describe the effect on users, the checks you ran and any remaining uncertainty.

## Optional live import

From the repository root with the virtual environment active, run this command in a shell with no worker credentials. It downloads the current PDFs, writes to a temporary directory, prints a class count and removes the temporary files on exit.

```sh
python preview.py
```

Use the offline tests for routine development. The production updater can publish a feed and notify users.

## Reuse

Contribute only code you can share under the [MIT License](LICENSE). Keep third-party notices with their materials.
