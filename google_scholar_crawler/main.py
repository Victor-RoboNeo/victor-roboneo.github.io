import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime
from html import unescape

SCHOLAR_ID = os.environ["GOOGLE_SCHOLAR_ID"]
PROFILE_URL = (
    "https://scholar.google.com/citations"
    f"?user={SCHOLAR_ID}&hl=en&cstart=0&pagesize=100"
)
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def fail(message: str) -> None:
    print(f"::error::{message}")
    raise SystemExit(message)


def fetch_profile() -> str:
    request = urllib.request.Request(
        PROFILE_URL,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            html = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        fail(f"Google Scholar returned HTTP {exc.code}")
    except urllib.error.URLError as exc:
        fail(f"Could not reach Google Scholar: {exc.reason}")

    if 'id="gsc_rsb_st"' not in html:
        fail("Google Scholar did not return the citation profile")
    return html


SVG_LABELS = {"\\omega": "ω"}


def strip_tags(value: str) -> str:
    def svg_label(match: re.Match) -> str:
        label = re.search(r'aria-label="([^"]*)"', match.group(0))
        if label is None:
            return ""
        raw = unescape(label.group(1))
        return SVG_LABELS.get(raw, raw)

    text = re.sub(r"<svg\b.*?</svg>", svg_label, value, flags=re.S)
    text = re.sub(r"<[^>]+>", "", text)
    return unescape(re.sub(r"\s+", " ", text)).strip()


def parse_profile(html: str) -> dict:
    table_match = re.search(r'<table id="gsc_rsb_st">.*?</table>', html, re.S)
    if table_match is None:
        fail("Citation table was missing from the profile page")
    table = table_match.group(0)
    counts = [int(value) for value in re.findall(r'<td class="gsc_rsb_std">(\d+)</td>', table)]
    if len(counts) != 6:
        fail(f"Expected 6 citation index cells, found {len(counts)}")
    since_match = re.search(r"Since\s+(\d{4})", table)
    if since_match is None:
        fail("Could not find the Since year in the citation table")

    chart_match = re.search(r'<div class="gsc_md_hist_b">(.*?)</div>', html, re.S)
    cites_per_year = {}
    if chart_match is not None:
        chart = chart_match.group(1)
        years = re.findall(r'<span class="gsc_g_t"[^>]*>(\d{4})</span>', chart)
        yearly_counts = re.findall(r'<span class="gsc_g_al">(\d+)</span>', chart)
        if len(years) != len(yearly_counts):
            fail("Year labels and citation bars do not line up")
        cites_per_year = {
            year: int(count) for year, count in zip(years, yearly_counts)
        }

    publications = {}
    for row in re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', html, re.S):
        pub_match = re.search(r"citation_for_view=([^\"&]+)", row)
        title_match = re.search(r'class="gsc_a_at">(.*?)</a>', row, re.S)
        if pub_match is None or title_match is None:
            continue
        cite_match = re.search(r'class="gsc_a_ac[^"]*">(\d+)</a>', row)
        pub_id = unescape(pub_match.group(1))
        publications[pub_id] = {
            "author_pub_id": pub_id,
            "num_citations": int(cite_match.group(1)) if cite_match else 0,
            "bib": {"title": strip_tags(title_match.group(1))},
        }
    if not publications:
        fail("No publications were found on the profile page")

    return {
        "citedby": counts[0],
        "citedby5y": counts[1],
        "hindex": counts[2],
        "hindex5y": counts[3],
        "i10index": counts[4],
        "i10index5y": counts[5],
        "since_year": int(since_match.group(1)),
        "cites_per_year": cites_per_year,
        "publications": publications,
        "updated": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def main() -> None:
    author = parse_profile(fetch_profile())
    print(json.dumps(author, indent=2, ensure_ascii=False))
    os.makedirs("results", exist_ok=True)
    with open("results/gs_data.json", "w", encoding="utf-8") as outfile:
        json.dump(author, outfile, ensure_ascii=False, indent=2)
        outfile.write("\n")
    shieldio_data = {
        "schemaVersion": 1,
        "label": "citations",
        "message": str(author["citedby"]),
    }
    with open("results/gs_data_shieldsio.json", "w", encoding="utf-8") as outfile:
        json.dump(shieldio_data, outfile, ensure_ascii=False)
        outfile.write("\n")


if __name__ == "__main__":
    main()
