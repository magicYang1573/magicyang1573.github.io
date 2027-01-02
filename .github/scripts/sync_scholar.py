"""Refresh the homepage's four Scholar counters. Requires only Python 3.9+."""
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

PROFILE = "https://scholar.google.com/citations?user=RSkVZJUAAAAJ&hl=en&pagesize=100"
PAGE = Path(__file__).resolve().parents[2] / "index.html"
LABELS = ("Citations", "h-index", "i10-index")


class Scholar(HTMLParser):
    """Read the public summary table, not individual paper citation counts."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.in_table = self.in_cell = self.in_name = False
        self.name = ""
        self.papers = 0
        self.complete = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        element = attrs.get("id")
        if element == "gsc_prf_in":
            self.in_name = True
        elif element == "gsc_rsb_st":
            self.in_table = True
        elif element == "gsc_bpf_more":
            self.complete = "disabled" in attrs
        if tag == "tr" and "gsc_a_tr" in attrs.get("class", "").split():
            self.papers += 1
        if self.in_table:
            if tag == "tr":
                self.rows.append([])
            elif tag in ("th", "td"):
                self.in_cell = True
                self.rows[-1].append("")

    def handle_data(self, data):
        if self.in_name:
            self.name += data
        if self.in_cell:
            self.rows[-1][-1] += data.strip()

    def handle_endtag(self, tag):
        if tag == "div":
            self.in_name = False
        elif tag in ("th", "td"):
            self.in_cell = False
        elif tag == "table":
            self.in_table = False

    def metrics(self):
        if self.name.strip() != "Ruiyang Ma" or not self.rows:
            raise ValueError("Profile unavailable or unexpected. Keeping previous statistics.")
        if len(self.rows[0]) < 2 or self.rows[0][1] != "All":
            raise ValueError("Missing all-time column.")
        values = {}
        for row in self.rows[1:]:
            if len(row) >= 2 and row[0] in LABELS:
                if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", row[1]):
                    raise ValueError("Invalid Scholar value.")
                values[row[0]] = int(row[1].replace(",", ""))
        if set(values) != set(LABELS):
            raise ValueError("Incomplete Scholar metrics.")
        c, h, i = (values[label] for label in LABELS)
        if not self.papers or min(c, h, i) <= 0 or c < max(h*h, 10*i):
            raise ValueError("Empty or inconsistent Scholar data.")
        if self.complete:
            if max(h, i) > self.papers:
                raise ValueError("Inconsistent publication count.")
            values["Publications"] = self.papers
        else:
            print("::warning::Article list is paginated. Retaining the previous publication count.")
        return values


def update(html, numbers, date):
    start = html.index('<div class="stats">')
    end = html.index('</div>\n  <dl', start)
    block = html[start:end]
    for label, value in numbers.items():
        pattern = r'(?<=<b>)[0-9,]+(?=</b>' + re.escape(label) + r'</div>)'
        block, count = re.subn(pattern, f"{value:,}", block)
        if count != 1:
            raise ValueError(f"Expected exactly one counter for {label}.")
    block, count = re.subn(r'(?<=Google Scholar · )[A-Z][a-z]{2} [0-9]{4}(?= ↗)', date, block)
    if count != 1:
        raise ValueError("Expected exactly one snapshot month.")
    return html[:start] + block + html[end:]


def main():
    req = Request(PROFILE, headers={"User-Agent": "RuiyangMaScholarSync/1.0 (+https://magicyang1573.github.io/)"})
    parser = Scholar()
    with urlopen(req, timeout=30) as response:
        if response.status != 200 or response.headers.get_content_type() != "text/html":
            raise ValueError("Unexpected response from Scholar.")
        parser.feed(response.read(4_000_000).decode(response.headers.get_content_charset() or "utf-8"))
    parser.close()
    metrics = parser.metrics()
    month = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%b %Y")
    before = PAGE.read_text(encoding="utf-8")
    after = update(before, metrics, month)
    if before != after:
        PAGE.write_text(after, encoding="utf-8")
    print(month, metrics)


if __name__ == "__main__":
    main()
