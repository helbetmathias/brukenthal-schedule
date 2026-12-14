# Contributing

Start with the [local setup](README.md). Work on a branch and keep each change focused. Use invented class and lesson examples. Keep real PDFs, names, screenshots of schedules, credentials and analytics exports out of issues and patches.

For a parsing problem, include the expected and actual lesson strings, weekday and whether the input spans multiple files. A useful first contribution is a test for a new header layout in tests/test_scraper.py.

Run `python -m unittest discover -s tests -v`. Keep generated JSON out of code changes. If you change the feed format, describe how the existing frontend will keep reading it. Never dispatch the production updater to test a PR.

In the pull request describe the user-visible effect, test results and any remaining uncertainty. Review [security reporting](SECURITY.md) before sharing logs.
