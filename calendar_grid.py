"""Read dated timetable regions and keep text painted together in one cell."""
import re
from datetime import date, datetime
from itertools import groupby

from pdfminer.converter import PDFPageAggregator
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager


class TextRuns(PDFPageAggregator):
    def __init__(self, resources):
        super().__init__(resources)
        self.runs = []
        self.run = 0

    def render_string(self, *args, **kwargs):
        self.run += 1
        return super().render_string(*args, **kwargs)

    def render_char(self, matrix, font, fontsize, scaling, rise, cid, *args, **kwargs):
        self.runs.append((self.run, matrix[4], matrix[5]))
        return super().render_char(matrix, font, fontsize, scaling, rise, cid, *args, **kwargs)


def mark_runs(page):
    resources = PDFResourceManager()
    device = TextRuns(resources)
    PDFPageInterpreter(resources, device).process_page(page.page_obj)
    # pdfplumber uses the same content order for ordinary unrotated sheets.
    if len(device.runs) != len(page.chars):
        raise ValueError("Unexpected PDF text order")
    for ch, (run, x, y) in zip(page.chars, device.runs):
        # Italic glyphs can extend left of their origin. Compare the two
        # renderers' text origins, leaving the glyph bounds for cell layout.
        if not ch["upright"]:
            raise ValueError("Unsupported text transform")
        if abs(ch["matrix"][4] - x) > 0.5 or abs(ch["matrix"][5] - y) > 0.5:
            raise ValueError("Unexpected PDF text position")
        ch["run"] = run


def dated_headers(page, reference):
    words = [w for w in page.extract_words() if w["x0"] < page.width * .15]
    markers = {
        "MONTAG": 0, "LUNI": 0, "DIENSTAG": 1, "MARTI": 1,
        "MITTWOCH": 2, "MIERCURI": 2, "DONNERSTAG": 3, "JOI": 3,
        "FREITAG": 4, "VINERI": 4,
    }
    zones = []
    pending = []
    for w in words:
        token = w["text"].upper().replace("Ț", "T").replace("Ţ", "T")
        if token in markers or token.startswith("DONNERSTA"):
            pending.append((markers.get(token, 3), w["top"]))
        match = re.fullmatch(r"(\d{1,2})[./](\d{1,2})(?:[./](\d{4}))?\.?", token)
        if not match:
            continue
        day, month, year = match.groups()
        candidates = []
        for y in ([int(year)] if year else range(reference.year - 1, reference.year + 2)):
            try:
                candidates.append(date(y, int(month), int(day)))
            except ValueError:
                continue
        stamp = min(candidates, key=lambda dt: abs(dt - reference))
        if not pending or any(i != stamp.weekday() or abs(top-w["top"]) > 32 for i, top in pending):
            raise ValueError(f"Check weekday and date for {stamp}")
        zones.append((stamp, min(top for _, top in pending)))
        pending.clear()
    if pending or not zones:
        raise ValueError("Missing or undated day header")
    return zones


def reference_date(pdf, fallback):
    # The title's school year is sometimes copied from an older template.
    stamp = str(pdf.metadata.get("CreationDate", ""))
    if re.match(r"D:\d{8}", stamp):
        return datetime.strptime(stamp[2:10], "%Y%m%d").date()
    return fallback


def class_spans(bounds, verticals):
    """Only join columns if both enclosing grid lines exist."""
    walls = [i for i in range(1, len(bounds))
             if any(abs(x-bounds[i]) < 6 for x in verticals)]
    if not walls or walls[0] != 1 or walls[-1] != len(bounds)-1:
        raise ValueError("Incomplete table border")
    return zip(walls, walls[1:])


def row_cells(crop, bounds, top, bottom, read_text):
    mid = (top + bottom) / 2
    verticals = [e["x0"] for e in crop.edges if e["orientation"] == "v"
                 and e["top"] < mid < e["bottom"]]
    result = [""] * (len(bounds) - 1)
    chars = [ch for ch in crop.chars if top < (ch["top"]+ch["bottom"])/2 < bottom]
    groups = []
    for _, run in groupby(chars, key=lambda ch: ch["run"]):
        # A single PDF drawing command may also have large positioning
        # gaps between independent labels. Keep contiguous glyphs together.
        group = []
        for ch in run:
            if group and (ch["x0"] - group[-1]["x1"] > 1 or ch["x0"] < group[-1]["x0"]):
                group = []
            if not group:
                groups.append(((ch["x0"] + ch["x1"]) / 2, group))
            group.append(ch)
    for start, end in class_spans(bounds, verticals):
        selected = [c for x, run in groups if bounds[start] <= x < bounds[end] for c in run]
        text = read_text(selected, 0, crop.width, top, bottom)
        # Multiple targeted groups can share a row, e.g. "AJ-Ka-9A,C; Rev-JHG-9A,B,C,D".
        result[start:end] = [text] * (end-start)
    return result


def targeted_label(text, cls):
    """Keep only activities explicitly listed for this class in a shared row."""
    parts = re.split(r"\s*[;/]\s*", text)
    matches = [re.fullmatch(r"(.+)-(\d{1,2})([A-D](?:,[A-D])*)", part) for part in parts]
    if not all(matches):
        return text
    return " / ".join(m[1] for m in matches if m[2] == cls[:-1] and cls[-1] in m[3])
