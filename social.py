"""Message leads on Instagram or Facebook, safely.

The app writes a short message and opens the chat; you paste and press Send yourself.
(Sending DMs automatically breaks Instagram/Facebook rules and gets accounts blocked.)
"""
from __future__ import annotations

import datetime as dt
import re

import wixbot as W

NETWORKS = {"instagram": "Instagram", "facebook": "Facebook", "form": "Contact form", "sms": "Text message"}
SOCIAL = ("instagram", "facebook")


def links(lead: dict) -> dict:
    """{'instagram': url, 'facebook': url} from the lead's socials."""
    out = {}
    for part in (lead.get("socials") or "").split(";"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        k, v = k.strip().lower(), v.strip()
        if k in SOCIAL and v.startswith("http") and k not in out:
            out[k] = v
    return out


def handle(url: str) -> str:
    m = re.search(r"(?:instagram|facebook|fb)\.com/(?:pg/)?([A-Za-z0-9_.\-]+)", url or "")
    h = m.group(1) if m else ""
    return "" if h.lower() in ("profile.php", "pages", "people", "groups", "p", "share", "sharer") else h


def chat_url(network: str, url: str) -> str:
    """Opens the DM box straight away where possible; otherwise the profile."""
    h = handle(url)
    if network == "instagram" and h:
        return f"https://ig.me/m/{h}"
    if network == "facebook" and h:
        return f"https://m.me/{h}"
    return url


def channels(lead: dict) -> dict:
    """Every way to reach this lead by hand: Instagram, Facebook, their website's contact form, a text."""
    import calls as C
    out = dict(links(lead))
    site = lead.get("final_url") or lead.get("website") or ""
    if site and not lead.get("no_solicit"):
        out["form"] = site
    ph = C.phones(lead)
    if ph:
        out["sms"] = ph[0]
    return out


def contact_page(site: str) -> str:
    """Their contact page if it exists (Wix sites usually have /contact), otherwise the homepage."""
    import requests
    base = site.rstrip("/")
    for path in ("/contact", "/contact-us", "/contactus", "/contact-1"):
        try:
            r = requests.get(base + path, timeout=5, allow_redirects=True,
                             headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200 and "404" not in (r.url or "") and len(r.text) > 2000:
                return r.url
        except Exception:
            break
    return site


def sender_fields(cfg) -> list[tuple[str, str]]:
    """What contact forms ask for: name, email, phone, website."""
    import outreach as O
    s = O.settings(cfg)
    return [("Name", s["sender_name"]), ("Email", s.get("email") or ""),
            ("Phone", O._say_phone(s.get("phone") or "")), ("Company", s["company"])]


def message(db, cfg, lead: dict, network: str) -> str:
    return W.for_platform(_message(db, cfg, lead, network), lead)


def _message(db, cfg, lead: dict, network: str) -> str:
    import calls as C
    import outreach as O
    import website as WS
    s = O.settings(cfg)
    pts = [p for p, _ in O._issue_points(lead)]
    first = pts[0] if pts else "a few quick changes that could bring you more bookings"
    first = re.sub(r"^(Your|The) ", lambda m: m.group(1).lower() + " ", first).rstrip(".")
    try:
        review = WS.audit_url(db, lead["domain"]) or ""
    except Exception:
        review = ""
    name = C.clean_name(lead)
    me = s["sender_name"].split()[0]
    phone = O._say_phone(s.get("phone") or "")
    if network == "sms":
        return (f"Hi, this is {me} from {s['company']}, a Wix Legend Partner. I was looking at your website and "
                f"noticed {first[0].lower() + first[1:]}. I have made a short report for you. If you are free, "
                f"call me back on {phone} or book a time here: {s['calendly']}. Reply STOP and I won't text again.")
    if network == "form":
        lines = [f"Hi {name} team,",
                 f"I was looking at your website and noticed {first[0].lower() + first[1:]}."
                 + (f" There are a couple more things too: {pts[1][0].lower() + pts[1][1:].rstrip('.')}." if len(pts) > 1 else ""),
                 "I have already made a short report for you showing what I would fix"
                 + (f": {review}" if review else ".") + "",
                 f"I'm {me} from {s['company']}, a Wix Legend Partner. If you are free anytime soon, just call me "
                 f"back on {phone} or book a meeting directly here: {s['calendly']}",
                 f"Thank you,\n{me}\n{s['company']}"]
        return "\n\n".join(lines)
    lines = [f"Hi {name}! I'm {me} from {s['company']}, a Wix Legend Partner.",
             f"I had a look at your website and noticed {first[0].lower() + first[1:]}."]
    if review:
        lines.append(f"I made you a free review with the fixes: {review}")
    lines.append("Would a quick 15-minute walkthrough be helpful? No pressure at all.")
    return "\n\n".join(lines)


def log(db, cfg, lead: dict, network: str) -> None:
    """Note it on the lead and remind you to check for a reply in 3 days."""
    import outreach as O
    st = O.get_outreach(db, lead["domain"]) or {}
    note = f"[{NETWORKS.get(network, network)} message {dt.date.today().isoformat()}] sent by hand"
    status = st.get("status") or "new"
    if status in ("new", "draft"):
        status = "emailed"          # contacted
    O.set_status(db, lead["domain"], status, notes=((st.get("notes") or "") + "\n" + note).strip())
    db.x("INSERT OR REPLACE INTO tasks (domain, kind, due, done) VALUES (?,?,?,0)",
         (lead["domain"], "dm_check", (dt.date.today() + dt.timedelta(days=3)).isoformat()))
    db.set_kv(f"dm:{lead['domain']}:{network}", W.now())


def sent_before(db, lead: dict, network: str) -> str:
    return db.get_kv(f"dm:{lead['domain']}:{network}", "") or ""
