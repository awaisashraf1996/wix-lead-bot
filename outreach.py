"""Outreach: audit text, email drafts, approval queue, sending, follow-ups,
reply/unsubscribe detection and the pipeline.

Nothing is ever sent unless you approved that exact email in the app.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import imaplib
import random
import json
import re
import smtplib
import ssl
import time
from email.message import EmailMessage

import wixbot as W

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
PROVIDERS = {
    "Google Workspace / Gmail": ("smtp.gmail.com", 587, "imap.gmail.com", 993),
    "Microsoft 365 / Outlook": ("smtp.office365.com", 587, "outlook.office365.com", 993),
    "Zoho Mail": ("smtp.zoho.com", 587, "imap.zoho.com", 993),
    "Titan Mail": ("smtp.titan.email", 465, "imap.titan.email", 993),
    "Hostinger Mail": ("smtp.hostinger.com", 465, "imap.hostinger.com", 993),
    "GoDaddy / Microsoft 365": ("smtp.office365.com", 587, "outlook.office365.com", 993),
    "GoDaddy Workspace Email": ("smtpout.secureserver.net", 465, "imap.secureserver.net", 993),
    "Other": ("", 587, "", 993),
}
MX_HINTS = [("google.com", "Google Workspace / Gmail"), ("googlemail.com", "Google Workspace / Gmail"),
            ("outlook.com", "Microsoft 365 / Outlook"), ("zoho.", "Zoho Mail"),
            ("titan.email", "Titan Mail"), ("hostinger", "Hostinger Mail"),
            ("secureserver.net", "GoDaddy Workspace Email")]


def detect_provider(email_addr: str) -> tuple[str, list[str]]:
    """Look up the domain's mail servers (MX records) with Google's public DNS
    service and guess the provider. Returns (provider or "", mx hosts)."""
    import requests
    dom = email_addr.split("@")[-1].strip().lower()
    r = requests.get("https://dns.google/resolve", params={"name": dom, "type": "MX"},
                     timeout=15, headers={"User-Agent": W.USER_AGENT})
    hosts = [a["data"].split()[-1].rstrip(".").lower()
             for a in r.json().get("Answer", []) if a.get("type") == 15]
    for hint, name in MX_HINTS:
        if any(hint in h for h in hosts):
            return name, hosts
    return "", hosts

DEFAULTS = {
    "provider": "Google Workspace / Gmail",
    "smtp_host": "smtp.gmail.com", "smtp_port": 587,
    "imap_host": "imap.gmail.com", "imap_port": 993,
    "email": "info@nadevelopers.com",
    "sender_name": "Awais",
    "company": "NA Developers",
    "website": "www.nadevelopers.com",
    "calendly": "https://calendly.com/na-developers",
    "postal_address": "",
    "daily_limit": 100,
    "delay_min": 60, "delay_max": 150,
    "business_hours_only": False,
    "followup_days": [3, 7, 14],
    "job_title": "Founder",
    "autopilot": False,
    "warmup": False,
    "email_theme": "light",
    "whatsapp": "+92 315 5444281",
    "phone": "+1 310 565 3789",
    "wp_move_offer": "",
    "no_limit": False,
    "mailbox_cap": 100,     # what your email plan allows per 24 hours (Hostinger free email: 100)
    "auto_followups": True,
    "proof_line": "Wix Legend Partner · About 2,000 projects in 8 years · 24/7 support · Fixed written quote",
    "portfolio_url": "https://nadevelopers.com/portfolio",
    "offer": "Black Friday: free logo design with every new website order until December 1.",
    "offer_until": "2026-12-01",
}

# Categories where an online booking button really matters
BOOKING_CATEGORIES = {
    "dentist", "chiropractor_physio", "medical_clinic_medspa", "hair_salon_barber",
    "beauty_nails_spa", "fitness_yoga", "pet_services", "photographer", "tattoo",
    "cleaning_movers", "auto_services",
}

SUBJECT = "Regarding Your Website on Wix - {business}"     # every email; follow-ups reply in the same thread

TEMPLATES = {
    1: (SUBJECT,
        "Hi {greeting},\n\n"
        "I was looking at your website {site} and noticed one thing that's probably costing you "
        "customers — {one_issue}\n\n"
        "There are a couple of other quick wins too, so I put them in a short, free review for you.\n\n"
        "I'm {sender_name} from {company}, a Wix Legend Partner — we have built about 2,000 websites. "
        "If you'd like me to walk you through it, just call me back on {phone} or book a quick call here: "
        "{calendly}\n\n"
        "Thank you,\n{sender_name}\n{company} · Wix Legend Partner\n{website}"),
    2: ("Re: " + SUBJECT,
        "Hi {greeting},\n\n"
        "Just following up on my email about your website. The problems I found are easy to fix and "
        "it won't change how you run your site day to day.\n\n"
        "If you have a few minutes this week, just call me back on {phone} or book a time here: "
        "{calendly}\n\n"
        "Thank you,\n{sender_name}\n{company}"),
    3: ("Re: " + SUBJECT,
        "Hi {greeting},\n\n"
        "One quick tip for your website that you can use even if we never work together:\n\n"
        "{quick_win}\n\n"
        "You can see some of our recent work here: {portfolio}\n\n"
        "{offer}"
        "If you would like us to take care of it, call me on {phone} or book a meeting: {calendly}\n\n"
        "Thank you,\n{sender_name}\n{company}"),
    4: ("Re: " + SUBJECT,
        "Hi {greeting},\n\n"
        "I haven't heard back, so I guess the timing isn't right and I won't keep emailing you.\n\n"
        "If you want to update your website later, just reply to this email or call me on {phone} "
        "and I'll pick it up from there.\n\n"
        "{offer}"
        "All the best,\n{sender_name}\n{company}"),
    5: (SUBJECT,
        "Hi {greeting},\n\n"
        "A while ago you said the timing wasn't right, so I'm checking back as promised.\n\n"
        "If updating your website is on your list now, I'm happy to show you what I would change. "
        "Just call me on {phone} or book a meeting here: {calendly}\n\n"
        "{offer}"
        "Thank you,\n{sender_name}\n{company}"),
}

# Proof from nadevelopers.com (edit in Settings > Your details)
DEFAULT_TESTIMONIALS = [
    ["He went above and beyond! His patience with my small details was exceptional!", "Erica F., website client"],
    ["Fantastic service, website looks great, very fast. I'm definitely going to use him again.", "Voiyce, website client"],
    ["Prompt, patient and did an excellent job on my website redesign.", "Renea, redesign client"],
    ["He took all of my requests, answered all of my questions, and really delivered a solid product.", "Fallacious Nature, website client"],
]
# Emails that get the designed HTML version (0 = your answers to replies). The
# first email uses a lighter, personal layout.
BRANDED_STEPS = [0, 1, 2, 3, 4, 5]
STEP_LAYOUT = {0: "reply", 1: "first"}      # everything else uses the "followup" layout
DEFAULTS["testimonials"] = DEFAULT_TESTIMONIALS
DEFAULTS["branded_steps"] = BRANDED_STEPS

FOOTER = ("\n\n--\n{company} · www.nadevelopers.com\n"
          "If you'd rather not hear from us, just reply \"unsubscribe\" and we won't "
          "email you again.")

STATUSES = ["new", "draft", "emailed", "replied", "later", "call_booked", "proposal_sent",
            "won", "lost", "no_reply", "unsubscribed", "bounced", "do_not_contact"]
STATUS_LABELS = {
    "new": "New", "draft": "Draft ready", "emailed": "Emailed", "replied": "Replied",
    "later": "Not now (check back)",
    "call_booked": "Call booked", "proposal_sent": "Proposal sent", "won": "Won",
    "lost": "Lost", "no_reply": "No reply", "unsubscribed": "Unsubscribed",
    "bounced": "Bounced", "do_not_contact": "Do not contact",
}
CLOSED = {"won", "lost", "no_reply", "unsubscribed", "bounced", "do_not_contact"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS outreach (
    domain TEXT PRIMARY KEY, status TEXT, step INTEGER DEFAULT 0, to_addr TEXT,
    first_sent_at TEXT, last_sent_at TEXT, next_due_at TEXT, thread_msgid TEXT,
    notes TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, domain TEXT, step INTEGER, to_addr TEXT,
    subject TEXT, body TEXT, status TEXT, created_at TEXT, approved_at TEXT,
    sent_at TEXT, msgid TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS suppress (value TEXT PRIMARY KEY, reason TEXT, added_at TEXT);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, domain TEXT, kind TEXT, due TEXT, done INTEGER DEFAULT 0,
    UNIQUE(domain, kind)
);
CREATE INDEX IF NOT EXISTS ix_msg_status ON messages(status);
"""


def init(db: W.DB) -> None:
    with db.lock:
        db.conn.executescript(SCHEMA)
        have = {r[1] for r in db.conn.execute("PRAGMA table_info(messages)")}
        if "attachments" not in have:
            db.conn.execute("ALTER TABLE messages ADD COLUMN attachments TEXT")
        if "campaign_id" not in have:
            db.conn.execute("ALTER TABLE messages ADD COLUMN campaign_id INTEGER")
        if "auto_send" not in have:      # you clicked Send: leftovers over the daily limit go out on their own
            db.conn.execute("ALTER TABLE messages ADD COLUMN auto_send INTEGER DEFAULT 0")
        db.conn.execute("CREATE TABLE IF NOT EXISTS campaigns (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                        "name TEXT, created_at TEXT)")
        db.conn.commit()


def settings(cfg) -> dict:
    s = dict(DEFAULTS)
    s.update(cfg.get("outreach", {}))
    return s


def templates(cfg) -> dict:
    t = {k: list(v) for k, v in TEMPLATES.items()}
    for k, v in cfg.get("templates", {}).items():
        t[int(k)] = list(v)
    return t


# ---------------------------------------------------------------------------
# Audit (turns the bot's findings into plain-English points)
# ---------------------------------------------------------------------------
def _issue_points(lead: dict) -> list[tuple[str, str]]:
    """[(problem sentence, quick-win tip)] most persuasive first."""
    issues = lead.get("issues") or ""
    title = (lead.get("title") or "").strip()
    city = lead.get("city") or ""
    label = (W.load_categories().get(lead.get("category") or "", {}).get("label")
             or "your services").split("&")[0].strip().lower()
    out = []
    wp = lead.get("platform") == "wordpress"
    if wp:   # WordPress problems first: these worry owners most
        m = re.search(r"WordPress hasn't been updated in a long time \(version ([\d.]+)\)", issues)
        if m:
            out.append((f"Your website runs an old version of WordPress ({m.group(1)}), which leaves it open to "
                        "hackers and spam.",
                        "Update WordPress, your theme and plugins (after a full backup), or let someone look "
                        "after updates for you every month."))
        if "very old code" in issues:
            out.append(("The site runs very old code that makes it slow and can break on newer phones.",
                        "Update your theme and switch off plugins you no longer use."))
        m = re.search(r"About (\d+) plugins load", issues)
        if m:
            out.append((f"About {m.group(1)} plugins load on your homepage, which slows it down for visitors.",
                        "Remove plugins you don't use and add a caching plugin."))
        if "No secure padlock" in issues:
            out.append(("There's no secure padlock (https), so browsers warn visitors your site is not secure.",
                        "Turn on the free SSL certificate in your hosting account."))
    if "Free Wix address" in issues:
        out.append(("Your site is on a free wixsite.com address, which looks less "
                    "trustworthy to customers and is harder to find on Google.",
                    "Connect your own domain (like yourbusiness.com). It's quick and "
                    "makes the site look instantly more professional."))
    m = re.search(r"Copyright year (\d{4})", issues)
    if m:
        out.append((f"The footer still says © {m.group(1)}, which can make visitors "
                    "wonder if you're still open.",
                    "Update the copyright year in your footer (or make it show the "
                    "current year automatically)."))
    if "Generic or missing page title" in issues:
        shown = f"“{title}”" if title else "nothing useful"
        out.append((f"Your homepage title on Google shows {shown}, so Google can't "
                    "tell what you do or where.",
                    f"Change your homepage SEO title to something like “{label.title()}"
                    f"{' in ' + city if city else ''} | {lead.get('name') or 'Your Business'}”. "
                    "This alone can help you show up in local searches."))
    if "No online booking" in issues and lead.get("category") in BOOKING_CATEGORIES:
        out.append(("I couldn't find an online booking button. Most customers now "
                    "expect to book straight from their phone.",
                    "Add a “Book now” button at the top of the homepage that opens "
                    + ("your booking tool." if wp else "Wix Bookings or your booking tool.")))
    if "No meta description" in issues:
        out.append(("There's no Google description, so Google picks random text from "
                    "the page for your listing.",
                    "Add a 150-character description with your service, city and a "
                    "reason to call. " + ("In WordPress, an SEO plugin like Yoast does this." if wp
                                          else "In Wix: Pages > SEO basics.")))
    m = re.search(r"Thin homepage \((\d+) words\)", issues)
    if m:
        out.append(("The homepage has very little text, so it's hard for Google (and "
                    "new customers) to see everything you offer.",
                    "Add a short section listing your main services, areas you serve "
                    "and a few customer reviews."))
    if "No H1 heading" in issues:
        out.append(("The homepage has no main heading, which Google uses to understand "
                    "the page.",
                    "Set your main homepage headline as Heading 1 in the " + ("page editor." if wp else "Wix editor.")))
    if not out:
        out.append(("The site works, but there's room to make it faster and clearer on "
                    "phones, which is where most of your visitors are.",
                    "Check your site on your phone: keep the phone number and a "
                    "booking/contact button visible at the top."))
    return out


def audit_text(lead: dict) -> str:
    pts = _issue_points(lead)
    name = lead.get("name") or lead.get("site_name") or lead.get("domain")
    lines = [f"Mini audit: {name}", f"Website: {lead.get('final_url') or lead.get('website')}",
             f"Opportunity score: {lead.get('score') or 0}/100", "", "What we found:"]
    lines += [f"  {i}. {p}" for i, (p, _) in enumerate(pts, 1)]
    lines += ["", "Quick wins:"]
    lines += [f"  • {t}" for _, t in pts[:3]]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Choosing the address and writing drafts
# ---------------------------------------------------------------------------
def best_email(lead: dict) -> str:
    emails = [e.strip() for e in (lead.get("emails") or "").split(";") if e.strip()]
    dom = lead.get("domain") or ""
    same = [e for e in emails if e.split("@")[-1].endswith(dom)]
    pref = sorted(same or emails, key=lambda e: (
        not e.startswith(("info@", "contact@", "hello@", "office@")), len(e)))
    return pref[0] if pref else ""


def testimonial_for(domain: str, s: dict) -> tuple[str, str] | None:
    items = [t for t in (s.get("testimonials") or []) if t and t[0]]
    if not items:
        return None
    return tuple(items[sum(map(ord, domain or "x")) % len(items)])


def _say_phone(p: str) -> str:
    d = re.sub(r"\D", "", p)[-10:]
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 else p


def _fill(text: str, lead: dict, s: dict) -> str:
    pts = _issue_points(lead)
    import calls as C
    name = C.clean_name({**lead, "name": lead.get("name") or lead.get("site_name") or ""}) \
        if (lead.get("name") or lead.get("site_name")) else ""
    if name == lead.get("domain"):
        name = ""
    site = (lead.get("final_url") or lead.get("website") or lead.get("domain") or "")
    site = re.sub(r"^https?://(www\.)?", "", site).rstrip("/")
    cat = W.load_categories().get(lead.get("category") or "", {})
    plural = (cat.get("short") or (lead.get("category") or "local businesses").replace("_", " "))
    plural = plural.split(" & ")[0].split(",")[0].lower()
    offer = (s.get("offer") or "").strip()
    if offer and s.get("offer_until"):
        try:
            if dt.date.today() > dt.date.fromisoformat(s["offer_until"]):
                offer = ""
        except ValueError:
            pass
    values = {
        "category_plural": plural, "portfolio": s.get("portfolio_url", ""),
        "offer": (offer + "\n\n") if offer else "",
        "testimonial": (testimonial_for(lead.get("domain", ""), s) or ("", ""))[0],
        "business": name or site, "greeting": f"{name} team" if name else "there",
        "site": site, "city": lead.get("city") or "",
        "issues_bullets": "\n".join(f"• {p}" for p, _ in pts[:3]),
        "one_issue": (pts[0][0] if pts else "a few small things that are easy to fix and would help you get more enquiries."),
        "quick_win": pts[0][1], "calendly": s["calendly"], "company": s["company"],
        "sender_name": s["sender_name"], "website": s["website"],
        "phone": _say_phone(s.get("phone") or ""),
        "postal_address": s["postal_address"],
    }
    try:
        return text.format(**values)
    except (KeyError, IndexError, ValueError):
        out = text
        for k, v in values.items():
            out = out.replace("{" + k + "}", v)
        return out


def make_draft(db: W.DB, cfg, lead: dict, step: int = 1, to_addr: str | None = None,
               subject: str | None = None, body: str | None = None) -> int | None:
    """Create a draft for one lead. Returns message id, or None if not allowed."""
    init(db)
    s = settings(cfg)
    to_addr = to_addr or best_email(lead)
    if not to_addr or is_suppressed(db, to_addr, lead["domain"]) or lead.get("no_solicit"):
        return None
    if step != 0 and db.q("SELECT 1 FROM messages WHERE domain=? AND step=? AND status IN"
                          " ('draft','approved','sent')", (lead["domain"], step)):
        return None
    if subject is None or body is None:
        subj, tbody = templates(cfg)[step]
        subject = _fill(subj, lead, s)
        body = _fill(tbody, lead, s)
    else:
        body = body.replace("{greeting}", _fill("{greeting}", lead, s))
    if step in (1, 5):
        subject = _fill(SUBJECT, lead, s)
    elif step in (2, 3, 4):
        subject = _fill("Re: " + SUBJECT, lead, s)
    subject, body = W.for_platform(subject, lead), W.for_platform(body, lead)
    body = body.rstrip() + _fill(FOOTER, lead, s)
    with db.lock:
        cur = db.conn.execute(
            "INSERT INTO messages (domain, step, to_addr, subject, body, status, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (lead["domain"], step, to_addr, subject, body, "draft", W.now()))
        db.conn.commit()
        mid = cur.lastrowid
    if step == 1:
        set_status(db, lead["domain"], "draft", to_addr=to_addr)
        try:
            import website as WS
            url = WS.audit_url(db, lead["domain"])
            if url:
                WS.add_link_to_draft(db, lead["domain"], url)
        except Exception:
            pass
    return mid


def ai_draft(db: W.DB, cfg, lead: dict, psi_key: str = "") -> int | None:
    """Audit (if needed) + Gemini plan + custom first email as a draft."""
    import ai
    import audit as A
    a = A.get(db, lead["domain"])
    if not a:
        a = A.run(db, lead, psi_key, settings(cfg))
    plan = ai.get_plan(db, lead["domain"]) or ai.make_plan(db, cfg, lead, a)
    return make_draft(db, cfg, lead, 1, subject=plan.get("subject") or None, body=plan.get("email"))


def ai_draft_many(db: W.DB, cfg, levels=("super", "hot"), limit: int = 25, psi_key: str = "") -> int:
    init(db)
    todo = []
    for lead in db.lead_records():
        if lead["level"] not in levels or not lead.get("emails") or lead.get("no_solicit"):
            continue
        st = get_outreach(db, lead["domain"])
        if st and st["status"] != "new":
            continue
        if is_suppressed(db, best_email(lead), lead["domain"]):
            continue
        todo.append(lead)
        if len(todo) >= limit:
            break
    n = 0
    for i, lead in enumerate(todo):
        W.wait_if_paused()
        if W.send_stopped():
            break
        W.progress(phase="ai", done=i, total=len(todo),
                   label=f"Audit + Gemini email: {lead.get('name') or lead['domain']}")
        try:
            if ai_draft(db, cfg, lead, psi_key):
                n += 1
                W.log(f"  Draft ready: {lead.get('name') or lead['domain']}")
        except RuntimeError as e:
            W.log(f"  {lead['domain']}: {e}")
            if "API key" in str(e) or "refused" in str(e):
                raise
        W.progress(phase="ai", done=i + 1, total=len(todo), label="Writing emails")
    W.log(f"{n} custom drafts ready for your approval.")
    return n


def draft_for_level(db: W.DB, cfg, levels=("super", "hot"), limit: int = 50) -> int:
    """Create first-email drafts for leads that have never been contacted."""
    init(db)
    n = 0
    for lead in db.lead_records():
        if n >= limit:
            break
        if lead["level"] not in levels or not lead.get("emails") or lead.get("no_solicit"):
            continue
        st = get_outreach(db, lead["domain"])
        if st and st["status"] not in ("new",):
            continue
        if is_suppressed(db, best_email(lead), lead["domain"]):
            continue
        if make_draft(db, cfg, lead, 1):
            n += 1
    return n


def leads_to_contact(db: W.DB, levels=("super", "hot")) -> int:
    n = 0
    for lead in db.lead_records():
        if lead["level"] in levels and lead.get("emails") and not lead.get("no_solicit"):
            st = get_outreach(db, lead["domain"])
            if not st or st["status"] == "new":
                n += 1
    return n


def contact_today(db: W.DB, cfg, use_ai: bool, approve: bool, psi_key: str = "",
                  campaign_id: int | None = None) -> dict:
    """One click: write first emails for today's Super + Hot leads (as many as today's
    sending limit allows), approve them if you said so, and send them slowly."""
    init(db)
    already = len(messages(db, "approved"))
    room = max(0, daily_limit(db, cfg) - sent_today(db) - already)
    before = {m["id"] for m in messages(db)}
    if room:
        W.log(f"\nContacting Super + Hot leads: up to {room} today.")
        if use_ai:
            ai_draft_many(db, cfg, limit=room, psi_key=psi_key)
        else:
            draft_for_level(db, cfg, limit=room)
    new = [m for m in messages(db, "draft") if m["id"] not in before and m["step"] == 1]
    if campaign_id:
        tag_campaign(db, campaign_id, [m["id"] for m in new])
    out = {"drafted": len(new), "approved": 0, "sent": 0, "room": room, "ids": [m["id"] for m in new]}
    if not approve:
        return out
    for m in new:
        update_message(db, m["id"], status="approved")
    out["approved"] = len(new)
    if W.send_stopped():
        return out
    out["sent"] = send_approved(db, cfg)
    return out


def fix_draft_status(db: W.DB) -> int:
    """Leads marked 'Draft ready' whose draft no longer exists go back to New."""
    init(db)
    rows = db.q("SELECT o.domain FROM outreach o WHERE o.status='draft' AND NOT EXISTS ("
                "SELECT 1 FROM messages m WHERE m.domain=o.domain AND m.status IN ('draft','approved'))")
    for (d,) in rows:
        db.x("UPDATE outreach SET status='new' WHERE domain=?", (d,))
    return len(rows)


PICK_QUEUE = "pick_queue"


def queued_picks(db: W.DB) -> list[str]:
    try:
        return json.loads(db.get_kv(PICK_QUEUE, "[]") or "[]")
    except ValueError:
        return []


def can_contact(db: W.DB, lead: dict) -> str:
    """'' if this lead can get a first email now, else the reason why not."""
    if not lead.get("emails"):
        return "no email address"
    if lead.get("no_solicit"):
        return "their site says no sales emails"
    st = (get_outreach(db, lead["domain"]) or {}).get("status", "new")
    if st not in ("new", "draft"):
        return "already contacted"
    if is_suppressed(db, best_email(lead), lead["domain"]):
        return "on your never-contact list"
    return ""


# ---------------------------------------------------------------------------
# Campaigns: every "Email selected" / "Contact Super + Hot" batch, so you can see
# what went out, when, and who opened or replied.
# ---------------------------------------------------------------------------
def new_campaign(db: W.DB, name: str) -> int:
    init(db)
    with db.lock:
        cur = db.conn.execute("INSERT INTO campaigns (name, created_at) VALUES (?,?)", (name, W.now()))
        db.conn.commit()
        return cur.lastrowid


def campaign_for_today(db: W.DB, name: str, reuse: bool = True) -> int:
    """Clicking 'Contact' several times in a day adds to today's campaign instead of
    making a new one each time. Type your own name to start a separate campaign."""
    init(db)
    if reuse:
        today = dt.date.today().isoformat()
        r = db.q("SELECT id, name FROM campaigns WHERE created_at LIKE ? AND name NOT LIKE 'Marketer:%' "
                 "AND name != 'Earlier emails' ORDER BY id DESC LIMIT 1", (today + "%",))
        if r:
            cid, old = r[0]
            day = dt.date.today().strftime("%d %b")
            states = sorted({x.strip() for part in (old, name) for x in part.split("·")[0].split(",")
                             if x.strip() and day not in x})
            if states:
                db.x("UPDATE campaigns SET name=? WHERE id=?", (", ".join(states[:6]) +
                     (f" +{len(states) - 6}" if len(states) > 6 else "") + f" · {day}", cid))
            return cid
    return new_campaign(db, name)


def resubject_waiting(db: W.DB, cfg) -> int:
    """One-time: emails written but not sent yet get the new subject line."""
    st = settings(cfg)
    recs = {l["domain"]: l for l in db.lead_records()}
    n = 0
    for mid, dom, step in db.q("SELECT id, domain, step FROM messages WHERE status IN ('draft','approved','failed') "
                               "AND step BETWEEN 1 AND 5"):
        lead = recs.get(dom)
        if not lead:
            continue
        subj = W.for_platform(_fill(("Re: " if step in (2, 3, 4) else "") + SUBJECT, lead, st), lead)
        db.x("UPDATE messages SET subject=? WHERE id=?", (subj, mid))
        n += 1
    return n


def rewrite_waiting_first_emails(db: W.DB, cfg) -> int:
    """Rebuild the first emails that are written but not sent yet into the new one-issue style
    (no bullet list). Only touches the old bulleted ones, so hand-edited drafts are left alone."""
    s = settings(cfg)
    recs = {l["domain"]: l for l in db.lead_records()}
    _, tmpl = templates(cfg)[1]
    n = 0
    for mid, dom, body in db.q("SELECT id, domain, body FROM messages WHERE step=1 "
                               "AND status IN ('draft','approved','failed')"):
        lead = recs.get(dom)
        if not lead:
            continue
        if "• " not in (body or "") and "a few problems that could be" not in (body or ""):
            continue                      # already new style, or a custom edit — leave it
        new_body = W.for_platform(_fill(tmpl, lead, s), lead)
        db.x("UPDATE messages SET body=? WHERE id=?", (new_body, mid))
        n += 1
    return n


def merge_todays_campaigns(db: W.DB) -> None:
    """One-time tidy-up: today's several campaigns become one."""
    today = dt.date.today().isoformat()
    rows = db.q("SELECT id FROM campaigns WHERE created_at LIKE ? AND name NOT LIKE 'Marketer:%' "
                "AND name != 'Earlier emails' ORDER BY id", (today + "%",))
    if len(rows) > 1:
        keep = rows[-1][0]
        for (cid,) in rows[:-1]:
            name = db.q("SELECT name FROM campaigns WHERE id=?", (cid,))[0][0]
            campaign_for_today(db, name)          # adds its states to the kept campaign's name
            db.x("UPDATE messages SET campaign_id=? WHERE campaign_id=?", (keep, cid))
            db.x("DELETE FROM campaigns WHERE id=?", (cid,))


def tag_campaign(db: W.DB, cid: int, mids) -> None:
    for mid in mids:
        db.x("UPDATE messages SET campaign_id=? WHERE id=? AND campaign_id IS NULL", (cid, mid))


def campaign_messages(db: W.DB, cid: int) -> list[dict]:
    init(db)
    with db.lock:
        cur = db.conn.execute("SELECT * FROM messages WHERE campaign_id=? ORDER BY id", (cid,))
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]


def lead_signals(db: W.DB, domain: str) -> dict:
    """Opened the review page? Replied? Bounced?"""
    st = (get_outreach(db, domain) or {}).get("status", "")
    opened = bool(db.q("SELECT 1 FROM tasks WHERE domain=? AND kind='viewed'", (domain,)))
    replied = st in ("replied", "call_booked", "proposal_sent", "won", "later") or bool(db.q(
        "SELECT 1 FROM replies WHERE domain=? AND kind NOT IN ('spam','inquiry')", (domain,)))
    return {"opened": opened, "replied": replied, "bounced": st == "bounced", "status": st}


def campaign_stats(db: W.DB) -> list[dict]:
    init(db)
    out = []
    for cid, name, created in db.q("SELECT id, name, created_at FROM campaigns ORDER BY id DESC"):
        ms = campaign_messages(db, cid)
        if not ms:
            continue
        c = {"id": cid, "name": name, "created": created, "total": len(ms),
             "draft": 0, "approved": 0, "sent": 0, "failed": 0, "cancelled": 0,
             "opened": 0, "replied": 0, "bounced": 0}
        for m in ms:
            c[m["status"]] = c.get(m["status"], 0) + 1
            if m["status"] == "sent":
                sig = lead_signals(db, m["domain"])
                c["opened"] += sig["opened"]
                c["replied"] += sig["replied"]
                c["bounced"] += sig["bounced"]
        out.append(c)
    return out


def send_now(db: W.DB, cfg, ids: list[int]) -> dict:
    """You clicked Send on a batch: approve these, send as many as today allows,
    the rest go out by themselves on the next days (while the app is open)."""
    for mid in ids:
        update_message(db, mid, status="approved", approved_at=W.now(), error=None)
        db.x("UPDATE messages SET auto_send=1 WHERE id=?", (mid,))
    sent = send_approved(db, cfg, only_ids=ids)
    waiting = db.q("SELECT COUNT(*) FROM messages WHERE status='approved' AND auto_send=1")[0][0]
    return {"sent": sent, "waiting": waiting}


def send_leftovers(db: W.DB, cfg) -> int:
    """Emails you already clicked Send on but that didn't fit today's limit."""
    ids = [r[0] for r in db.q("SELECT id FROM messages WHERE status='approved' AND auto_send=1 ORDER BY id")]
    if not ids or daily_limit(db, cfg) - sent_today(db) <= 0:
        return 0
    return send_approved(db, cfg, only_ids=ids)


def contact_leads(db: W.DB, cfg, domains: list[str], use_ai: bool, approve: bool, psi_key: str = "",
                  campaign_id: int | None = None) -> dict:
    """Email the leads you picked: write (Gemini or template), approve if you said so,
    and send. Sends today up to the daily limit; the rest stay approved for the next send."""
    init(db)
    out = {"drafted": 0, "approved": 0, "sent": 0, "skipped": 0, "queued": 0}
    picked = [r for r in db.lead_records() if r["domain"] in set(domains)]
    todo = [r for r in picked if not can_contact(db, r)]
    out["skipped"] = len(domains) - len(todo)
    if use_ai:
        # Gemini writes about one a minute and the free plan allows a few hundred a day:
        # write what the next sends need now, keep the rest in a queue for later days.
        cap = min(80, max(25, daily_limit(db, cfg) * 2))   # Gemini free tier: keep batches sane
        later = [r["domain"] for r in todo[cap:]]
        todo = todo[:cap]
        if later:
            q = [d for d in queued_picks(db) if d not in later] + later
            db.set_kv(PICK_QUEUE, json.dumps(q))
            out["later"] = len(later)
            W.log(f"  {len(later)} more picked leads will be written on the next days (Autopilot or "
                  "Contact Super + Hot continues them).")
    for i, lead in enumerate(todo):
        if W.send_stopped():
            break
        W.send_status(f"writing {i + 1} of {len(todo)}")
        W.progress(phase="ai", done=i, total=len(todo), label=f"Writing to {lead.get('name') or lead['domain']}")
        existing = db.q("SELECT id FROM messages WHERE domain=? AND step=1 AND status IN ('draft','approved')",
                        (lead["domain"],))
        mid = existing[0][0] if existing else None
        if not mid:
            try:
                mid = ai_draft(db, cfg, lead, psi_key) if use_ai else make_draft(db, cfg, lead, 1)
            except RuntimeError as e:
                W.log(f"  {lead['domain']}: {e} (used the template instead)")
                mid = make_draft(db, cfg, lead, 1)
        if not mid:
            continue
        out["drafted"] += 1
        out.setdefault("ids", []).append(mid)
        if campaign_id:
            tag_campaign(db, campaign_id, [mid])
        if approve:
            update_message(db, mid, status="approved")
            out["approved"] += 1
    W.send_status("")
    if approve and out["approved"] and not W.send_stopped():
        out["sent"] = send_approved(db, cfg)
        out["queued"] = len(messages(db, "approved"))
    return out


def auto_followups(db: W.DB, cfg) -> int:
    """You approved the first email, so follow-ups go out by themselves (written from your notes when
    there are any). Stops as soon as the lead replies, books, bounces or unsubscribes."""
    if not settings(cfg).get("auto_followups", True):
        return 0
    before = {m["id"] for m in messages(db)}
    create_due_followups(db, cfg)
    n = 0
    for m in messages(db, "draft"):
        if m["id"] not in before and m["step"] >= 2:
            update_message(db, m["id"], status="approved", approved_at=W.now())
            db.x("UPDATE messages SET auto_send=1 WHERE id=?", (m["id"],))
            n += 1
    if n:
        W.log(f"{n} follow-up emails queued to send.")
    return n


def autopilot_day(db: W.DB, cfg, psi_key: str = "") -> dict:
    """Autopilot (only when you turned it on): today's follow-ups plus the next
    Super + Hot leads, approved and sent within the daily limit."""
    import ai
    s = settings(cfg)
    fu_before = {m["id"] for m in messages(db)}
    create_due_followups(db, cfg)
    q = queued_picks(db)
    if q:                                           # leads you picked earlier come first
        room = max(1, daily_limit(db, cfg) - sent_today(db))
        now_, rest = q[:room], q[room:]
        db.set_kv(PICK_QUEUE, json.dumps(rest))
        contact_leads(db, cfg, now_, use_ai=ai.enabled(cfg) and s.get("autopilot_ai", True), approve=True,
                      psi_key=psi_key)
    for m in messages(db, "draft"):
        if m["id"] not in fu_before and m["step"] > 1:
            update_message(db, m["id"], status="approved")
    res = contact_today(db, cfg, use_ai=ai.enabled(cfg) and s.get("autopilot_ai", True), approve=True,
                        psi_key=psi_key)
    db.set_kv("autopilot_last", dt.date.today().isoformat())
    return res


# ---------------------------------------------------------------------------
# Pipeline state
# ---------------------------------------------------------------------------
def get_outreach(db: W.DB, domain: str) -> dict | None:
    init(db)
    with db.lock:
        cur = db.conn.execute("SELECT * FROM outreach WHERE domain=?", (domain,))
        row = cur.fetchone()
        names = [d[0] for d in cur.description]
    return dict(zip(names, row)) if row else None


ON_WON = None   # the app sets this to add a draft project on the website


def set_status(db: W.DB, domain: str, status: str, **fields) -> None:
    init(db)
    was = (get_outreach(db, domain) or {}).get("status")
    cur = get_outreach(db, domain) or {"domain": domain, "step": 0}
    cur.update(fields)
    cur["status"] = status
    cur["updated_at"] = W.now()
    cols = ["domain", "status", "step", "to_addr", "first_sent_at", "last_sent_at",
            "next_due_at", "thread_msgid", "notes", "updated_at"]
    db.x(f"INSERT OR REPLACE INTO outreach ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
         [cur.get(c) for c in cols])
    if status in CLOSED or status in ("replied", "call_booked", "proposal_sent"):
        # stop any follow-ups that were waiting
        db.x("UPDATE messages SET status='cancelled' WHERE domain=? AND status IN ('draft','approved')"
             " AND step > 1", (domain,))
    if status in ("unsubscribed", "do_not_contact", "bounced") and cur.get("to_addr"):
        suppress(db, cur["to_addr"], status)
    if status == "won" and was != "won" and ON_WON:
        try:
            ON_WON(domain)
        except Exception as e:
            W.log(f"  Couldn't add the project to your website: {e}")
    if status == "won":
        today = dt.date.today()
        for kind, days in (("review", 7), ("care_plan", 30), ("referral", 45)):
            db.x("INSERT OR IGNORE INTO tasks (domain, kind, due) VALUES (?,?,?)",
                 (domain, kind, (today + dt.timedelta(days=days)).isoformat()))
    if status == "later" and not fields.get("next_due_at"):
        db.x("UPDATE outreach SET next_due_at=? WHERE domain=?",
             ((dt.date.today() + dt.timedelta(days=75)).isoformat(), domain))


def set_notes(db: W.DB, domain: str, notes: str) -> None:
    st = get_outreach(db, domain)
    set_status(db, domain, st["status"] if st else "new", notes=notes)


def suppress(db: W.DB, value: str, reason: str) -> None:
    init(db)
    db.x("INSERT OR REPLACE INTO suppress VALUES (?,?,?)", (value.lower().strip(), reason, W.now()))


def unsuppress(db: W.DB, value: str) -> None:
    db.x("DELETE FROM suppress WHERE value=?", (value.lower().strip(),))


def is_suppressed(db: W.DB, email_addr: str, domain: str) -> bool:
    init(db)
    vals = [email_addr.lower(), (domain or "").lower(), email_addr.split("@")[-1].lower()]
    return bool(db.q(f"SELECT 1 FROM suppress WHERE value IN ({','.join('?' * len(vals))})", vals))


def messages(db: W.DB, status: str | None = None, domain: str | None = None) -> list[dict]:
    init(db)
    conds, args = [], []
    if status:
        conds.append("status=?"); args.append(status)
    if domain:
        conds.append("domain=?"); args.append(domain)
    sql = "SELECT * FROM messages" + (" WHERE " + " AND ".join(conds) if conds else "") + \
          " ORDER BY id DESC"
    with db.lock:
        cur = db.conn.execute(sql, args)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]


def update_message(db: W.DB, mid: int, **fields) -> None:
    sets = ", ".join(f"{k}=?" for k in fields)
    db.x(f"UPDATE messages SET {sets} WHERE id=?", list(fields.values()) + [mid])


WARMUP_START, WARMUP_STEP = 25, 5


def bounce_rate(db: W.DB, days: int = 7) -> tuple[float, int]:
    """Share of emails sent in the last days that bounced, and how many were sent."""
    init(db)
    since = (dt.datetime.now() - dt.timedelta(days=days)).isoformat(timespec="seconds")
    sent = db.q("SELECT COUNT(DISTINCT domain) FROM messages WHERE status='sent' AND sent_at>=?", (since,))[0][0]
    bounced = db.q("SELECT COUNT(*) FROM outreach WHERE status='bounced' AND updated_at>=?", (since,))[0][0]
    return (bounced / sent if sent else 0.0), sent


def daily_limit(db: W.DB, cfg) -> int:
    """Today's sending limit. With warm-up on, it starts at 25 and rises by 5 each day
    you send, up to your 'Emails per day' setting; too many bounces send it back to 25."""
    s = settings(cfg)
    return min(_app_limit(db, s), _mailbox_room(db, s))


def _mailbox_room(db, s) -> int:
    """Your email plan's own cap counts the last 24 hours, not the calendar day. Going over it
    gets the mailbox blocked (replies to clients included), so the app stops 3 short."""
    cap = int(s.get("mailbox_cap") or 0)
    if cap <= 0:
        return 100000
    since = (dt.datetime.now() - dt.timedelta(hours=24)).isoformat(timespec="seconds")
    last24 = db.q("SELECT COUNT(*) FROM messages WHERE status='sent' AND sent_at >= ?", (since,))[0][0]
    return max(0, sent_today(db) + (cap - 3) - last24)


def _app_limit(db, s) -> int:
    if s.get("no_limit"):
        return 100000          # your choice: only your mailbox's own limit applies
    target = max(1, int(s["daily_limit"]))
    if not s.get("warmup", False) or target <= WARMUP_START:
        return target
    today = dt.date.today().isoformat()
    level = int(db.get_kv("warmup_level", "0") or 0) or WARMUP_START
    if db.get_kv("warmup_date", "") != today:
        last = db.get_kv("warmup_date", "")
        if last:
            had_sends = db.q("SELECT 1 FROM messages WHERE status='sent' AND sent_at LIKE ? LIMIT 1",
                             (last + "%",))
            rate, n = bounce_rate(db)
            if n >= 10 and rate > 0.05:
                level = WARMUP_START
                W.log(f"Warm-up: {rate:.0%} of recent emails bounced, so today's limit goes back to "
                      f"{WARMUP_START}. Clean your list or check Settings > Email account.")
            elif had_sends:
                level += WARMUP_STEP
        db.set_kv("warmup_date", today)
    level = max(1, min(target, level))
    db.set_kv("warmup_level", str(level))
    return level


def sent_today(db: W.DB) -> int:
    init(db)
    today = dt.date.today().isoformat()
    return db.q("SELECT COUNT(*) FROM messages WHERE status='sent' AND sent_at LIKE ?",
                (today + "%",))[0][0]


def counts(db: W.DB) -> dict:
    init(db)
    out = {s: 0 for s in STATUSES}
    for st, n in db.q("SELECT status, COUNT(*) FROM outreach GROUP BY status"):
        out[st] = n
    out["_drafts"] = db.q("SELECT COUNT(*) FROM messages WHERE status='draft'")[0][0]
    out["_approved"] = db.q("SELECT COUNT(*) FROM messages WHERE status='approved'")[0][0]
    out["_sent_today"] = sent_today(db)
    return out


# ---------------------------------------------------------------------------
# Follow-ups
# ---------------------------------------------------------------------------
def _personal(db: W.DB, cfg, lead: dict, step: int) -> dict:
    """When you've added notes on a lead (calls, replies, your own notes) and Gemini is set up,
    the follow-up is written from those notes. Otherwise the normal template is used."""
    import ai
    notes = ((get_outreach(db, lead["domain"]) or {}).get("notes") or "").strip()
    if not notes or not ai.enabled(cfg):
        return {}
    try:
        e = ai.followup_email(db, cfg, lead, notes, "", step)
        subj = templates(cfg)[step][0] if step in (2, 3, 4) else e["subject"]   # same thread
        return {"subject": _fill(subj, lead, settings(cfg)), "body": e["body"]}
    except Exception as ex:
        W.log(f"  Personal follow-up for {lead['domain']} failed ({ex}); using the template.")
        return {}


def create_due_followups(db: W.DB, cfg) -> int:
    init(db)
    s = settings(cfg)
    days = [0] + list(s["followup_days"])
    n = 0
    now = dt.datetime.now()
    leads = {l["domain"]: l for l in db.lead_records()}
    for row in db.q("SELECT domain, step, first_sent_at, to_addr FROM outreach"
                    " WHERE status='emailed'"):
        domain, step, first, to_addr = row
        if not first or step >= len(days):
            continue          # all emails sent: handled below after a grace period
        due = dt.datetime.fromisoformat(first) + dt.timedelta(days=days[step])
        if now >= due and domain in leads:
            if make_draft(db, cfg, leads[domain], step + 1, to_addr, **_personal(db, cfg, leads[domain], step + 1)):
                n += 1
    # "not now" leads: a friendly check-back email after ~75 days
    for domain, due, to_addr in db.q("SELECT domain, next_due_at, to_addr FROM outreach"
                                     " WHERE status='later' AND next_due_at IS NOT NULL"):
        if due and dt.date.today().isoformat() >= due[:10] and domain in leads:
            if make_draft(db, cfg, leads[domain], 5, to_addr, **_personal(db, cfg, leads[domain], 5)):
                n += 1
                db.x("UPDATE outreach SET next_due_at=NULL WHERE domain=?", (domain,))
    # leads that had all their emails and still no answer after the last one
    for domain, first in db.q("SELECT domain, first_sent_at FROM outreach WHERE status='emailed'"
                              " AND step >= ?", (len(days),)):
        if first and now >= dt.datetime.fromisoformat(first) + dt.timedelta(days=days[-1] + 7):
            set_status(db, domain, "no_reply")   # a week after the last email
    return n


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------
def _eastern_now() -> dt.datetime:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        return dt.datetime.utcnow() - dt.timedelta(hours=5)


def in_business_hours(region: str | None = None) -> bool:
    """Mon-Fri 9am-5pm in the lead's own time zone (New York if unknown)."""
    t = None
    tz = W.REGION_TZ.get(region or "")
    if tz:
        try:
            from zoneinfo import ZoneInfo
            t = dt.datetime.now(ZoneInfo(tz))
        except Exception:
            t = None
    t = t or _eastern_now()
    return t.weekday() < 5 and 9 <= t.hour < 17


def _doh(name: str, rtype: str) -> list[str]:
    """DNS lookup through Google's public DNS-over-HTTPS (free, no setup)."""
    import requests
    r = requests.get("https://dns.google/resolve", params={"name": name, "type": rtype},
                     timeout=15, headers={"User-Agent": W.USER_AGENT})
    js = r.json()
    if js.get("Status") not in (0, 3):
        raise RuntimeError("DNS lookup failed")
    return [a.get("data", "") for a in js.get("Answer", [])]


_mx_cache: dict = {}


def address_ok(addr: str) -> bool | None:
    """True if the address's domain can receive email, False if it can't,
    None if we couldn't tell (then we send anyway)."""
    dom = addr.split("@")[-1].lower().strip()
    if dom in _mx_cache:
        return _mx_cache[dom]
    try:
        ok = bool(_doh(dom, "MX")) or bool(_doh(dom, "A"))
    except Exception:
        ok = None
    _mx_cache[dom] = ok
    return ok


def domain_health(email_addr: str) -> list[tuple[bool, str]]:
    """Checks that help your emails land in the inbox (SPF, DKIM, DMARC, MX)."""
    dom = email_addr.split("@")[-1].lower().strip()
    out = []
    mx = _doh(dom, "MX")
    out.append((bool(mx), f"Mail servers (MX): {', '.join(m.split()[-1] for m in mx) if mx else 'none found'}"))
    txt = [t.strip('"') for t in _doh(dom, "TXT")]
    spf = [t for t in txt if t.lower().startswith("v=spf1")]
    out.append((bool(spf), f"SPF: {spf[0][:90] if spf else 'missing - add the SPF record your email provider gives you'}"))
    dmarc = [t.strip('"') for t in _doh("_dmarc." + dom, "TXT") if "v=DMARC1" in t]
    out.append((bool(dmarc), f"DMARC: {dmarc[0][:90] if dmarc else 'missing - add a TXT record at _dmarc with v=DMARC1; p=none'}"))
    found = ""
    for sel in ("google", "selector1", "selector2", "zmail", "titan1", "default", "k1", "s1"):
        try:
            if any("p=" in t for t in _doh(f"{sel}._domainkey.{dom}", "TXT")):
                found = sel
                break
        except RuntimeError:
            continue
    out.append((bool(found), f"DKIM: found ({found})" if found else
                "DKIM: not found under common names - turn on DKIM in your email admin panel"))
    return out


def _smtp(cfg):
    import security
    s = settings(cfg)
    pw = security.get_secret(cfg, "smtp_password")
    if not (s["smtp_host"] and s["email"] and pw):
        raise RuntimeError("Add your email account and app password in Settings first.")
    ctx = ssl.create_default_context()
    if int(s["smtp_port"]) == 465:
        srv = smtplib.SMTP_SSL(s["smtp_host"], int(s["smtp_port"]), context=ctx, timeout=30)
    else:
        srv = smtplib.SMTP(s["smtp_host"], int(s["smtp_port"]), timeout=30)
        srv.starttls(context=ctx)
    srv.login(s["email"], pw)
    return srv


def design_extras(db, domain: str) -> dict:
    """Site address + phone speed score for the first email's snapshot card."""
    out = {}
    try:
        r = db.q("SELECT final_url FROM sites WHERE domain=?", (domain,))
        if r and r[0][0]:
            out["_site"] = r[0][0]
        import audit as A
        a = A.get(db, domain)
        perf = (a or {}).get("psi", {}).get("scores", {}).get("performance")
        if perf is not None:
            out["_speed"] = perf
        import website as WS
        cat = db.q("SELECT category FROM businesses WHERE domain=? LIMIT 1", (domain,))
        work = WS.work_for(db, cat[0][0] if cat else "")
        if work:
            out["work"] = work
    except Exception:
        pass
    return out


def build_message(cfg, msg: dict, thread_msgid: str | None, extras: dict | None = None) -> EmailMessage:
    s = settings(cfg)
    m = EmailMessage()
    m["From"] = email.utils.formataddr((f"{s['sender_name']} at {s['company']}", s["email"]))
    m["To"] = msg["to_addr"]
    m["Subject"] = msg["subject"]
    m["Date"] = email.utils.formatdate(localtime=True)
    m["Message-ID"] = email.utils.make_msgid(domain=s["email"].split("@")[-1])
    m["Reply-To"] = s["email"]
    m["List-Unsubscribe"] = f"<mailto:{s['email']}?subject=unsubscribe>"
    if thread_msgid:
        m["In-Reply-To"] = thread_msgid
        m["References"] = thread_msgid
    m.set_content(msg["body"])
    if msg.get("step") in (s.get("branded_steps") or []):
        import email_design
        sd = dict(s, **(extras or {}))
        m.add_alternative(email_design.to_html(msg["body"], sd, testimonial_for(msg.get("domain", ""), s),
                                               STEP_LAYOUT.get(msg.get("step"), "followup")), subtype="html")
    import json as _json
    import mimetypes
    import os
    for path in _json.loads(msg.get("attachments") or "[]"):
        if os.path.exists(path):
            ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
            maintype, subtype = ctype.split("/", 1)
            with open(path, "rb") as f:
                m.add_attachment(f.read(), maintype=maintype, subtype=subtype,
                                 filename=os.path.basename(path))
    return m


def preview_file(cfg, msg: dict, db=None) -> str:
    """Write an HTML preview of how the email will look and return its path."""
    import email_design
    import html as _h
    import os
    s = settings(cfg)
    head = (f"<div style='font:13px Segoe UI,Arial;max-width:600px;margin:16px auto;color:#16212D'>"
            f"<b>To:</b> {_h.escape(msg.get('to_addr', ''))}<br><b>Subject:</b> {_h.escape(msg.get('subject', ''))}"
            f"</div>")
    if msg.get("step") in (s.get("branded_steps") or []):
        sd = dict(s, **(design_extras(db, msg.get("domain", "")) if db else {}))
        page = email_design.to_html(msg["body"], sd, testimonial_for(msg.get("domain", ""), s),
                                    STEP_LAYOUT.get(msg.get("step"), "followup"))
        page = page.replace('<body style="margin:0;padding:0;background:#F3F5F8">',
                            '<body style="margin:0;padding:0;background:#F3F5F8">' + head, 1)
    else:
        page = ("<html><head><meta charset='utf-8'></head><body style='background:#F3F5F8;padding:8px'>" + head +
                "<div style='max-width:600px;margin:auto;background:#fff;padding:24px 28px;border-radius:10px;"
                "font:15px/1.6 Segoe UI,Arial;color:#16212D'><div style='color:#6B7785;font-size:12px;"
                "margin-bottom:10px'>Plain text only (design is switched off for this email)</div>" +
                _h.escape(msg["body"]).replace("\n", "<br>") + "</div></body></html>")
    path = os.path.join(W.HERE, "output", "email-preview.html")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


def send_samples(cfg, db) -> str:
    """Send the real first email and a real follow-up to your own inbox, through
    your own email account, so you see exactly what a business owner sees."""
    s = settings(cfg)
    lead = next(iter(db.lead_records()), None) or {
        "domain": "brightsmileaustin.com", "name": "Bright Smile Dental", "final_url": "https://brightsmileaustin.com",
        "category": "dentist", "city": "Austin", "region_name": "Texas", "title": "Home | My Site",
        "issues": "Generic or missing page title (weak SEO); Copyright year 2019 (site not updated); "
                  "No online booking button found"}
    srv = _smtp(cfg)
    try:
        for step in (1, 3):
            subj, body = templates(cfg)[step]
            msg = {"to_addr": s["email"], "step": step, "domain": lead["domain"],
                   "subject": "[SAMPLE] " + _fill(subj, lead, s),
                   "body": _fill(body, lead, s) + _fill(FOOTER, lead, s)}
            srv.send_message(build_message(cfg, msg, None, design_extras(db, lead["domain"])))
    finally:
        srv.quit()
    return f"Two sample emails were sent to {s['email']}."


def send_as_client(db: W.DB, cfg, lead: dict, to_addr: str) -> str:
    """Send this lead's real first email to YOU, exactly as the business would get it
    (same subject, review-page link, design). Nothing is recorded as sent to the lead."""
    s = settings(cfg)
    row = db.q("SELECT id, subject, body FROM messages WHERE domain=? AND step=1 AND status IN ('draft','approved')"
               " ORDER BY id DESC LIMIT 1", (lead["domain"],))
    if row:
        mid, subject, body = row[0]
        msg = {"id": mid, "domain": lead["domain"], "step": 1, "subject": subject, "body": body}
        msg = _with_audit_page(db, cfg, msg)
    else:
        subj, tb = templates(cfg)[1]
        body = _fill(tb, lead, s) + _fill(FOOTER, lead, s)
        try:
            import website as WS
            if WS.enabled(cfg) and WS.settings(cfg)["audit_pages"]:
                url = WS.audit_url(db, lead["domain"]) or WS.publish_audit(db, cfg, lead)
                if url:
                    body = WS.insert_review_line(body, WS.AUDIT_LINE.format(url=url))
        except Exception as e:
            W.log(f"  Review page skipped: {e}")
        msg = {"domain": lead["domain"], "step": 1, "subject": _fill(subj, lead, s), "body": body}
    msg["to_addr"] = to_addr
    srv = _smtp(cfg)
    try:
        srv.send_message(build_message(cfg, msg, None, design_extras(db, lead["domain"])))
    finally:
        srv.quit()
    return f"Sent {lead.get('name') or lead['domain']}'s first email to {to_addr}: \"{msg['subject']}\""


def test_connection(cfg, send_to_self: bool = True) -> str:
    srv = _smtp(cfg)
    try:
        if send_to_self:
            s = settings(cfg)
            m = build_message(cfg, {"to_addr": s["email"], "subject": "Lead Bot test email",
                                    "step": 2, "domain": "test",
                                    "body": "Hi Awais,\n\nYour email settings work. This is how your branded "
                                            "follow-ups look.\n\n• Example point one\n• Example point two\n\n"
                                            f"{s['sender_name']}\n{s['company']}" + _fill(FOOTER, {}, s)}, None)
            srv.send_message(m)
    finally:
        srv.quit()
    return "Connected. A test email was sent to your own inbox." if send_to_self else "Connected."


def _with_audit_page(db: W.DB, cfg, msg: dict) -> dict:
    """If the website is connected, make sure the first email links to the lead's
    free audit page (publishing it now if needed). Never blocks sending."""
    try:
        import website as WS
        if not (WS.enabled(cfg) and WS.settings(cfg)["audit_pages"]):
            return msg
        url = WS.audit_url(db, msg["domain"])
        if not url:
            lead = next(iter(db.lead_records("s.domain=?", (msg["domain"],))), None)
            if lead:
                url = WS.publish_audit(db, cfg, lead)
        if url and url not in msg["body"]:
            WS.add_link_to_draft(db, msg["domain"], url)
            row = db.q("SELECT body FROM messages WHERE id=?", (msg["id"],))
            if row:
                msg = dict(msg, body=row[0][0])
    except Exception as e:
        W.log(f"  Audit page skipped for {msg['domain']}: {e}")
    return msg


NET_ERR_RE = re.compile(r"getaddrinfo|Name or service not known|timed out|Network is unreachable|"
                        r"Connection (refused|reset|aborted)|No route to host|temporary failure|"
                        r"Errno 1100[14]|WinError 100(5[0-9]|6[0-9])|EOF occurred", re.I)


def is_network_error(e) -> bool:
    if isinstance(e, smtplib.SMTPRecipientsRefused) or isinstance(e, smtplib.SMTPResponseException):
        return False
    return isinstance(e, (OSError, smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError)) and \
        bool(NET_ERR_RE.search(str(e))) or isinstance(e, (TimeoutError, ConnectionError))


def explain_error(err: str) -> str:
    """Plain-English reason for a failed email."""
    e = err or ""
    if NET_ERR_RE.search(e):
        return "Internet or mail server connection dropped while sending. The email itself is fine: send it again."
    if re.search(r"5\.1\.1|user unknown|does not exist|no such user|recipient.*rejected|address rejected", e, re.I):
        return "This email address doesn't exist (the mail server rejected it)."
    if re.search(r"5\.4\.5|quota|limit exceeded|too many", e, re.I):
        return "Your email provider's daily sending limit was reached. Try again tomorrow."
    if re.search(r"5\.7\.|spam|blocked|policy|reputation", e, re.I):
        return "The receiving server blocked it (spam filter or policy)."
    if re.search(r"auth|password|login", e, re.I):
        return "Email login failed: check the app password in Settings."
    return e[:200] or "Unknown error"


def fix_network_failures(db: W.DB) -> dict:
    """Once: emails that 'failed' only because the internet dropped. If the lead already has
    a newer draft or email, the old copy is cancelled; otherwise it goes back to Waiting for approval."""
    init(db)
    out = {"to_draft": 0, "duplicates": 0}
    for mid, dom, step, err in db.q("SELECT id, domain, step, error FROM messages WHERE status='failed'"):
        if not NET_ERR_RE.search(err or ""):
            continue
        newer = db.q("SELECT 1 FROM messages WHERE domain=? AND step=? AND id!=? AND status IN "
                     "('draft','approved','sent')", (dom, step, mid))
        if newer:
            update_message(db, mid, status="cancelled", error="duplicate: this lead has a newer email")
            out["duplicates"] += 1
        else:
            update_message(db, mid, status="draft", error=None)
            out["to_draft"] += 1
    return out


def send_selected(db: W.DB, cfg, ids: list[int]) -> dict:
    """Send now: works for drafts, approved, failed (try again) and already-sent (send again)."""
    init(db)
    for mid in ids:
        m = db.q("SELECT status FROM messages WHERE id=?", (mid,))
        if m and m[0][0] == "sent":
            # send again as a fresh copy, keep the original in Sent
            db.x("INSERT INTO messages (domain, step, to_addr, subject, body, status, created_at, attachments, "
                 "campaign_id) SELECT domain, 0, to_addr, subject, body, 'draft', ?, attachments, campaign_id "
                 "FROM messages WHERE id=?", (W.now(), mid))
            ids[ids.index(mid)] = db.q("SELECT MAX(id) FROM messages")[0][0]
    return send_now(db, cfg, ids)


def send_approved(db: W.DB, cfg, only_ids=None) -> int:
    """Send approved emails, slowly, up to the daily limit. Uses the app's
    Pause/Stop buttons. only_ids: send just these (Send now). Returns how many were sent."""
    init(db)
    s = settings(cfg)
    queue = list(reversed(messages(db, "approved")))
    if only_ids:
        queue = [m for m in queue if m["id"] in set(only_ids)]
    # Send all first emails (and your own custom ones) before any follow-up: finish the
    # first round, then the 2nd follow-ups, then the 3rd — oldest first within each round.
    queue.sort(key=lambda m: (0 if (m.get("step") or 1) <= 1 else m["step"], m["id"]))
    limit = daily_limit(db, cfg)
    room = max(0, limit - sent_today(db))
    queue = queue[:room]
    if not queue:
        W.log("Nothing to send (no approved emails, or today's limit is reached).")
        return 0
    region_of = {d: r for d, r in db.q("SELECT domain, region FROM businesses")}
    W.log(f"\nSending {len(queue)} approved emails (limit today {limit}"
          + (f", warming up to {s['daily_limit']}" if limit < int(s['daily_limit']) else "") + ")...")
    sent = 0
    net_fails = 0
    srv = None
    pending = list(queue)
    i = -1
    try:
        while pending:
            W.wait_if_paused()
            if W.send_stopped():
                break
            if s["business_hours_only"]:
                # always send to whoever is open right now; never let a closed one block the rest
                ready = [m for m in pending if in_business_hours(region_of.get(m["domain"]))]
                if not ready:
                    W.send_status(f"{sent} sent · {len(pending)} waiting for their business hours "
                                  "(Mon–Fri 9–5 their time)")
                    W.progress(phase="send", done=sent, total=len(queue),
                               label="Waiting for business hours in your leads' time zones")
                    end = time.time() + 60
                    while time.time() < end and not W.send_stopped():
                        time.sleep(0.5)
                    continue
                msg = ready[0]
            else:
                msg = pending[0]
            pending.remove(msg)
            i += 1
            if is_suppressed(db, msg["to_addr"], msg["domain"]):
                update_message(db, msg["id"], status="cancelled", error="unsubscribed")
                continue
            if address_ok(msg["to_addr"]) is False:
                update_message(db, msg["id"], status="failed",
                               error="this address's domain can't receive email")
                set_status(db, msg["domain"], "bounced")
                W.log(f"  SKIPPED {msg['to_addr']}: its domain can't receive email")
                continue
            st = get_outreach(db, msg["domain"]) or {}
            if msg["step"] > 1 and msg["step"] != 5 and st.get("status") != "emailed":
                update_message(db, msg["id"], status="cancelled", error="lead status changed")
                continue
            if msg["step"] == 1 and db.q("SELECT 1 FROM messages WHERE domain=? AND step=1 AND status='sent' "
                                         "AND id!=?", (msg["domain"], msg["id"])):
                update_message(db, msg["id"], status="cancelled", error="this lead already got its first email")
                continue
            if msg["step"] >= 2:
                st_now = (get_outreach(db, msg["domain"]) or {}).get("status") or ""
                if st_now in ("replied", "call_booked", "proposal_sent", "won", "lost", "unsubscribed",
                              "bounced", "do_not_contact"):
                    update_message(db, msg["id"], status="cancelled", error=f"stopped: lead is {st_now}")
                    continue
            if msg["step"] == 1:
                msg = _with_audit_page(db, cfg, msg)
            W.progress(phase="send", done=i, total=len(queue), label=f"Sending to {msg['to_addr']}")
            try:
                if srv is None:
                    srv = _smtp(cfg)
                em = build_message(cfg, msg, st.get("thread_msgid") if msg["step"] > 1 else None,
                                   design_extras(db, msg["domain"]))
                try:
                    srv.send_message(em)
                except smtplib.SMTPServerDisconnected:
                    srv = _smtp(cfg)          # the connection timed out while we waited: reconnect once
                    srv.send_message(em)
            except (smtplib.SMTPException, OSError) as e:
                srv = None
                if isinstance(e, smtplib.SMTPAuthenticationError):
                    raise RuntimeError("Email login failed. Check the app password in Settings.")
                if is_network_error(e):
                    # internet dropped: this email is fine, keep it and wait for the connection
                    pending.insert(0, msg)
                    i -= 1
                    net_fails += 1
                    if net_fails > 6:
                        W.log("  No internet for a while: stopped. The rest stay approved and go out "
                              "on your next send.")
                        break
                    W.log(f"  No connection to the mail server ({e}). Trying again in "
                          f"{30 * net_fails} seconds...")
                    W.send_status(f"{sent} sent · waiting for the internet to come back")
                    end = time.time() + 30 * net_fails
                    while time.time() < end and not W.send_stopped():
                        time.sleep(0.5)
                    continue
                update_message(db, msg["id"], status="failed", error=str(e)[:300])
                W.log(f"  FAILED {msg['to_addr']}: {explain_error(str(e))}")
                continue
            net_fails = 0
            stamp = W.now()
            update_message(db, msg["id"], status="sent", sent_at=stamp, msgid=em["Message-ID"])
            if msg["step"] == 0:          # an answer to their reply: keep the status
                cur = get_outreach(db, msg["domain"]) or {}
                set_status(db, msg["domain"], cur.get("status") or "replied", last_sent_at=stamp)
            else:
                fields = {"step": msg["step"] if msg["step"] != 5 else 4,
                          "last_sent_at": stamp, "to_addr": msg["to_addr"]}
                if msg["step"] in (1, 5):
                    fields.update(first_sent_at=stamp, thread_msgid=em["Message-ID"])
                set_status(db, msg["domain"], "emailed", **fields)
            sent += 1
            W.log(f"  SENT step {msg['step']} to {msg['to_addr']}")
            W.progress(phase="send", done=i + 1, total=len(queue), label=f"Sent {sent}")
            W.send_status(f"{sent} sent · {len(pending)} to go")
            if pending:
                wait = random.uniform(s["delay_min"], s["delay_max"])
                end = time.time() + wait
                while time.time() < end and not W.send_stopped():
                    time.sleep(0.5)
    finally:
        W.send_status("")
        if srv is not None:
            try:
                srv.quit()
            except Exception:
                pass
    W.log(f"Sent {sent} emails.")
    return sent


# ---------------------------------------------------------------------------
# Inbox check: replies, unsubscribes, bounces
# ---------------------------------------------------------------------------
AUTO_SUBJECT_RE = re.compile(r"out of (the )?office|automatic reply|auto.?reply|autoreply|auto.?response|"
                             r"away from (the )?office|on vacation|on leave|thank you for (your )?(email|"
                             r"message|contacting)|we (have )?received your (email|message)", re.I)


UNSUB_RE = re.compile(r"^\s*(re:\s*)*(unsubscribe|remove me|stop|opt.?out)\b", re.I)


def is_unsubscribe(raw: bytes) -> bool:
    """'Unsubscribe' emails, including the ones Gmail/Outlook send when someone clicks their
    Unsubscribe button (those are machine-sent, so they look like auto-replies)."""
    import email as _email
    msg = _email.message_from_bytes(raw)
    if UNSUB_RE.search(msg.get("Subject", "") or ""):
        return True
    try:
        _f, _s, text = _message_text(raw)
    except Exception:
        return False
    body = re.sub(r"\s+", " ", text or "").strip()
    return len(body) < 200 and bool(re.search(r"\b(unsubscribe|remove me|stop emailing|opt.?out)\b", body, re.I))


def is_bounce_mail(frm: str) -> bool:
    return bool(re.search(r"mailer-daemon|postmaster|mail delivery", frm or "", re.I))


def is_auto_reply(raw: bytes) -> bool:
    """Out-of-office and 'thanks, we got your message' robots are not real replies."""
    import email as _email
    if is_unsubscribe(raw):
        return False
    msg = _email.message_from_bytes(raw)
    auto = (msg.get("Auto-Submitted") or "").lower()
    if auto and auto != "no":
        return True
    if msg.get("X-Autoreply") or msg.get("X-Autorespond") or msg.get("X-Auto-Response-Suppress", "").lower() in ("all", "oof"):
        return True
    if (msg.get("Precedence") or "").lower() in ("auto_reply", "bulk", "junk"):
        return True
    return bool(AUTO_SUBJECT_RE.search(msg.get("Subject", "") or ""))


def _message_text(raw: bytes) -> tuple[str, str, str]:
    """(from address, subject, plain text) from a raw email."""
    import email as _email
    from email.header import decode_header, make_header
    msg = _email.message_from_bytes(raw)
    try:
        subject = str(make_header(decode_header(msg.get("Subject", ""))))
    except Exception:
        subject = msg.get("Subject", "")
    frm = email.utils.parseaddr(msg.get("From", ""))[1].lower()
    plain, html = "", ""
    for part in (msg.walk() if msg.is_multipart() else [msg]):
        if part.get_content_type() in ("text/plain", "text/html") and not part.get_filename():
            try:
                payload = part.get_payload(decode=True) or b""
                t = payload.decode(part.get_content_charset() or "utf-8", "ignore")
            except Exception:
                continue
            if part.get_content_type() == "text/html":
                html = t
            else:
                plain = t
    text = W.html_to_text(html) if html else plain
    text = W.clean_incoming(text)
    # drop any quoted original the cleaner missed
    text = re.split(r"\n\s*On .{5,120}wrote:|\n-{2,}\s*Original Message|\n>+", text)[0]
    return frm, subject, text.strip()


def _fetch(im, mid) -> bytes:
    typ, data = im.fetch(mid, "(BODY.PEEK[]<0.60000>)")
    return b"".join(p[1] for p in data if isinstance(p, tuple))


def _sender_matches(frm: str, to_addr: str | None, site_dom: str) -> bool:
    """IMAP's FROM search matches any part of the address ('ace.com' also finds
    'grace.com'), so check the sender properly before calling it a reply."""
    frm = (frm or "").lower()
    if to_addr and frm == to_addr.lower():
        return True
    dom = frm.rsplit("@", 1)[-1]
    site_dom = (site_dom or "").lower().removeprefix("www.")
    return bool(site_dom) and not site_dom.endswith("wixsite.com") and (dom == site_dom or dom.endswith("." + site_dom))


def _msg_date(raw: bytes):
    import email as _email
    try:
        d = email.utils.parsedate_to_datetime(_email.message_from_bytes(raw).get("Date"))
        return d.astimezone().replace(tzinfo=None) if d else None   # local time, like W.now()
    except Exception:
        return None


def _in_reply_to(raw: bytes) -> str:
    import email as _email
    m = _email.message_from_bytes(raw)
    return " ".join([m.get("In-Reply-To") or "", m.get("References") or ""])


def clean_false_replies(db: W.DB) -> int:
    """Undo 'replied' marks that came from emails that weren't really from the lead.
    (Real replies from another address are found again by their email thread.)"""
    init(db)
    fixed = 0
    for rid, domain, frm in db.q("SELECT id, domain, from_addr FROM replies"):
        if domain.startswith("inquiry-") or "@" in domain:
            continue
        o = get_outreach(db, domain) or {}
        if not _sender_matches(frm, o.get("to_addr"), domain.split("/")[0]):
            db.x("DELETE FROM replies WHERE id=?", (rid,))
            fixed += 1
    for (domain,) in db.q("SELECT domain FROM outreach WHERE status IN ('replied','later','lost')"):
        if not db.q("SELECT 1 FROM replies WHERE domain=?", (domain,)) and \
                db.q("SELECT 1 FROM messages WHERE domain=? AND status='sent'", (domain,)):
            db.x("UPDATE outreach SET status='emailed' WHERE domain=?", (domain,))
    return fixed


def _imap(cfg):
    import security
    s = settings(cfg)
    pw = security.get_secret(cfg, "smtp_password")
    if not (s["imap_host"] and pw):
        raise RuntimeError("Add your email account in Settings > Email account first.")
    im = imaplib.IMAP4_SSL(s["imap_host"], int(s["imap_port"]))
    im.login(s["email"], pw)
    return im


def lead_for_sender(db: W.DB, frm: str, refs: str = "") -> str | None:
    """Which lead (domain) an email is from, or None."""
    frm = (frm or "").lower()
    for domain, to_addr in db.q("SELECT domain, to_addr FROM outreach"):
        if _sender_matches(frm, to_addr, domain.split("/")[0]):
            return domain
    if refs.strip():
        for domain, msgid in db.q("SELECT domain, msgid FROM messages WHERE msgid IS NOT NULL"):
            if msgid in refs:
                return domain
    return None


def inbox_list(db: W.DB, cfg, limit: int = 80, folder: str = "INBOX") -> list[dict]:
    """The newest emails in your inbox, each matched to a lead when it is from one."""
    import email as _email
    from email.header import decode_header, make_header
    im = _imap(cfg)
    try:
        im.select(folder, readonly=True)
        typ, data = im.uid("search", None, "ALL")
        uids = data[0].split()[-limit:] if typ == "OK" and data and data[0] else []
        out = []
        if not uids:
            return out
        typ, data = im.uid("fetch", b",".join(uids).decode(),
                           "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE IN-REPLY-TO REFERENCES "
                           "AUTO-SUBMITTED X-AUTOREPLY PRECEDENCE)])")
        for part in data or []:
            if not isinstance(part, tuple):
                continue
            meta = part[0].decode("utf-8", "ignore")
            uid = re.search(r"UID (\d+)", meta)
            m = _email.message_from_bytes(part[1])
            try:
                subject = str(make_header(decode_header(m.get("Subject", ""))))
            except Exception:
                subject = m.get("Subject", "")
            name, addr = email.utils.parseaddr(m.get("From", ""))
            try:
                name = str(make_header(decode_header(name)))
            except Exception:
                pass
            refs = " ".join([m.get("In-Reply-To") or "", m.get("References") or ""])
            d = None
            try:
                d = email.utils.parsedate_to_datetime(m.get("Date")).astimezone()
            except Exception:
                pass
            out.append({"uid": uid.group(1) if uid else "", "from": addr.lower(), "name": name or addr,
                        "subject": subject or "(no subject)", "date": d.strftime("%d %b %H:%M") if d else "",
                        "ts": d.timestamp() if d else 0, "unread": "\\Seen" not in meta,
                        "auto": is_auto_reply(part[1]) or is_bounce_mail(addr + " " + (name or "")),
                        "bounce": is_bounce_mail(addr + " " + (name or "")),
                        "unsub": is_unsubscribe(part[1]), "refs": refs,
                        "lead": lead_for_sender(db, addr, refs)})
        out.sort(key=lambda x: x["ts"], reverse=True)
        # someone who asked to unsubscribe never gets another email, even before the next inbox check
        for m in out:
            if m["unsub"] and m["lead"]:
                st = (get_outreach(db, m["lead"]) or {}).get("status")
                if st and st not in ("unsubscribed", "won"):
                    set_status(db, m["lead"], "unsubscribed")
                    W.log(f"  UNSUBSCRIBED: {m['lead']} (no more emails)")
        return out
    finally:
        try:
            im.logout()
        except Exception:
            pass


def inbox_read(cfg, uid: str, folder: str = "INBOX") -> dict:
    """Full text of one email (without marking it as read)."""
    import email as _email
    im = _imap(cfg)
    try:
        im.select(folder, readonly=True)
        typ, data = im.uid("fetch", uid, "(BODY.PEEK[]<0.200000>)")
        raw = b"".join(p[1] for p in data if isinstance(p, tuple))
        m = _email.message_from_bytes(raw)
        frm, subject, _ = _message_text(raw)
        plain, html = "", ""
        for part in (m.walk() if m.is_multipart() else [m]):
            if part.get_content_type() in ("text/plain", "text/html") and not part.get_filename():
                try:
                    t = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "ignore")
                except Exception:
                    continue
                if part.get_content_type() == "text/html":
                    html = t
                else:
                    plain = t
        text = W.clean_incoming(W.html_to_text(html) if html else plain)
        return {"from": frm, "subject": subject, "text": text, "html": html, "refs": _in_reply_to(raw)}
    finally:
        try:
            im.logout()
        except Exception:
            pass


def check_inbox(db: W.DB, cfg, days: int = 30) -> dict:
    """Reads your inbox: sorts replies (interested / question / not now / no /
    unsubscribe), spots Calendly bookings and bounces."""
    import ai
    import security
    init(db)
    ai.init(db)
    s = settings(cfg)
    pw = security.get_secret(cfg, "smtp_password")
    if not (s["imap_host"] and pw):
        raise RuntimeError("Add your email account in Settings first.")
    since = (dt.date.today() - dt.timedelta(days=days)).strftime("%d-%b-%Y")
    res = {"replied": 0, "unsubscribed": 0, "bounced": 0, "booked": 0}
    if db.get_kv("replies_checked_v2", "") != "1":
        n = clean_false_replies(db)
        db.set_kv("replies_checked_v2", "1")
        if n:
            W.log(f"  Removed {n} wrong 'replied' mark(s) from emails that weren't from the lead.")
    contacted = db.q("SELECT domain, to_addr, status FROM outreach WHERE status IN"
                     " ('emailed','no_reply','replied','later','call_booked','proposal_sent')")
    if not contacted:
        return res
    W.log("\nChecking your inbox...")
    leads = {l["domain"]: l for l in db.lead_records()}
    im = imaplib.IMAP4_SSL(s["imap_host"], int(s["imap_port"]))
    try:
        im.login(s["email"], pw)
        im.select("INBOX", readonly=True)
        for i, (domain, to_addr, status) in enumerate(contacted):
            W.progress(phase="inbox", done=i, total=len(contacted), label=f"Checking {domain}")
            ids = set()
            site_dom = domain.split("/")[0]
            for who in {to_addr or "", "" if site_dom.endswith(".wixsite.com") else site_dom}:
                if not who:
                    continue
                typ, data = im.search(None, "SINCE", since, "FROM", f'"{who}"')
                if typ == "OK" and data and data[0]:
                    ids.update(data[0].split())
            # Replies from a different address (e.g. the owner's Gmail) still answer our email thread.
            sent_ids = [m for (m,) in db.q("SELECT msgid FROM messages WHERE domain=? AND msgid IS NOT NULL",
                                           (domain,))]
            for sent_id in sent_ids:
                typ, data = im.search(None, "SINCE", since, "HEADER", "In-Reply-To", sent_id)
                if typ == "OK" and data and data[0]:
                    ids.update(data[0].split())
            first = (get_outreach(db, domain) or {}).get("first_sent_at") or ""
            for mid in sorted(ids, key=int)[-3:]:
                raw = _fetch(im, mid)
                frm, subject, text = _message_text(raw)
                if frm == (s.get("email") or "").lower():
                    continue            # our own sent copy
                in_thread = any(x and x in _in_reply_to(raw) for x in sent_ids)
                if not in_thread and not _sender_matches(frm, to_addr, site_dom):
                    continue            # someone else whose address only looks similar
                when = _msg_date(raw)
                if first and when and when.isoformat() < first[:19]:
                    continue            # older than our first email, so not a reply to it
                if is_auto_reply(raw):
                    W.log(f"  Auto-reply from {domain} ignored (out of office / robot).")
                    continue
                snippet = text[:3000]
                if db.q("SELECT 1 FROM replies WHERE domain=? AND subject=? AND snippet=?",
                        (domain, subject, snippet)):
                    continue                     # already sorted earlier
                kind = "unsubscribe" if is_unsubscribe(raw) else ai.classify(cfg, f"Subject: {subject}\n{text}")
                db.x("INSERT OR IGNORE INTO replies (domain, from_addr, subject, snippet, kind,"
                     " received_at) VALUES (?,?,?,?,?,?)", (domain, frm, subject, snippet, kind, W.now()))
                new_status = {"unsubscribe": "unsubscribed", "no": "lost", "later": "later"}.get(kind, "replied")
                if status in ("call_booked", "proposal_sent") and new_status == "replied":
                    new_status = status          # don't move them backwards
                if kind == "unsubscribe":
                    res["unsubscribed"] += 1
                else:
                    res["replied"] += 1
                set_status(db, domain, new_status)
                status = new_status
                W.log(f"  REPLY from {domain}: {ai.REPLY_KINDS[kind]}")
        # Calendly bookings
        typ, data = im.search(None, "SINCE", since, "FROM", '"calendly"')
        ids = data[0].split() if typ == "OK" and data and data[0] else []
        addr_to_domain = {(a or "").lower(): d for d, a, _ in contacted if a}
        for mid in ids[-100:]:
            frm, subject, text = _message_text(_fetch(im, mid))
            if not re.search(r"new event|scheduled|booked|invitee", subject + " " + text[:500], re.I):
                continue
            blob = text.lower()
            for a, d in addr_to_domain.items():
                site = d.split("/")[0]
                if a in blob or (site and not site.endswith("wixsite.com") and site in blob):
                    st = (get_outreach(db, d) or {}).get("status")
                    if st not in ("call_booked", "proposal_sent", "won"):
                        set_status(db, d, "call_booked")
                        res["booked"] += 1
                        W.log(f"  CALL BOOKED (Calendly): {leads.get(d, {}).get('name') or d}")
        # bounces
        typ, data = im.search(None, "SINCE", since, "FROM", '"mailer-daemon"')
        ids = data[0].split() if typ == "OK" and data and data[0] else []
        for mid in ids[-200:]:
            typ, msgdata = im.fetch(mid, "(BODY.PEEK[TEXT]<0.6000>)")
            blob = b" ".join(p[1] for p in msgdata if isinstance(p, tuple)).decode("utf-8", "ignore").lower()
            for a, d in addr_to_domain.items():
                if a and a in blob and (get_outreach(db, d) or {}).get("status") != "bounced":
                    set_status(db, d, "bounced")
                    res["bounced"] += 1
                    W.log(f"  BOUNCED {a}")
    finally:
        try:
            im.logout()
        except Exception:
            pass
    W.progress(phase="inbox", done=len(contacted), total=len(contacted), label="Inbox checked")
    W.log(f"Inbox: {res['replied']} replies, {res['booked']} calls booked, "
          f"{res['unsubscribed']} unsubscribes, {res['bounced']} bounces.")
    return res


# ---------------------------------------------------------------------------
# After-sale reminders, results, backups
# ---------------------------------------------------------------------------
TASK_LABELS = {"review": "Ask for a Google review", "care_plan": "Offer the monthly care / SEO plan",
               "referral": "Ask for a referral",
               "viewed": "🔥 Opened their free review, follow up today",
               "inquiry": "New inquiry from your website, reply",
               "call_back": "📞 Call back today (they asked)",
               "inbound": "☎ Ava took a call",
               "dm_check": "💬 Check for a reply to your Instagram/Facebook message"}


def due_tasks(db: W.DB) -> list[tuple]:
    init(db)
    return db.q("SELECT id, domain, kind, due FROM tasks WHERE done=0 AND due <= ? ORDER BY due",
                (dt.date.today().isoformat(),))


def done_task(db: W.DB, tid: int) -> None:
    db.x("UPDATE tasks SET done=1 WHERE id=?", (tid,))


def funnel(db: W.DB) -> list[dict]:
    """Results by category: contacted, replied, booked, won."""
    init(db)
    rows = db.q("""SELECT b.category, o.status FROM outreach o
                   JOIN businesses b ON b.domain = o.domain
                   WHERE o.status NOT IN ('new','draft') GROUP BY o.domain""")
    out: dict = {}
    for cat, st in rows:
        r = out.setdefault(cat or "other", {"category": cat or "other", "emailed": 0, "replied": 0,
                                            "booked": 0, "won": 0})
        r["emailed"] += 1
        if st in ("replied", "later", "call_booked", "proposal_sent", "won", "lost"):
            r["replied"] += 1
        if st in ("call_booked", "proposal_sent", "won"):
            r["booked"] += 1
        if st == "won":
            r["won"] += 1
    return sorted(out.values(), key=lambda r: -r["emailed"])


def backup(db_path: str, keep: int = 14) -> str | None:
    """Once a day, copy the database to backups/ (keeps the last 14)."""
    import os
    import sqlite3
    folder = os.path.join(os.path.dirname(db_path), "backups")
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, f"wixbot-{dt.date.today().isoformat()}.sqlite")
    if os.path.exists(target) or not os.path.exists(db_path):
        return None
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(target)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    files = sorted(f for f in os.listdir(folder) if f.startswith("wixbot-"))
    for old in files[:-keep]:
        try:
            os.remove(os.path.join(folder, old))
        except OSError:
            pass
    return target
