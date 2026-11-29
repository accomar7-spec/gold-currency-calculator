"""Fetch ADIB Egypt exchange rates and write data/adib.json.

Runs inside GitHub Actions on a schedule. The file is only rewritten when the
bank's rates change, so the repository only gets a commit when there is news.
"""
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

URL = "https://www.adib.eg/Foreign-Currencies"
OUT = Path(__file__).resolve().parent.parent / "data" / "adib.json"
NAMES = {"USD": re.compile(r"us dollar", re.I), "SAR": re.compile(r"saudi", re.I), "EUR": re.compile(r"^euro$", re.I)}
RANGES = {"USD": (5, 500), "SAR": (1, 150), "EUR": (5, 600)}
MAX_BYTES = 3 * 1024 * 1024


class Table(HTMLParser):
    """Collects the text of each <td> in rows of table.tbl-analyst."""

    def __init__(self):
        super().__init__()
        self.depth = 0          # >0 while inside the rates table
        self.rows, self.row, self.cell = [], None, None
        self.text = []

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class") or ""
        if tag == "table":
            if self.depth or "tbl-analyst" in cls.split():
                self.depth += 1
        elif self.depth and tag == "tr":
            self.row = []
        elif self.depth and tag == "td" and self.row is not None:
            self.cell = []

    def handle_endtag(self, tag):
        if tag == "table" and self.depth:
            self.depth -= 1
        elif self.depth and tag == "td" and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif self.depth and tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        self.text.append(data)
        if self.cell is not None:
            self.cell.append(data)


def num(s):
    try:
        return float(s)
    except ValueError:
        return float("nan")


def main():
    req = urllib.request.Request(URL, headers={
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
        "Accept": "text/html",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        if urllib.parse.urlparse(r.geturl()).hostname != "www.adib.eg":
            sys.exit("unexpected redirect")
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        sys.exit("page too large")

    p = Table()
    p.feed(raw.decode("utf-8", "replace"))
    out = {}
    for row in p.rows:
        if len(row) < 5:
            continue
        for code, rx in NAMES.items():
            if rx.search(row[0]):
                v = [num(x) for x in row[1:5]]
                lo, hi = RANGES[code]
                if all(x == 0 or lo <= x <= hi for x in v) and (v[0] > 0 or v[2] > 0):
                    out[code] = dict(zip(("cb", "cs", "tb", "ts"), v))
    if "USD" not in out:
        sys.exit("rates not found - page layout may have changed")

    m = re.search(r"Last Modified on\s*([0-9/]+\s*-\s*[0-9:]+\s*[AP]M)", " ".join(" ".join(p.text).split()), re.I)
    out["mod"] = m.group(1) if m else ""

    new = json.dumps(out, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    if new != old:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(new, encoding="utf-8")
        print("updated:", out)
    else:
        print("no change")


if __name__ == "__main__":
    import urllib.parse  # noqa: E402  (kept local: only needed when run)
    main()
