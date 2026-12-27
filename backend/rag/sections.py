import re

from bs4 import BeautifulSoup

# section name -> (heading that starts it, headings that end it)
_SECTIONS = {
    "Item 1A": (r"item\s+1a\b", r"item\s+(1b|1c|2)\b"),
    "Item 7": (r"item\s+7\b(?!a)", r"item\s+(7a|8)\b"),
}


def extract_sections(filing_html: str) -> dict[str, str]:
    """Return Risk Factors and MD&A from a 10-K.

    Headings are matched at line starts and the longest span wins, which skips
    the table of contents. Filings that only cross-reference a section yield
    little text for it.
    """
    text = BeautifulSoup(filing_html, "lxml").get_text(separator="\n").replace("\xa0", " ")
    found = {}
    for name, (start, end) in _SECTIONS.items():
        best = ""
        for match in re.finditer(rf"(?im)^[ \t]*{start}", text):
            stop = re.compile(rf"(?im)^[ \t]*{end}").search(text, match.end())
            span = text[match.start() : stop.start() if stop else len(text)].strip()
            if len(span) > len(best):
                best = span
        if best:
            found[name] = best
    return found


def chunk_text(text: str, size: int = 1500, overlap: int = 200) -> list[str]:
    if size <= 0:
        raise ValueError("size must be positive")
    if overlap < 0 or overlap >= size:
        raise ValueError("overlap must satisfy 0 <= overlap < size")
    if not text:
        return []
    step = size - overlap
    return [text[i : i + size] for i in range(0, max(len(text) - overlap, 1), step)]
