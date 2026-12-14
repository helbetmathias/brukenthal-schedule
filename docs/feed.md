# Timetable feed

[Current JSON](https://raw.githubusercontent.com/helbetmathias/brukenthal-schedule/refs/heads/main/timetable.json) · [Scraper overview](../README.md)

Look up a class, then an ISO calendar date in Bucharest time. These invented entries illustrate a normal lesson, a shared activity and a day without lessons. Production includes additional source hashes and coverage information.

```json
{
  "updated_at": "14.12.2026 07:10",
  "sources": {
    "liceu": {"source_pdfs": ["https://example.org/demo.pdf"]}
  },
  "calendar": {
    "10A": {
      "2026-12-14": {"lessons": ["9:00-9:50 | Ger-YY"], "note": "Demo"},
      "2026-12-15": {"lessons": ["8:30-9:45 | Atelier de robotică"]},
      "2026-12-16": {"lessons": []}
    }
  },
  "schedule": {"10A": {"Luni": ["9:00-9:50 | Ger-YY"], "Marti": ["8:30-9:45 | Atelier de robotică"], "Miercuri": [], "Joi": [], "Vineri": []}},
  "day_notes": {"10A": {"Luni": "Demo"}}
}
```

| Lookup | Interpretation |
| --- | --- |
| `calendar["10A"]["2026-12-14"]` | One lesson with a teacher code and an optional day note |
| `calendar["10A"]["2026-12-15"]` | A shared activity with its own time range |
| `calendar["10A"]["2026-12-16"]` | A listed date with no lessons for the class |
| `calendar["10A"]["2026-12-17"]` | Missing date. Show unavailable and offer the source PDF |

Split each lesson at the first pipe. Keep the time range on the left and the label on the right. A short teacher code may follow a subject. Activity titles can contain hyphens, so preserve the full title when the suffix is ambiguous.

`updated_at` records when the feed changed, in Bucharest time. A check that finds no changes leaves it alone. The scraper uses `inputs` to compare source URLs and file hashes. The app reads source links from `sources.liceu` or `sources.gimnaziu`.

Older clients use `schedule` and `day_notes` for one week. When a calendar exists, never substitute another week’s Monday for a missing date.
