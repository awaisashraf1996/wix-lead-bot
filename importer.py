"""Import leads from a CSV file (from Apollo, Google Sheets, a scraper, another tool...).

Columns are matched by name, in any order. Only the website column is required.
Every website is checked like any other lead (is it Wix? problems? emails?), and the
emails / phones in your file are kept too, so you can contact them straight away.
"""
from __future__ import annotations

import csv
import io
import re

import wixbot as W

FIELDS = {
    "website": ["website", "url", "site", "domain", "web", "homepage", "company website", "website url", "company url"],
    "name": ["name", "business", "business name", "company", "company name", "organization", "title", "account name"],
    "email": ["email", "e-mail", "email address", "emails", "contact email", "work email", "business email"],
    "phone": ["phone", "telephone", "tel", "phone number", "mobile", "cell", "company phone", "work phone", "phones"],
    "city": ["city", "town", "locality"],
    "state": ["state", "province", "region", "state/province", "state code", "st"],
    "country": ["country", "country code"],
    "category": ["category", "industry", "niche", "type", "business type", "keyword", "vertical"],
    "street": ["street", "address", "street address", "address 1", "address1"],
    "postcode": ["zip", "zipcode", "zip code", "postal code", "postcode", "postal"],
}

_US = {v.lower(): k for k, v in W.REGIONS.items() if k.startswith("US-")}
_CA = {v.lower(): k for k, v in W.REGIONS.items() if k.startswith("CA-")}


def _norm(h: str) -> str:
    return re.sub(r"[^a-z0-9/ ]", "", (h or "").strip().lower().replace("_", " "))


def read_rows(path: str) -> tuple[list[dict], dict]:
    """Returns (rows, mapping field->column header)."""
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return [], {}
    head = [_norm(h) for h in rows[0]]
    has_header = not any(re.search(r"https?://|www\.|\.\w{2,}$", c.strip()) for c in rows[0][:2])
    mapping = {}
    if has_header:
        for field, names in FIELDS.items():
            for i, h in enumerate(head):
                if h in names and field not in mapping and i not in mapping.values():
                    mapping[field] = i
        if "website" not in mapping:   # e.g. "Company Website URL"
            for i, h in enumerate(head):
                if any(k in h for k in ("website", "url", "domain")) and i not in mapping.values():
                    mapping["website"] = i
                    break
        data = rows[1:]
        headers = rows[0]
    else:   # no header: website, name
        mapping = {"website": 0, "name": 1} if len(rows[0]) > 1 else {"website": 0}
        data = rows
        headers = [f"column {i + 1}" for i in range(len(rows[0]))]
    out = []
    for r in data:
        rec = {f: (r[i].strip() if i < len(r) else "") for f, i in mapping.items()}
        out.append(rec)
    return out, {f: headers[i] for f, i in mapping.items()}


def region_code(state: str, country: str = "", default: str = "") -> str:
    s = (state or "").strip()
    if not s:
        return default
    if re.fullmatch(r"(US|CA)-[A-Z]{2}", s.upper()):
        return s.upper()
    c = (country or "").strip().lower()
    canada = c in ("ca", "can", "canada")
    low = s.lower()
    if low in _CA:
        return _CA[low]
    if low in _US:
        return _US[low]
    code = s.upper()
    if len(code) == 2:
        if canada and f"CA-{code}" in W.REGIONS:
            return f"CA-{code}"
        if f"US-{code}" in W.REGIONS:
            return f"US-{code}"
        if f"CA-{code}" in W.REGIONS:
            return f"CA-{code}"
    return default


def category_key(text: str, cats: dict, default: str = "custom") -> str:
    t = (text or "").strip().lower()
    if not t:
        return default
    if t in cats:
        return t
    for k, c in cats.items():
        label = (c.get("label") or "").lower()
        if t == label or t in label.split(" (")[0] or label.split(" (")[0] in t:
            return k
    words = set(re.findall(r"[a-z]{4,}", t))
    for k, c in cats.items():
        if words & set(re.findall(r"[a-z]{4,}", (c.get("label") or "").lower())):
            return k
    return default


def _clean_phone(p: str) -> str:
    d = re.sub(r"\D", "", p or "")
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 else ""


def preview(path: str) -> dict:
    rows, mapping = read_rows(path)
    with_site = [r for r in rows if W.normalise_url(r.get("website", ""))]
    return {"rows": len(rows), "with_website": len(with_site), "mapping": mapping}


def import_csv(path: str, db: W.DB, cats: dict, default_region: str, default_category: str = "custom",
               workers: int = W.DEFAULT_WORKERS, full: bool = False) -> dict:
    rows, mapping = read_rows(path)
    if "website" not in mapping:
        raise RuntimeError("No website column found. Name a column 'Website' (or URL / Domain).")
    W.log(f"Importing {len(rows)} rows from {path}")
    W.log("  Columns: " + ", ".join(f"{k} = '{v}'" for k, v in mapping.items()))
    businesses, extra = [], {}
    no_site = dupes = 0
    seen = set()
    for r in rows:
        url = W.normalise_url(r.get("website", ""))
        if not url:
            no_site += 1
            continue
        dom = W.domain_of(url)
        emails = [e.strip().lower() for e in re.split(r"[;,\s]+", r.get("email", "")) if re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[a-z]{2,}", e.strip().lower())]
        if dom in seen:
            dupes += 1
            extra.setdefault(dom, [])
            extra[dom] += [e for e in emails if e not in extra[dom]]
            continue
        seen.add(dom)
        phone = _clean_phone(r.get("phone", ""))
        b = {"key": f"csv:{dom}", "region": region_code(r.get("state", ""), r.get("country", ""), default_region),
             "category": category_key(r.get("category", ""), cats, default_category),
             "name": r.get("name") or "", "website": url, "phone": phone, "street": r.get("street", ""),
             "city": r.get("city", ""), "postcode": r.get("postcode", ""), "email": emails[0] if emails else "",
             "source": "csv-import"}
        db.add_business(b)
        businesses.append(b)
        if emails:
            extra.setdefault(dom, [])
            extra[dom] += [e for e in emails if e not in extra[dom]]
    W.log(f"  {len(businesses)} websites to check ({no_site} rows had no website, {dupes} duplicates)")
    W.run_checks(businesses, db, workers, False, full, step_label="your CSV")
    # keep the emails from your file as contact emails too
    added = 0
    for dom, emails in extra.items():
        row = db.q("SELECT emails, email_sources FROM sites WHERE domain=? AND is_wix=1", (dom,))
        if not row:
            continue
        have = [e.strip() for e in (row[0][0] or "").split(";") if e.strip()]
        new = [e for e in emails if e not in have]
        if new:
            src = (row[0][1] or "")
            src = "; ".join(x for x in [src] + [f"{e} <- your CSV" for e in new] if x)
            db.x("UPDATE sites SET emails=?, email_sources=? WHERE domain=?", ("; ".join(have + new), src, dom))
            added += len(new)
    wix = db.wix_count(list(seen))
    return {"rows": len(rows), "websites": len(businesses), "no_website": no_site, "duplicates": dupes,
            "wix": wix, "emails_added": added, "mapping": mapping}
