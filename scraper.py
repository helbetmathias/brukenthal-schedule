from pathlib import Path
from tempfile import TemporaryDirectory
from calendar_grid import targeted_label, dated_headers, mark_runs, reference_date, row_cells
import pdfplumber
import requests
import json
import re
import hashlib
import os
import time
from datetime import datetime, timedelta
from urllib.parse import urljoin
from zoneinfo import ZoneInfo
from typing import Dict, List, Tuple, Optional, Set, Any

RO_TZ = ZoneInfo("Europe/Bucharest")
URL = "https://brukenthal.ro/"
OUTPUT_FILE = "timetable.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (GitHub Actions timetable scraper)",
    "Accept": "text/html,application/pdf,*/*",
}

REQUEST_TIMEOUT = (20, 90)
REQUEST_RETRIES = 4

WORKER_NOTIFY_URL = "https://shrill-tooth-d37a.ronzigamespro2007.workers.dev/notify"
WORKER_AUTH_KEY = os.getenv("WORKER_AUTH_KEY", "")
FORCE_UPDATE = os.getenv("FORCE_UPDATE", "").lower() in ("1", "true", "yes")

LICEU_CLASSES = [
    "9A", "9B", "9C", "9D",
    "10A", "10B", "10C", "10D",
    "11A", "11B", "11C", "11D",
    "12A", "12B", "12C", "12D",
]

GIMNAZIU_CLASSES = [
    "5A", "5B", "5C", "5D",
    "6A", "6B", "6C", "6D",
    "7A", "7B", "7C", "7D",
    "8A", "8B", "8C", "8D",
]

KIND_TO_CLASSES: Dict[str, List[str]] = {
    "liceu": LICEU_CLASSES,
    "gimnaziu": GIMNAZIU_CLASSES,
}

DAY_ORDER = ["Luni", "Marti", "Miercuri", "Joi", "Vineri"]

TIME_RE = re.compile(r"^\d{1,2}:\d{2}\s*[-–]\s*\d{1,2}:\d{2}$")
NOTE_HINTS = ("cab", "lab", "sala", "sală", "clasa", "clasă", "cl.", "cls", "aula")


def safe_get(url: str, *, stream: bool = False):
    last_error = None

    for attempt in range(1, REQUEST_RETRIES + 1):
        try:
            resp = requests.get(
                url,
                headers=HEADERS,
                timeout=REQUEST_TIMEOUT,
                stream=stream,
                allow_redirects=False,
            )
            resp.raise_for_status()
            if resp.is_redirect:
                raise requests.RequestException("Unexpected redirect")
            return resp
        except requests.RequestException as e:
            last_error = e
            print(f"[WARN] request failed attempt {attempt}/{REQUEST_RETRIES}: {url} | {repr(e)}")
            if attempt < REQUEST_RETRIES:
                time.sleep(attempt * 5)

    print(f"[ERROR] giving up on URL: {url} | {repr(last_error)}")
    return None


def file_hash(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def combined_hash(values: List[str]) -> str:
    h = hashlib.sha256()
    for v in sorted(values):
        h.update(v.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def cluster_positions(values: List[float], tol: float = 1.5) -> List[float]:
    values = sorted(values)
    clusters: List[List[float]] = []

    for v in values:
        if not clusters or abs(v - clusters[-1][-1]) > tol:
            clusters.append([v])
        else:
            clusters[-1].append(v)

    return [sum(c) / len(c) for c in clusters]


def normalize_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def normalize_compact(s: str) -> str:
    return re.sub(r"\s+", "", (s or "")).upper()


def normalize_time_text(s: str) -> str:
    s = normalize_ws(s)
    s = s.replace("–", "-")
    s = re.sub(r"\s*-\s*", "-", s)
    return s


def is_time_slot(s: str) -> bool:
    s = normalize_ws(s)
    return bool(TIME_RE.match(s))


def download_to_tmp(pdf_url: str, tmp_name: str) -> bool:
    resp = safe_get(pdf_url, stream=True)

    if resp is None:
        return False

    with open(tmp_name, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            if f.tell() + len(chunk) > 12 * 1024 * 1024:
                raise ValueError("Oversize timetable")
            f.write(chunk)

    return True


def get_all_pdf_urls() -> List[str]:
    resp = safe_get(URL)

    if resp is None:
        print("[WARN] Could not load Brukenthal homepage. Keeping old timetable.")
        return []

    html = resp.text
    hrefs = re.findall(r'href=["\']([^"\']+\.pdf)["\']', html, flags=re.IGNORECASE)
    urls = [urljoin(URL, h) for h in hrefs]

    seen: Set[str] = set()
    out: List[str] = []

    for u in urls:
        u = u.split("#", 1)[0]
        if u not in seen:
            seen.add(u)
            out.append(u)

    return out


def url_score(u: str) -> List[int]:
    nums = re.findall(r"\d+", u)
    revision = re.search(r"[_-]v(\d+)", u, re.I)
    return [int(n) for n in nums[:2]] + [int(revision[1]) if revision else 0] + [int(n) for n in nums[2:]]


def class_token_regex(cls: str) -> str:
    digits, letter = cls[:-1], cls[-1]
    return rf"\b{re.escape(digits)}\s*{re.escape(letter)}\b"


def extract_week_key(url: str) -> str:
    base = os.path.splitext(os.path.basename(url))[0].upper()
    parts = re.split(r"[_-]+", base)

    for p in parts:
        if re.fullmatch(r"S\d+[A-Z0-9]*", p):
            return p

    m = re.search(r"(S\d+[A-Z0-9]*)", base)
    return m.group(1) if m else base


def detect_pdf_kind_and_days(pdf_path: str) -> Tuple[Optional[str], Set[str]]:
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page = pdf.pages[0]

            text = normalize_ws(page.extract_text() or "")
            words = page.extract_words(x_tolerance=2, y_tolerance=2) or []
            wtext = normalize_ws(" ".join(w.get("text", "") for w in words))
            full_text = f"{text} {wtext}".upper()

            liceu_hits = sum(
                1 for c in LICEU_CLASSES
                if re.search(class_token_regex(c), full_text, flags=re.IGNORECASE)
            )
            gim_hits = sum(
                1 for c in GIMNAZIU_CLASSES
                if re.search(class_token_regex(c), full_text, flags=re.IGNORECASE)
            )

            kind = None

            if liceu_hits >= 4 and liceu_hits > gim_hits:
                kind = "liceu"
            elif gim_hits >= 4 and gim_hits > liceu_hits:
                kind = "gimnaziu"

            days = {
                stamp.isoformat()
                for sheet in pdf.pages
                for stamp, _ in dated_headers(sheet, reference_date(pdf, datetime.now(RO_TZ).date()))
            }

            return kind, days

    except Exception as e:
        print(f"[WARN] failed to detect pdf kind/days: {pdf_path} | {repr(e)}")
        return None, set()


def choose_pdfs_for_kind(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Newer revisions win overlaps, including shorter replacement sheets."""
    covered = set()
    selected = []
    for item in sorted(items, key=lambda x: x["score"], reverse=True):
        if item["days"] - covered:
            selected.append(item)
            covered.update(item["days"])
    return selected


def pick_latest_pdfs_by_kind(folder, old):
    urls = [u for u in get_all_pdf_urls()
            if u.startswith("https://brukenthal.ro/") and "orar" in os.path.basename(u).lower()]
    if not urls or len(urls) > 30:
        raise ValueError("Unexpected timetable link count")
    inputs = {}
    files = {}
    for i, url in enumerate(urls):
        path = os.path.join(folder, f"source-{i}.pdf")
        if not download_to_tmp(url, path):
            raise RuntimeError("Timetable download failed")
        inputs[url] = file_hash(path)
        files[url] = path

    # Compare bytes even for unchanged URLs. A school may replace a PDF in place.
    if not FORCE_UPDATE and old.get("calendar") and old.get("inputs") == inputs:
        return None, inputs

    candidates = {kind: [] for kind in KIND_TO_CLASSES}
    for url, path in files.items():
        kind, days = detect_pdf_kind_and_days(path)
        if not kind or not days:
            raise ValueError(f"Unrecognized timetable: {os.path.basename(url)}")
        candidates[kind].append(dict(url=url, tmp=path, days=days, day_count=len(days),
                                     score=url_score(url), week_key=extract_week_key(url)))
    chosen = {}
    for kind, items in candidates.items():
        if not items:
            raise ValueError(f"Missing {kind} source")
        chosen[kind] = choose_pdfs_for_kind(items)
    return chosen, inputs


def get_y_bounds_for_crop(page_crop) -> List[float]:
    horiz = [e for e in page_crop.edges if e.get("orientation") == "h"]
    ys = [e["top"] for e in horiz]
    y_bounds = sorted(cluster_positions(ys, tol=1.5))

    cleaned: List[float] = []

    for y in y_bounds:
        if not cleaned or abs(y - cleaned[-1]) > 1.0:
            cleaned.append(y)

    return cleaned


def merge_small_gaps(bounds: List[float], min_gap: float = 8.0) -> List[float]:
    if not bounds:
        return bounds

    out = [bounds[0]]

    for x in bounds[1:]:
        if x - out[-1] < min_gap:
            out[-1] = (out[-1] + x) / 2.0
        else:
            out.append(x)

    return out


def get_x_bounds_from_edges_fallback(day_crop, expected_classes: List[str]) -> List[float]:
    target_boundaries = len(expected_classes) + 2

    verts = [e for e in day_crop.edges if e.get("orientation") == "v"]
    xs = sorted(e["x0"] for e in verts)

    if not xs:
        raise RuntimeError("No vertical edges found in day crop.")

    x_bounds = cluster_positions(xs, tol=2.5)
    x_bounds = merge_small_gaps(x_bounds, min_gap=8.0)

    while len(x_bounds) > target_boundaries:
        gaps = [x_bounds[i + 1] - x_bounds[i] for i in range(len(x_bounds) - 1)]
        i = min(range(len(gaps)), key=gaps.__getitem__)
        merged = (x_bounds[i] + x_bounds[i + 1]) / 2.0
        x_bounds = x_bounds[:i] + [merged] + x_bounds[i + 2:]

    if len(x_bounds) != target_boundaries:
        raise RuntimeError(
            f"Bad x-boundary count: got {len(x_bounds)}, expected {target_boundaries}. "
            f"Bounds={list(map(lambda x: round(x, 2), x_bounds))}"
        )

    return x_bounds


def get_x_bounds_for_day(day_crop, expected_classes: List[str]) -> List[float]:
    words = day_crop.extract_words(x_tolerance=2, y_tolerance=2) or []

    class_hits: List[Tuple[str, dict]] = []
    expected_set = {cls.upper() for cls in expected_classes}

    for w in words:
        txt = normalize_compact(w.get("text") or "")
        if txt in expected_set:
            class_hits.append((txt, w))

    row_groups: List[List[Tuple[str, dict]]] = []

    for cls, w in class_hits:
        placed = False

        for group in row_groups:
            if abs(group[0][1]["top"] - w["top"]) < 5:
                group.append((cls, w))
                placed = True
                break

        if not placed:
            row_groups.append([(cls, w)])

    if not row_groups:
        return get_x_bounds_from_edges_fallback(day_crop, expected_classes)

    best_group = max(row_groups, key=lambda g: len({cls for cls, _ in g}))
    best_by_class = {cls: w for cls, w in best_group}

    missing = [cls for cls in expected_classes if cls.upper() not in best_by_class]

    if len(missing) > 2:
        return get_x_bounds_from_edges_fallback(day_crop, expected_classes)

    centers: List[float] = []

    for cls in expected_classes:
        w = best_by_class.get(cls.upper())

        if not w:
            return get_x_bounds_from_edges_fallback(day_crop, expected_classes)

        centers.append((w["x0"] + w["x1"]) / 2.0)

    mids = [
        (centers[i] + centers[i + 1]) / 2.0
        for i in range(len(centers) - 1)
    ]

    first_gap = centers[1] - centers[0]
    last_gap = centers[-1] - centers[-2]

    first_class_left = centers[0] - first_gap / 2.0
    last_class_right = centers[-1] + last_gap / 2.0

    left_candidates = [
        e["x0"]
        for e in day_crop.edges
        if e.get("orientation") == "v" and e["x0"] < first_class_left - 10
    ]

    table_left = min(left_candidates) if left_candidates else first_class_left - 65
    x_bounds = [table_left, first_class_left] + mids + [last_class_right]

    expected_count = len(expected_classes) + 2

    if len(x_bounds) != expected_count:
        return get_x_bounds_from_edges_fallback(day_crop, expected_classes)

    widths = [x_bounds[i + 1] - x_bounds[i] for i in range(len(x_bounds) - 1)]

    if any(w < 8 for w in widths):
        return get_x_bounds_from_edges_fallback(day_crop, expected_classes)

    return x_bounds


def cell_text_from_chars(
    chars,
    x0, x1, y0, y1,
    y_tol=1.2,
    x_gap=1.0,
    x_pad_left=0.2,
    x_pad_right=0.2,
    y_pad=0.2
) -> str:
    sx0 = x0 + x_pad_left
    sx1 = x1 - x_pad_right
    sy0 = y0 + y_pad
    sy1 = y1 - y_pad

    if sx1 <= sx0:
        sx0, sx1 = x0, x1

    if sy1 <= sy0:
        sy0, sy1 = y0, y1

    sel = []

    for ch in chars:
        cx = (ch["x0"] + ch["x1"]) / 2
        cy = (ch["top"] + ch["bottom"]) / 2

        if (sx0 < cx < sx1) and (sy0 < cy < sy1):
            sel.append(ch)

    if not sel:
        return ""

    sel.sort(key=lambda c: (c["top"], c["x0"]))

    lines = []
    cur = []
    cur_top = None

    for ch in sel:
        if cur_top is None or abs(ch["top"] - cur_top) <= y_tol:
            cur.append(ch)
            cur_top = ch["top"] if cur_top is None else (cur_top * 0.7 + ch["top"] * 0.3)
        else:
            lines.append(cur)
            cur = [ch]
            cur_top = ch["top"]

    if cur:
        lines.append(cur)

    out_lines = []

    for line in lines:
        line.sort(key=lambda c: c["x0"])
        s = ""
        prev = None

        for ch in line:
            if prev is not None and (ch["x0"] - prev["x1"]) > x_gap:
                s += " "
            s += ch["text"]
            prev = ch

        out_lines.append(s.strip())

    return normalize_ws(" ".join([l for l in out_lines if l]))


def header_cell_matches_class(cell_text: str, cls: str) -> bool:
    txt = normalize_ws(cell_text)

    if not txt:
        return False

    if re.search(class_token_regex(cls), txt, flags=re.IGNORECASE):
        return True

    return normalize_compact(txt) == cls.upper()


def detect_header_row(grid: List[List[str]], expected_classes: List[str]) -> Optional[int]:
    best_r = None
    best_score = -1

    for r in range(min(12, len(grid))):
        found = set()

        for cell in grid[r][1:]:
            for cls in expected_classes:
                if header_cell_matches_class(cell, cls):
                    found.add(cls)

        score = len(found)

        if score > best_score:
            best_score = score
            best_r = r

    if best_r is None:
        return None

    if best_score < max(6, len(expected_classes) // 2):
        return None

    return best_r


def extract_header_note(header_cell: str, cls: str) -> str:
    txt = normalize_ws(header_cell)

    if not txt:
        return ""

    pattern = class_token_regex(cls)

    if re.search(pattern, txt, flags=re.IGNORECASE):
        note = re.sub(pattern, "", txt, count=1, flags=re.IGNORECASE).strip()
        note = normalize_ws(note)
        note = note.strip(" -–|,.;:").strip()
        return note

    low = txt.lower()

    if any(h in low for h in NOTE_HINTS) and normalize_compact(txt) != cls.upper():
        return txt.strip(" -–|,.;:").strip()

    return ""


def parse_day_block(
    day_crop,
    x_bounds: List[float],
    expected_classes: List[str]
) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
    y_bounds = get_y_bounds_for_crop(day_crop)

    if len(y_bounds) < 3:
        return {}, {}

    widths = [x_bounds[i + 1] - x_bounds[i] for i in range(len(x_bounds) - 1)]

    if any(w < 8 for w in widths):
        raise RuntimeError(f"Suspicious x bounds, tiny column widths found: {widths}")

    chars = day_crop.chars
    n_rows = len(y_bounds) - 1
    n_cols = len(x_bounds) - 1

    grid = [["" for _ in range(n_cols)] for _ in range(n_rows)]

    for r in range(n_rows):
        ry0, ry1 = y_bounds[r], y_bounds[r + 1]

        for c in range(n_cols):
            cx0, cx1 = x_bounds[c], x_bounds[c + 1]
            grid[r][c] = cell_text_from_chars(chars, cx0, cx1, ry0, ry1)

    header_r = detect_header_row(grid, expected_classes)

    if header_r is None:
        return {}, {}

    max_class_cols = min(len(expected_classes), n_cols - 1)
    col_to_class = {c: expected_classes[c - 1] for c in range(1, 1 + max_class_cols)}

    day_notes: Dict[str, str] = {}
    header_row = grid[header_r]

    for c, cls in col_to_class.items():
        note = extract_header_note(header_row[c] if c < len(header_row) else "", cls)

        if note:
            day_notes[cls] = note

    day_schedule: Dict[str, List[str]] = {cls: [] for cls in expected_classes}
    expected_class_set = {x.upper() for x in expected_classes}

    for r in range(header_r + 1, n_rows):
        time_txt = normalize_ws(grid[r][0])

        if not is_time_slot(time_txt):
            if ":" in time_txt or any(grid[r][1:]):
                raise ValueError("Unrecognized period in timetable")
            continue

        time_out = normalize_time_text(time_txt)
        cells = row_cells(day_crop, x_bounds, y_bounds[r], y_bounds[r + 1], cell_text_from_chars)

        for c, cls in col_to_class.items():
            subj = targeted_label(normalize_ws(cells[c]), cls)

            if not subj:
                continue

            if subj.upper() in expected_class_set:
                continue

            entry = f"{time_out} | {subj}"

            if entry not in day_schedule[cls]:
                day_schedule[cls].append(entry)

    return {k: v for k, v in day_schedule.items() if v}, day_notes


def parse_pdf(pdf_path, expected_classes):
    blocks = {}
    with pdfplumber.open(pdf_path) as pdf:
        reference = reference_date(pdf, datetime.now(RO_TZ).date())
        for page in pdf.pages:
            mark_runs(page)
            zones = dated_headers(page, reference)
            for i, (stamp, top) in enumerate(zones):
                # Cut at every date, including repeated weekdays in the next week.
                end = zones[i + 1][1] - 6 if i + 1 < len(zones) else page.height
                crop = page.crop((0, max(0, top - 8), page.width, end))
                bounds = get_x_bounds_for_day(crop, expected_classes)
                lessons, notes = parse_day_block(crop, bounds, expected_classes)
                if not lessons or stamp in blocks:
                    raise ValueError(f"Empty or repeated table for {stamp}")
                blocks[stamp] = (lessons, notes)
    return blocks


def notify_worker(title: str, body: str, data: dict) -> None:
    if not WORKER_AUTH_KEY:
        print("No WORKER_AUTH_KEY set, skipping notification.")
        return

    try:
        resp = requests.post(
            f"{WORKER_NOTIFY_URL}?key={WORKER_AUTH_KEY}",
            json={
                "title": title,
                "body": body,
                "data": data,
            },
            timeout=30,
        )
        print("Worker notify:", resp.status_code)
    except Exception as e:
        print("Worker notify failed:", type(e).__name__)


def load_old_state() -> dict:
    if not os.path.exists(OUTPUT_FILE):
        return {}

    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def build_feed(found, inputs, today):
    sources, calendar, schedule, day_notes = {}, {}, {}, {}
    for kind, classes in KIND_TO_CLASSES.items():
        items = found[kind]
        blocks = {}
        for item in items:
            parsed = parse_pdf(item["tmp"], classes)
            if {dt.isoformat() for dt in parsed} != item["days"]:
                raise ValueError(f"Date coverage mismatch for {kind}")
            for stamp, block in parsed.items():
                # When split documents overlap, the higher revision is first.
                blocks.setdefault(stamp, block)
        if not blocks:
            raise ValueError(f"No usable dates for {kind}")
        urls = [item["url"] for item in items]
        hashes = [inputs[u] for u in urls]
        days = [d for i, d in enumerate(DAY_ORDER) if any(dt.weekday() == i for dt in blocks)]
        sources[kind] = dict(source_pdfs=urls, pdf_hash=combined_hash(hashes),
                             pdf_hashes=hashes, coverage_days=days, parsed_days=days,
                             week_keys=sorted({item["week_key"] for item in items}))
        # Older clients see one week only. The new client uses exact dates.
        monday = today + timedelta(days=(7 if today.weekday() >= 5 else 0) - today.weekday())
        if not any(monday <= dt < monday + timedelta(days=5) for dt in blocks):
            first = min(blocks)
            monday = first - timedelta(days=first.weekday())
        for cls in classes:
            schedule[cls] = {d: [] for d in DAY_ORDER}
        for stamp, (lessons, notes) in sorted(blocks.items()):
            if not lessons or stamp.weekday() >= 5:
                raise ValueError(f"Invalid school day {stamp}")
            if len(lessons) < len(classes) // 2:
                raise ValueError(f"Review sparse table for {kind} on {stamp}")
            for cls in classes:
                entries = lessons.get(cls, [])
                times = [entry.partition("|")[0].strip() for entry in entries]
                if len(times) != len(set(times)):
                    raise ValueError(f"Conflicting periods for {cls} on {stamp}")
                cell = {"lessons": entries}
                if cls in notes:
                    cell["note"] = notes[cls]
                calendar.setdefault(cls, {})[stamp.isoformat()] = cell
                if 0 <= (stamp - monday).days < 5:
                    day = DAY_ORDER[stamp.weekday()]
                    schedule[cls][day] = entries
                    if cls in notes:
                        day_notes.setdefault(cls, {})[day] = notes[cls]
        print(f"{kind}: {len(blocks)} dates, {min(blocks)} through {max(blocks)}")
    return dict(sources=sources, schedule=schedule, day_notes=day_notes,
                calendar=calendar, inputs=inputs)


def preserve_week(out, old, today):
    # A revision can contain just the remaining days. Preserve earlier
    # published dates through Friday, without manufacturing any free days.
    start = today - timedelta(days=today.weekday())
    if today.weekday() >= 5:
        start += timedelta(days=7)
    for cls, dates in out["calendar"].items():
        previous = old.get("calendar", {}).get(cls, {})
        # Keep the cutoff fixed as earlier days are added to dates.
        first_published = min(dates)
        for stamp, cell in previous.items():
            if start.isoformat() <= stamp < first_published and stamp < (start + timedelta(days=5)).isoformat():
                dates.setdefault(stamp, cell)
        if previous and max(dates) < max(previous) and max(previous) >= today.isoformat():
            raise ValueError(f"Refusing to discard published upcoming dates for {cls}")


def main():
    old = load_old_state()
    now = datetime.now(RO_TZ)
    with TemporaryDirectory() as folder:
        found, inputs = pick_latest_pdfs_by_kind(folder, old)
        if found is None:
            print("Verified unchanged PDF bytes. Skipping extraction.")
            return
        out = build_feed(found, inputs, now.date())
    preserve_week(out, old, now.date())
    if out == {k: v for k, v in old.items() if k != "updated_at"}:
        print("Reparsed successfully. No change.")
        return
    out["updated_at"] = now.strftime("%d.%m.%Y %H:%M")
    target = Path(OUTPUT_FILE)
    temp = target.with_suffix(".json.tmp")
    temp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(target)
    print("Validated and saved new timetable.")
    if out["calendar"] != old.get("calendar"):
        notify_worker(title="Schedule updated", body="Open the app to refresh.",
                      data={"updated_at": out["updated_at"], "sources": out["sources"]})


if __name__ == "__main__":
    main()
