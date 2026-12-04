"""Pure extraction from DRAP web pages and PDFs: no network, no database, no AI.

What DRAP publishes (checked 4 Dec 2026 against the live site):
- an RSS feed of the "Product Recalls" category (titles, links, dates; no batch numbers) - see drap_feed.py;
- the "Recall Alerts" category page, which shows the 10 newest alerts *with their full content*: an info table
  (alert number, action date, problem) and a product table (product, manufacturer, batch number, remarks);
- the "All Updates" page (titles, links, dates of everything DRAP posts: recalls, safety alerts, tenders...);
- the "Safety Alerts" page (safety communications about a medicine; they never list batch numbers);
- a PDF of each alert, linked from its page.

The HTML tables are typed by hand and are not always right. Seen on the live site:
  alert 69/71: the Batch and Manufacturer columns swap from row to row;
  alert 71:    the page shows a product table copied from alert 69 (its PDF has the real product);
  alert 68:    the batch is printed with a broken character ("V2605" + U+FFFD) in the page *and* the PDF;
  alert 67:    two batches in one cell separated only by a line break.
So this module never decides that an extraction is right. It extracts what is printed, cross-checks the page
against the title and the PDF, and lists every doubt as an "issue" for the person who reviews it.
Nothing is invented: a value that cannot be read is left empty and an issue says why.
"""
from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from difflib import SequenceMatcher
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from app.services.matcher import batch_norm

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"], start=1)}
_ALERT_NO = re.compile(r"^\s*(\d{1,4})\s*[.):\-]")
_DAY_MONTH_YEAR = re.compile(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})")
_MONTH_DAY_YEAR = re.compile(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})")
# A batch number as DRAP prints it: letters/digits with - / . inside, at least one digit, at most 20 characters.
_BATCH_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-/.]{0,19}$")
_NOT_BATCH_WORDS = {"batch", "batches", "no", "no.", "number", "lot", "and", "&", "nil", "n/a", "na", "-"}
_SPLIT_BATCHES = re.compile(r"[\s,;&]+|\band\b", re.I)
REPLACEMENT_CHAR = "�"

KIND_RECALL, KIND_RAPID, KIND_SAFETY, KIND_OTHER = "recall", "rapid_alert", "safety", "other"


# ---------- small helpers ----------

def norm_url(url: str) -> str:
    """One spelling per page, so the same alert found by the feed and by a page is one record. DRAP's canonical
    host is www.dra.gov.pk (dra.gov.pk answers with a redirect, which would cost an extra request)."""
    u = urlparse(url.strip())
    host = (u.hostname or "").lower()
    if host == "dra.gov.pk":
        host = "www.dra.gov.pk"
    path = u.path if u.path.endswith("/") or u.path.lower().endswith(".pdf") else u.path + "/"
    return f"https://{host}{path}"


def clean(text: str | None) -> str:
    return " ".join((text or "").split())


def cell_text(td: Tag) -> str:
    return clean(td.get_text(" "))


def parse_date(text: str | None) -> date | None:
    """'4th December, 2026', 'December 4, 2026' or ISO '2026-12-04T11:34:42+05:00' -> date. Else None."""
    if not text:
        return None
    t = text.strip()
    try:
        return datetime.fromisoformat(t).date()
    except ValueError:
        pass
    for rx, order in ((_DAY_MONTH_YEAR, "dmy"), (_MONTH_DAY_YEAR, "mdy")):
        m = rx.search(t)
        if not m:
            continue
        d, mon, y = (m[1], m[2], m[3]) if order == "dmy" else (m[2], m[1], m[3])
        month = MONTHS.get(mon.lower()) or MONTHS.get(next((k for k in MONTHS if k.startswith(mon.lower()[:3])), ""))
        if month:
            try:
                return date(int(y), month, int(d))
            except ValueError:
                return None
    return None


def alert_no_from_title(title: str) -> str | None:
    m = _ALERT_NO.match(title or "")
    return m[1] if m else None


def kind_of(title: str, url: str) -> str:
    t, u = (title or "").lower(), (url or "").lower()
    if "rapid alert" in t:
        return KIND_RAPID
    if "recall alert" in t or "/recall_alerts/" in u:
        return KIND_RECALL
    if "safety alert" in t or "/safety_updates/" in u or "/safety_communication/" in u:
        return KIND_SAFETY
    return KIND_OTHER


def classification_of(*texts: str | None) -> str:
    """Maps DRAP's wording to the app's classification. 'recall' when no stronger word is printed."""
    t = " ".join(x or "" for x in texts).lower()
    if "unregistered" in t:
        return "unregistered"
    if "spurious" in t or "falsified" in t or "counterfeit" in t:
        return "falsified"
    if "substandard" in t or "adulterated" in t or "misbranded" in t:
        return "substandard"
    return "recall"


def _key_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower().replace("-", "")) if len(w) >= 3]


def named_in(name: str, text: str) -> bool:
    """Is the brand (first word of the product name) written in text? Allows DRAP's typos (Otrivin/Ortivin)."""
    words = _key_words(name)
    if not words:
        return True
    brand = words[0]
    return any(w == brand or SequenceMatcher(None, w, brand).ratio() >= 0.8 for w in _key_words(text))


# ---------- batch cells ----------

@dataclass
class BatchCell:
    batch_nos: list[str] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)   # printed, but with a broken character: never saved
    issues: list[str] = field(default_factory=list)


def split_batches(text: str) -> BatchCell:
    """'8186 8181', '26G041<br>25M032', 'AS-208', 'V2605�' -> batch numbers and doubts. Never guesses."""
    out = BatchCell()
    seen = set()
    for raw in _SPLIT_BATCHES.split(text or ""):
        tok = raw.strip().strip(".,;:()[]\"'“”‘’")
        if not tok or tok.lower() in _NOT_BATCH_WORDS:
            continue
        if REPLACEMENT_CHAR in tok or not tok.isascii():
            out.unreadable.append(tok)
            out.issues.append(f"Batch \"{tok}\" contains a character that cannot be read. It was not saved; "
                              "read it from the DRAP PDF or ask DRAP.")
            continue
        if not _BATCH_TOKEN.match(tok) or not any(c.isdigit() for c in tok):
            out.issues.append(f"\"{tok}\" in the batch column does not look like a batch number.")
            continue
        n = batch_norm(tok)
        if n in seen:
            continue
        seen.add(n)
        out.batch_nos.append(tok)
        if len(n) <= 3:
            out.issues.append(f"Batch \"{tok}\" is very short, so other products may print the same number. "
                              "Check it carefully.")
    return out


def looks_like_batches(text: str) -> bool:
    """A batch cell is short and every word in it looks like a batch number."""
    t = clean(text)
    if not t or len(t) > 60:
        return False
    cell = split_batches(t)
    return bool(cell.batch_nos or cell.unreadable) and not any("does not look like" in i for i in cell.issues)


# ---------- product cells ----------

_INGREDIENT_START = re.compile(r"\b(Each\b|Contains\b|contains:)", re.I)
_DOSE = re.compile(r"(?:[….]{2,}|…)\s*[\d.,]+\s*(?:mg|mcg|µg|ug|g|ml|iu|%)?|\s[\d.,]+\s*(?:mg|mcg|µg|ug|g|ml|iu|%)\b", re.I)


def ingredients(text: str) -> str | None:
    """'Levonorgestrel…….0.15mg Ethinyl Estradiol…..0.03mg' -> 'Levonorgestrel + Ethinyl Estradiol'.
    Only names that are printed; a reviewer checks them before they are saved."""
    s = re.sub(r"Each\b[^:]{0,60}?contains?\s*:", " ", text, flags=re.I)
    s = re.sub(r"\beq\.?\s*to\s+[A-Za-z]+", " ", s, flags=re.I)
    s = re.sub(r"\s+as\s+[A-Za-z]+", " ", s, flags=re.I)
    names = [clean(x).strip(" .,:;+") for x in _DOSE.split(s)]
    names = [n for n in names if re.search(r"[A-Za-z]{3}", n)]
    return " + ".join(names)[:120] or None


def product_fields(text: str) -> tuple[str, str | None]:
    """'Myteka Film Coated Tablet 10 mg Each Film Coated Tablet Contains: Montelukast Sodium eq. to ...'
    -> ('Myteka Film Coated Tablet 10 mg', 'Montelukast Sodium'). The generic name is only filled from what is
    printed in brackets or after "contains:"; otherwise it is left empty for the reviewer."""
    t = clean(text)
    generic = None
    paren = re.search(r"\(([^()]{3,160})\)", t)
    m = _INGREDIENT_START.search(t)
    name = t[:m.start()].strip() if m and m.start() > 2 else t
    if paren and (not m or paren.start() < m.start()):
        name = t[:paren.start()].strip() or name
        if not re.search(r"veterinary", paren[1], re.I):
            generic = ingredients(paren[1])
    elif m:
        generic = ingredients(t[m.start():])
    return clean(name)[:160], generic


def manufacturer_field(text: str) -> str | None:
    t = clean(text)
    t = re.sub(r"^(?:Purported to be manufactured by|Manufactured by|Mnufactured by)\s*:?\s*", "", t, flags=re.I)
    return t[:200] or None


# ---------- one alert (an <article> on a category page, or a single alert page) ----------

@dataclass
class ProductRow:
    product_name: str
    generic_name: str | None
    manufacturer: str | None
    batch_nos: list[str]
    unreadable_batches: list[str]
    reason: str
    issues: list[str]
    classification: str = "recall"


@dataclass
class AlertPage:
    url: str
    title: str
    alert_no: str | None
    kind: str
    published: date | None
    drap_ref: str | None = None          # "II/S/12-26-71": DRAP's own reference number
    action_date: date | None = None
    problem: str | None = None
    classification: str = "recall"
    pdf_url: str | None = None
    products: list[ProductRow] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    has_product_table: bool = False
    content_hash: str = ""


def _header_index(cells: list[str]) -> dict[str, int]:
    idx = {}
    for i, c in enumerate(cells):
        cl = c.lower()
        if "batch" in cl and "batch" not in idx:
            idx["batch"] = i
        elif "manufactur" in cl and "manufacturer" not in idx:
            idx["manufacturer"] = i
        elif "product" in cl and "product" not in idx:
            idx["product"] = i
        elif "remark" in cl and "remarks" not in idx:
            idx["remarks"] = i
    return idx


def _info_rows(table: Tag) -> dict[str, Tag]:
    rows = {}
    for tr in table.find_all("tr"):
        tds = tr.find_all(["td", "th"])
        if len(tds) >= 2:
            rows[cell_text(tds[0]).lower().rstrip(":")] = tds[1]
    return rows


def parse_article(art: Tag, page_url: str) -> AlertPage:
    a = art.select_one(".entry-title a") or art.select_one(".entry-title")
    title = clean(a.get_text(" ")) if a else ""
    url = norm_url(urljoin(page_url, a["href"])) if a is not None and a.has_attr("href") else norm_url(page_url)
    published = None
    t = art.select_one("time.entry-date.published") or art.select_one("time")
    if t is not None:
        published = parse_date(t.get("datetime") or t.get_text())
    page = AlertPage(url=url, title=title, alert_no=alert_no_from_title(title), kind=kind_of(title, url),
                     published=published)
    content = art.select_one(".entry-content") or art
    for link in content.find_all("a", href=True):
        href = urljoin(page_url, link["href"])
        if href.lower().endswith(".pdf") and "reporting-form" not in href.lower():
            page.pdf_url = href
            break

    product_table = None
    for table in content.find_all("table"):
        rows = _info_rows(table)
        for label, td in rows.items():
            if label.startswith("drap alert no"):
                ref = clean(td.get_text(""))
                ref = re.sub(r"^N\s*o\.?\s*", "", ref, flags=re.I).strip()
                page.drap_ref = ref or None
            elif label.startswith("action date") or label == "date":
                page.action_date = parse_date(cell_text(td))
            elif label.startswith("problem"):
                page.problem = cell_text(td)[:600]
        first = table.find("tr")
        if first is not None and product_table is None:
            idx = _header_index([cell_text(c) for c in first.find_all(["td", "th"])])
            if "batch" in idx and "product" in idx:
                product_table = (table, idx)

    page.classification = classification_of(title, page.problem)
    if page.kind == KIND_SAFETY:
        page.content_hash = _hash(title, page.problem or cell_text(content)[:4000])
        return page
    if page.drap_ref and page.alert_no:
        tail = re.search(r"(\d+)\s*$", page.drap_ref)
        if tail and tail[1].lstrip("0") != page.alert_no.lstrip("0"):
            page.issues.append(f"The page's DRAP reference ({page.drap_ref}) does not end with the alert number "
                               f"in the title ({page.alert_no}).")
    if product_table is None:
        page.issues.append("No product table with a batch column was found on the page.")
    else:
        page.has_product_table = True
        _read_product_table(page, *product_table)
    for p in page.products:
        if title and not named_in(p.product_name, title):
            p.issues.append(f"\"{p.product_name}\" is not named in the notice title. The page may show a table "
                            "from another alert: compare with the DRAP PDF.")
    page.content_hash = _hash(title, page.drap_ref, str(page.action_date),
                              *[f"{p.product_name}|{p.manufacturer}|{','.join(p.batch_nos + p.unreadable_batches)}"
                                for p in page.products])
    return page


def _read_product_table(page: AlertPage, table: Tag, idx: dict[str, int]) -> None:
    rows = table.find_all("tr")[1:]
    width = max(idx.values()) + 1
    for n, tr in enumerate(rows, start=1):
        tds = tr.find_all(["td", "th"])
        cells = [cell_text(td) for td in tds]
        if not any(cells):
            continue
        issues = []
        if len(cells) < width:
            issues.append(f"Row {n} has {len(cells)} cells but the table has {width} columns.")
            cells += [""] * (width - len(cells))
            tds += [None] * (width - len(tds))
        bi, mi = idx["batch"], idx.get("manufacturer")
        batch_td = tds[bi]
        batch_raw = batch_td.get_text("\n") if batch_td is not None else ""
        manu_raw = cells[mi] if mi is not None else ""
        if mi is not None and not looks_like_batches(cells[bi]) and looks_like_batches(cells[mi]):
            # DRAP swapped the two columns in this row: read each value from where it really is
            issues.append(f"Row {n}: the Batch and Manufacturer columns are swapped on the DRAP page; "
                          "they were read the other way round. Check both.")
            batch_raw, manu_raw = tds[mi].get_text("\n"), cells[bi]
        batch = split_batches(batch_raw)
        issues += batch.issues
        name, generic = product_fields(cells[idx["product"]])
        if not name:
            issues.append(f"Row {n}: no product name could be read.")
        if not batch.batch_nos and not batch.unreadable:
            issues.append(f"Row {n}: no batch number is printed for this product.")
        remarks = cells[idx["remarks"]] if "remarks" in idx else ""
        page.products.append(ProductRow(
            product_name=name, generic_name=generic, manufacturer=manufacturer_field(manu_raw),
            batch_nos=batch.batch_nos, unreadable_batches=batch.unreadable,
            reason=(remarks or page.problem or page.title)[:400], issues=issues,
            classification=classification_of(remarks) if classification_of(remarks) != "recall"
            else page.classification))


def _hash(*parts: str | None) -> str:
    return hashlib.sha256("\n".join(p or "" for p in parts).encode("utf-8")).hexdigest()[:32]


def parse_category(html: bytes | str, page_url: str) -> tuple[list[AlertPage], str | None]:
    """A WordPress category page (e.g. Recall Alerts) -> the alerts on it with full content, and the next page."""
    soup = BeautifulSoup(html, "html.parser")
    pages = [parse_article(art, page_url) for art in soup.find_all("article")]
    nxt = soup.select_one("a.next.page-numbers") or soup.select_one(".nav-previous a")
    return [p for p in pages if p.title], (urljoin(page_url, nxt["href"]) if nxt is not None else None)


def parse_alert_page(html: bytes | str, page_url: str) -> AlertPage:
    soup = BeautifulSoup(html, "html.parser")
    art = soup.find("article")
    if art is None:
        return AlertPage(url=norm_url(page_url), title="", alert_no=None, kind=KIND_OTHER, published=None,
                         issues=["The page has no alert content (no <article>)."])
    page = parse_article(art, page_url)
    page.url = norm_url(page_url)
    return page


@dataclass(frozen=True)
class ListingItem:
    url: str
    title: str
    alert_no: str | None
    kind: str
    published: date | None


def parse_all_updates(html: bytes | str, page_url: str) -> list[ListingItem]:
    """DRAP's "All Updates" page: one <li> per post with a link and a date."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for li in soup.select("ul.recent-updates-list li"):
        a = li.find("a", href=True)
        if a is None:
            continue
        title, url = clean(a.get_text(" ")), norm_url(urljoin(page_url, a["href"]))
        d = li.select_one(".post-date")
        out.append(ListingItem(url, title, alert_no_from_title(title), kind_of(title, url),
                               parse_date(d.get_text()) if d is not None else None))
    return out


# ---------- PDF ----------

@dataclass
class PdfCheck:
    status: str                       # "read" | "no_text" | "no_batch_column" | "error"
    batch_nos: list[str] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    drap_ref: str | None = None
    detail: str = ""


def parse_pdf(data: bytes) -> PdfCheck:
    """Read the Batch column of the alert PDF: x-range from the 'Batch' header cell, from under the header down
    to the 'Risk Statement' heading (on the first page or the next). Scanned PDFs have no text: 'no_text'."""
    try:
        import pdfplumber
    except ImportError:  # pragma: no cover - listed in requirements.txt
        return PdfCheck("error", detail="pdfplumber is not installed.")
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            texts = [(p, p.extract_words()) for p in pdf.pages[:3]]
            full = "\n".join(p.extract_text() or "" for p, _ in texts[:1])
            if not any(words for _, words in texts):
                return PdfCheck("no_text", detail="The PDF has no text layer (a scanned image).")
            ref = re.search(r"ALERT\s*No\.?\s*:?\s*(?:No\.?\s*)?([IVX]+/S/[\d\-]+)", full, re.I)
            col = None
            tokens: list[str] = []
            for page_no, (page, words) in enumerate(texts):
                top = 0.0
                if col is None:
                    hdr = next((w for w in words if w["text"].lower().startswith("batch")
                                and any(o["text"].lower().startswith("product") and abs(o["top"] - w["top"]) < 4
                                        for o in words)), None)
                    if hdr is None:
                        continue
                    col = _column_range(page, hdr)
                    top = hdr["bottom"] + 1
                stop = next((w["top"] for w in words if w["text"].lower().startswith("risk") and w["x0"] < 120
                             and w["top"] > top), None)
                if page_no > 0 and stop is None:
                    break
                bottom = (stop or page.height) - 1
                if bottom > top:
                    tokens += (page.crop((col[0], top, col[1], bottom)).extract_text() or "").split()
                if stop is not None:
                    break
            if col is None:
                return PdfCheck("no_batch_column", drap_ref=ref[1] if ref else None,
                                detail="No 'Batch' column header was found in the PDF.")
            cell = split_batches(" ".join(tokens))
            return PdfCheck("read", cell.batch_nos, cell.unreadable, ref[1] if ref else None)
    except Exception as e:  # a broken PDF must not stop the discovery run
        return PdfCheck("error", detail=f"The PDF could not be read ({type(e).__name__}).")


def _column_range(page, hdr: dict) -> tuple[float, float]:
    for t in page.find_tables():
        for row in t.rows[:2]:
            for c in row.cells:
                if c and c[0] - 2 <= hdr["x0"] <= c[2] and c[1] - 4 <= hdr["top"] <= c[3] + 4:
                    return c[0], c[2]
    return hdr["x0"] - 6, hdr["x1"] + 40


def cross_check_pdf(page: AlertPage, pdf: PdfCheck) -> list[str]:
    """Compare the batches on the web page with the batches in the PDF. Returns issues (empty = they agree)."""
    if pdf.status != "read":
        return [f"The DRAP PDF could not be used to confirm the batches: {(pdf.detail or pdf.status).rstrip('.')}."]
    web = {batch_norm(b) for p in page.products for b in p.batch_nos}
    doc = {batch_norm(b) for b in pdf.batch_nos}
    issues = []
    if pdf.unreadable:
        issues.append(f"The DRAP PDF also prints an unreadable batch: {', '.join(pdf.unreadable)}.")
    if not doc and not pdf.unreadable:
        issues.append("No batch number could be read from the DRAP PDF.")
    elif web != doc:
        only_web, only_pdf = sorted(web - doc), sorted(doc - web)
        if only_pdf:
            issues.append(f"The DRAP PDF lists batch(es) {', '.join(only_pdf)} that the web page does not.")
        if only_web:
            issues.append(f"The web page lists batch(es) {', '.join(only_web)} that the DRAP PDF does not.")
    if pdf.drap_ref and page.alert_no and not re.search(rf"\b0*{page.alert_no}\s*$", pdf.drap_ref):
        issues.append(f"The PDF's DRAP reference ({pdf.drap_ref}) does not match alert {page.alert_no}.")
    return issues
