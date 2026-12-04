"""Phone calls you make yourself, with help:
- a call script written for each lead (Gemini if you have a key, a good template if not)
- a call list: who to ring today and why
- log how the call went; the app updates the pipeline, sets reminders and can draft a follow-up email.
Nothing here dials automatically or uses an AI voice. You make every call.
"""
from __future__ import annotations

import datetime as dt
import json
import re

import wixbot as W

SCHEMA = """
CREATE TABLE IF NOT EXISTS call_scripts (domain TEXT PRIMARY KEY, data TEXT, source TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT, domain TEXT, phone TEXT, outcome TEXT, notes TEXT,
    called_at TEXT, callback_on TEXT
);
CREATE INDEX IF NOT EXISTS ix_calls_domain ON calls(domain);
"""

OUTCOMES = [
    ("no_answer", "No answer"),
    ("voicemail", "Left voicemail"),
    ("gatekeeper", "Spoke to staff"),
    ("call_back", "Call back later"),
    ("interested", "Interested"),
    ("booked", "Booked a meeting"),
    ("not_interested", "Not interested"),
    ("wrong_number", "Wrong number"),
    ("closed", "Business closed"),
    ("do_not_call", "Don't call again"),
]
OUTCOME_LABELS = dict(OUTCOMES)
# outcomes that leave the lead on the call list (try again later)
RETRY = {"no_answer": 2, "voicemail": 3, "gatekeeper": 2}
MAX_TRIES = 3


def init(db: W.DB) -> None:
    with db.lock:
        db.conn.executescript(SCHEMA)
        have = {r[1] for r in db.conn.execute("PRAGMA table_info(calls)")}
        if "by_name" not in have:
            db.conn.execute("ALTER TABLE calls ADD COLUMN by_name TEXT")
        db.conn.commit()


# ---------------------------------------------------------------------------
# Phone numbers and local time
# ---------------------------------------------------------------------------
def phones(lead: dict) -> list[str]:
    raw = [p.strip() for p in (lead.get("phones") or "").split(";")] + [(lead.get("listed_phone") or "").strip()]
    out = []
    for p in raw:
        d = re.sub(r"\D", "", p)
        if len(d) == 11 and d.startswith("1"):
            d = d[1:]
        if len(d) == 10 and d not in out:
            out.append(d)
    return out


def pretty(d: str) -> str:
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 else d


def tel(d: str) -> str:
    return "tel:+1" + d


def local_time(lead: dict) -> dt.datetime | None:
    tz = W.REGION_TZ.get(lead.get("region") or "")
    if not tz:
        return None
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo(tz))
    except Exception:
        return None


def good_time(lead: dict) -> tuple[bool, str]:
    """(ok to call now?, 'Tue 10:42 AM their time')"""
    t = local_time(lead)
    if not t:
        return True, ""
    label = t.strftime("%a %I:%M %p").replace(" 0", " ") + " their time"
    ok = t.weekday() < 5 and (9 <= t.hour < 12 or 13 <= t.hour < 17)
    return ok, label


# ---------------------------------------------------------------------------
# Scripts
# ---------------------------------------------------------------------------
def clean_name(lead: dict) -> str:
    """'Delta Drama - www.deltadrama.com' -> 'Delta Drama'"""
    n = (lead.get("name") or "").strip()
    for sep in (" - ", " | ", " – ", " — ", ": "):
        if sep in n:
            head = n.split(sep)[0].strip()
            if len(head) >= 3:
                n = head
    n = re.sub(r"\s*\(?(https?://)?www\.\S+\)?", "", n).strip()
    return n or lead["domain"]


def _ctx(db, lead):
    import outreach as O
    import website as WS
    cat = W.load_categories().get(lead.get("category") or "", {}).get("label") or "business"
    pts = O._issue_points(lead)
    try:
        review = WS.audit_url(db, lead["domain"]) or ""
    except Exception:
        review = ""
    st = O.get_outreach(db, lead["domain"]) or {}
    emailed = st.get("status") not in (None, "new", "draft")
    viewed = bool(db.q("SELECT 1 FROM tasks WHERE domain=? AND kind='viewed'", (lead["domain"],)))
    ads = any(x in (lead.get("marketing") or "") for x in W.ADS_LABELS)
    return cat, pts, review, emailed, viewed, ads


def _say_phone(p) -> str:
    d = re.sub(r"\D", "", p or "")[-10:]
    return f"{d[:3]}, {d[3:6]}, {d[6:]}" if len(d) == 10 else "this number"


def template_script(db: W.DB, cfg, lead: dict) -> dict:
    """A solid script without AI, built from what the bot found on their site."""
    import outreach as O
    s = O.settings(cfg)
    cat, pts, review, emailed, viewed, ads = _ctx(db, lead)
    name = clean_name(lead)
    me, co = s["sender_name"], s["company"]
    site = lead["domain"]
    problems = [p for p, _ in pts[:3]] or ["the homepage could do a better job of turning visitors into calls and bookings."]
    tips = [t for _, t in pts[:3]]
    reason = ("I emailed you a free review of your website." if emailed else f"I reviewed {site}.")
    if viewed:
        reason = "You opened the website review I sent you."
    n = len(problems)
    return {
        "goal": "Book a 15-minute call. Don't sell on this call.",
        "opener": f"Hi, this is {me} with {co}, a Wix Legend Partner. Am I speaking with the owner of {name}?\n"
                  f"→ Thanks. I'll be brief. {reason} I found {n} issue{'s' if n != 1 else ''} that "
                  f"{'are' if n != 1 else 'is'} likely costing you calls. Do you have 30 seconds?",
        "gatekeeper": f"Thanks. Who handles the website for {name}? … Could you let them know {me} from {co} called "
                      f"about {site}? When is the best time to reach them?",
        "problems": problems,
        "value": ("You're paying for ads, so these fixes make every ad dollar go further." if ads else
                  "Each one is a quick fix, and together they usually mean more calls from the same visitors."),
        "questions": [
            "Who looks after the website at the moment?",
            "How do most new customers find you: Google, referrals or social media?",
        ],
        "objections": [
            ["We're happy with the website.", "Good, it's a solid base. These are small fixes, not a new site. "
             "Worth 15 minutes to see them?"],
            ["No budget.", "Understood. I'll send the list so you can fix them yourself. If you want help, fixes start at $149."],
            ["Just email me.", "Of course. What's the best address? I'll send the review and my booking link."],
            ["We have someone.", "Great, feel free to pass the review on. It's free."],
            ["Are you from Wix?", f"No, we're {co}, an independent agency and a Wix Legend Partner. We only work on Wix sites."],
            ["How did you get my number?", f"It's on your website, {site}. Would you like me to take you off my list?"],
        ],
        "close": "Can I take 15 minutes this week to walk you through the fixes? Is Wednesday or Thursday better?",
        "voicemail": f"Hi, this is {me} with {co}, a Wix Legend Partner. I reviewed {site} and found {n} quick "
                     f"fix{'es' if n != 1 else ''} that could bring you more calls."
                     f"{' The review is in your email.' if review or emailed else ''} Call me back on "
                     f"{_say_phone(s.get('phone'))}. Thank you.",
        "tips": tips,
    }


def is_free_site(lead: dict) -> bool:
    return bool(lead.get("free_domain")) or "wixsite.com" in (lead.get("final_url") or lead.get("website") or "")


def free_site_script(db: W.DB, cfg, lead: dict) -> dict:
    """The site lives on a free wixsite.com address: maybe the plan lapsed, maybe they never upgraded.
    Ask first, then offer the right thing: a Wix upgrade done for them, or a cheaper move to WordPress."""
    import outreach as O
    s = O.settings(cfg)
    name, me, co = clean_name(lead), s["sender_name"], s["company"]
    move = s.get("wp_move_offer") or ("we move the whole site to WordPress on fast hosting with your own .com, "
                                      "usually for less than a year of Wix")
    return {
        "goal": "Find out if the business is still open and what they plan for the website, then book a "
                "15-minute call to go through the best option.",
        "opener": f"Hi, this is {me} with {co}, a Wix Legend Partner. Is this {name}?\n"
                  "→ I'm calling because your website is showing on a free Wix address, without your own domain. "
                  "Is the business still operating?",
        "gatekeeper": f"No problem. Who looks after the website for {name}? I noticed it's on a free Wix address "
                      "and wanted to check if they're planning to get it back on their own domain.",
        "problems": [
            "The site shows a long wix address and Wix ads, so it looks unofficial to new customers.",
            "Without your own domain, Google rarely shows the site, so people searching for you can't find it.",
            "If the plan lapsed, emails or bookings on the old domain may have stopped working too.",
        ],
        "value": "Getting it back on your own .com is quick, and customers trust a proper web address much more.",
        "questions": [
            "Is the business still open? (If closed: thank them, mark Business closed.)",
            "Did you have a paid Wix plan before, or has it always been free?",
            "Are you planning to reopen or upgrade the Wix plan, or is the cost the problem?",
            "Do you still own your domain name, or did it lapse too?",
        ],
        "objections": [
            ["We closed the business.", "Sorry to hear that, and thanks for telling me. All the best. (Mark Business closed.)"],
            ["We're reopening soon.", "Great news. When you're ready, we can get the site live again on your own "
             "domain within a few days. Shall I check back with you in a few weeks?"],
            ["Wix is too expensive.", f"That's exactly why I called. Instead of paying Wix every month, {move}. "
             "Want me to send you the numbers?"],
            ["We'll upgrade Wix ourselves.", "Perfect. If you'd like, we can do the upgrade and reconnect your domain "
             "for you, plus fix the few things I found, so it all works on day one."],
            ["We don't need a website.", "Understood. Most people search on Google before they call, so a simple "
             "site with your own domain usually pays for itself. Can I send you a quick example?"],
            ["Are you from Wix?", f"No, we're {co}, an independent agency and a Wix Legend Partner."],
            ["How much?", "It depends on the size of the site. Let's do a free 15-minute call and I'll give you a fixed "
             "price for both options: staying on Wix or moving to WordPress."],
        ],
        "close": "There are two options: we upgrade it on Wix for you, or move it to WordPress with lower-cost hosting. "
                 "Can I take 15 minutes this week to show you both with prices?",
        "voicemail": f"Hi, this is {me} with {co}, a Wix Legend Partner. The {name} website is showing on a free Wix "
                     "address. If you'd like it back on your own domain, or a lower-cost option, call me back on "
                     f"{_say_phone(s.get('phone'))}. Thank you.",
        "tips": ["Ask, don't assume: some free sites are open businesses that never upgraded.",
                 "If they want to stay on Wix, offer to do the upgrade and domain reconnection for them.",
                 "If cost is the problem, lead with the WordPress move and hosting."],
    }


def ai_script(db: W.DB, cfg, lead: dict) -> dict:
    import ai
    import audit as A
    import outreach as O
    s = O.settings(cfg)
    cat, pts, review, emailed, viewed, ads = _ctx(db, lead)
    plan = ai.get_plan(db, lead["domain"]) or {}
    base = template_script(db, cfg, lead)
    prompt = f"""You coach {s['sender_name']} from {s['company']} (Wix Legend Partner, about 2,000 websites built in
8 years, fixed quotes, sites from $350) who is about to phone a small business in North America himself.
He is polite, calm and short. He introduces himself as "{s['sender_name']} with {s['company']}, a Wix Legend
Partner" and NEVER says or implies he is calling from Wix. Every line is short, professional and to the point. Wix owners are not
technical: talk only about what their customers see and do (call and booking buttons, the phone view, first
impression, a missing or broken domain), never scores, SEO terms or code. The goal of the call is ONLY to book a free 15-minute call ({s['calendly']}) or get
permission to email the calendar link. Never pressure. If they ask not to be called, apologise and stop.

Business facts:
{ai._lead_facts(lead, A.get(db, lead['domain']))}
Already emailed them: {"yes" if emailed else "no"}. Opened their free website review: {"yes" if viewed else "no"}.
Earlier plan notes: {json.dumps({k: plan.get(k) for k in ('angle', 'talking_points', 'objections') if plan.get(k)})}

Write JSON with keys:
"goal": one sentence,
"opener": what to say in the first 15 seconds, with his name and company, why he is calling (specific to them), ends with a permission question,
"gatekeeper": what to say if a staff member answers,
"problems": 2-3 strings, the most convincing problems found, in plain spoken English, specific to this business,
"value": 1-2 sentences why fixing them matters to THIS business (customers, bookings, ad money),
"questions": 3 short discovery questions,
"objections": list of [objection, answer] pairs, 5 of them, likely for this type of business,
"close": how to ask for the 15-minute call,
"voicemail": a 20-second voicemail,
"tips": 2-3 short tips for this specific call.
Plain spoken English. No jargon. Do not invent facts."""
    data = ai.ask(cfg, prompt)
    if not isinstance(data, dict) or not data.get("opener"):
        raise RuntimeError("Gemini's answer was missing the script.")
    for k, v in base.items():
        data.setdefault(k, v)
    return data


def _adapt(x, lead):
    if isinstance(x, str):
        return W.for_platform(x, lead)
    if isinstance(x, list):
        return [_adapt(i, lead) for i in x]
    if isinstance(x, dict):
        return {k: _adapt(v, lead) for k, v in x.items()}
    return x


def get_script(db: W.DB, cfg, lead: dict, refresh: bool = False, use_ai: bool = True) -> tuple[dict, str]:
    data, src = _get_script(db, cfg, lead, refresh, use_ai)
    return _adapt(data, lead), src


def _get_script(db: W.DB, cfg, lead: dict, refresh: bool = False, use_ai: bool = True) -> tuple[dict, str]:
    """(script, 'ai'|'template'). Saved, so each lead's script is written once."""
    import ai
    init(db)
    if not refresh:
        r = db.q("SELECT data, source FROM call_scripts WHERE domain=?", (lead["domain"],))
        if r and r[0][1] != "template" and not (is_free_site(lead) and r[0][1] != "free_site"):
            return json.loads(r[0][0]), r[0][1]
    src = "template2"
    data = None
    if is_free_site(lead):
        data = free_site_script(db, cfg, lead)
        src = "free_site"
    elif use_ai and ai.enabled(cfg):
        try:
            data, src = ai_script(db, cfg, lead), "ai"
        except Exception as e:
            W.log(f"  Gemini script failed ({e}); using the template.")
    if data is None:
        data = template_script(db, cfg, lead)
    db.x("INSERT OR REPLACE INTO call_scripts VALUES (?,?,?,?)", (lead["domain"], json.dumps(data), src, W.now()))
    return data, src


def script_text(sc: dict) -> list[tuple[str, str]]:
    """[(heading, text)] in call order, for display."""
    out = [("Goal", sc.get("goal", "")), ("1. Opener", sc.get("opener", "")),
           ("If staff answers", sc.get("gatekeeper", "")),
           ("2. Why I'm calling (what I found)", "\n".join("• " + p for p in sc.get("problems", []))),
           ("3. Why it matters", sc.get("value", "")),
           ("4. Ask", "\n".join("• " + q for q in sc.get("questions", []))),
           ("5. Close", sc.get("close", ""))]
    objs = sc.get("objections") or []
    lines = []
    for o in objs:
        if isinstance(o, (list, tuple)) and len(o) >= 2:
            lines.append(f"“{o[0]}”\n   → {o[1]}")
        elif isinstance(o, dict):
            lines.append(f"“{o.get('objection', '')}”\n   → {o.get('answer', '')}")
        else:
            lines.append(str(o))
    out.append(("If they say…", "\n".join(lines)))
    out.append(("Voicemail (20 seconds)", sc.get("voicemail", "")))
    if sc.get("tips"):
        out.append(("Tips", "\n".join("• " + t for t in sc["tips"])))
    return [(h, t) for h, t in out if t]


# ---------------------------------------------------------------------------
# Call list and logging
# ---------------------------------------------------------------------------
def history(db: W.DB, domain: str) -> list[dict]:
    init(db)
    rows = db.q("SELECT id, phone, outcome, notes, called_at, callback_on FROM calls WHERE domain=? "
                "ORDER BY id DESC", (domain,))
    return [dict(zip(("id", "phone", "outcome", "notes", "called_at", "callback_on"), r)) for r in rows]


def call_list(db: W.DB, limit: int = 300) -> list[dict]:
    """Who to ring, best first, with the reason."""
    import outreach as O
    init(db)
    today = dt.date.today().isoformat()
    last = {}
    for dom, outcome, at, cb, n in db.q(
            "SELECT domain, outcome, MAX(called_at), callback_on, COUNT(*) FROM calls GROUP BY domain"):
        last[dom] = (outcome, at or "", cb, n)
    viewed = {r[0] for r in db.q("SELECT domain FROM tasks WHERE kind='viewed'")}
    out = []
    for lead in db.lead_records():
        nums = phones(lead)
        if not nums or lead.get("no_solicit"):
            continue
        st = (O.get_outreach(db, lead["domain"]) or {}).get("status") or "new"
        if st in ("do_not_contact", "unsubscribed", "won", "lost", "call_booked", "proposal_sent"):
            continue
        prio, why = 0, ""
        if lead["domain"] in last:
            outcome, at, cb, n = last[lead["domain"]]
            if outcome in ("not_interested", "wrong_number", "do_not_call", "booked", "closed"):
                continue
            if outcome == "call_back":
                if cb and cb > today:
                    continue
                prio, why = 100, f"Asked you to call back ({cb or 'today'})"
            elif outcome == "interested":
                prio, why = 90, "Was interested: check they booked"
            else:
                days = RETRY.get(outcome, 2)
                if n >= MAX_TRIES or (at and at[:10] > (dt.date.today() - dt.timedelta(days=days)).isoformat()):
                    continue
                prio, why = 40, f"Try again ({OUTCOME_LABELS.get(outcome, outcome).lower()}, {n} call{'s' if n > 1 else ''})"
        else:
            if lead["domain"] in viewed:
                prio, why = 95, "🔥 Opened their free review"
            elif st == "replied":
                prio, why = 85, "Replied to your email"
            elif st in ("emailed", "no_reply"):
                prio, why = 60 + (10 if lead["level"] == "super" else 0), "Emailed, no reply yet"
            elif lead["level"] == "super":
                prio, why = 50, "Super lead"
            elif lead["level"] == "hot":
                prio, why = 30, "Hot lead"
            else:
                continue
        if is_free_site(lead) and lead["domain"] not in last:
            why = "Free Wix address: open? upgrade or move?"
        ok, when = good_time(lead)
        out.append({"domain": lead["domain"], "name": clean_name(lead), "phone": nums[0],
                    "level": lead["level"], "why": why, "prio": prio + (5 if ok else 0), "when": when,
                    "ok_now": ok, "region": lead.get("region") or ""})
    info = email_info(db)
    for r in out:
        r["emails"] = info.get(r["domain"], "Not emailed")
    out.sort(key=lambda r: -r["prio"])
    return out[:limit]


def email_info(db) -> dict:
    """Per lead, in a few words: how many of the emails went out, what's next, and what they did."""
    sent, queued = {}, {}
    for d, st, n in db.q("SELECT domain, status, COUNT(*) FROM messages WHERE status IN ('sent','approved') "
                         "GROUP BY domain, status"):
        (sent if st == "sent" else queued)[d] = n
    status = dict(db.q("SELECT domain, status FROM outreach"))
    opened = {d for (d,) in db.q("SELECT DISTINCT domain FROM tasks WHERE kind='viewed'")}
    special = {"replied": "replied", "unsubscribed": "unsubscribed", "bounced": "bounced",
               "call_booked": "booked", "later": "said later", "lost": "not interested"}
    out = {}
    for d in set(sent) | set(queued) | set(status):
        n, q = sent.get(d, 0), queued.get(d, 0)
        if not n and not q:
            continue
        parts = [f"{n} of 4 sent" if n else "Queued"]
        if q and n:
            parts.append(f"{q} queued")
        if d in opened:
            parts.append("opened")
        if status.get(d) in special:
            parts.append(special[status[d]])
        out[d] = " · ".join(parts)
    return out


FOLLOWUP = {
    "voicemail": ("Just left you a voicemail",
                  "Hi {greeting},\n\nI just tried to call and left you a quick voicemail. I'm {me} from {co}, "
                  "a Wix Legend Partner. I took a look at {site} and found a few quick fixes that could bring "
                  "you more customers.\n\nIf it's useful, grab a free 15-minute slot here and I'll walk you through "
                  "them: {calendly}\n\nOr call me back on {phone}.\n\n{me}\n{co} · Wix Legend Partner\n{web}"),
    "no_answer": ("Tried to reach you today",
                  "Hi {greeting},\n\nI tried to give you a quick call today about {site}. I found a few simple "
                  "fixes that could help you get more customers from the website.\n\nIf you'd like to see them, "
                  "here's my calendar for a free 15-minute call: {calendly}\n\n{me}\n{co} · Wix Legend Partner\n{web}"),
    "interested": ("Great speaking with you",
                   "Hi {greeting},\n\nThanks for taking my call today. As promised, here's my calendar so you can "
                   "pick a time that suits you for the free 15-minute walkthrough of {site}: {calendly}\n\n"
                   "Speak soon,\n{me}\n{co} · Wix Legend Partner\n{web}"),
    "call_back": ("Thanks, I'll call back as agreed",
                  "Hi {greeting},\n\nThanks for picking up today. I'll call back as we agreed. If it's easier, you "
                  "can also pick a time here: {calendly}\n\n{me}\n{co} · Wix Legend Partner\n{web}"),
    "gatekeeper": ("For the owner of {name}",
                   "Hi {greeting},\n\nI called earlier and spoke with your team. I'm {me} from {co}, a Wix Legend "
                   "Partner. I found a few quick fixes on {site} that could bring you more customers.\n\nIf you'd "
                   "like a free 15-minute walkthrough, here's my calendar: {calendly}\n\n{me}\n{co} · Wix Legend "
                   "Partner\n{web}"),
}


def followup_draft(db: W.DB, cfg, lead: dict, outcome: str) -> int | None:
    import outreach as O
    if outcome not in FOLLOWUP:
        return None
    s = O.settings(cfg)
    import ai
    if ai.enabled(cfg):
        notes = ((O.get_outreach(db, lead["domain"]) or {}).get("notes") or "")
        try:
            e = ai.followup_email(db, cfg, lead, notes, f"right after a phone call; outcome: "
                                  f"{OUTCOME_LABELS.get(outcome, outcome)}. Follow up on that call.", 0)
            return O.make_draft(db, cfg, lead, 0, subject=e["subject"] or FOLLOWUP[outcome][0].format(
                name=clean_name(lead)), body=e["body"])
        except Exception as ex:
            W.log(f"  Gemini follow-up failed ({ex}); using the template.")
    subj, body = FOLLOWUP[outcome]
    v = {"me": s["sender_name"], "co": s["company"], "site": lead["domain"], "calendly": s["calendly"],
         "phone": s.get("phone") or "",
         "web": s.get("website", ""), "name": clean_name(lead), "greeting": "{greeting}"}
    return O.make_draft(db, cfg, lead, 0, subject=subj.format(**v), body=body.format(**v))


def log_call(db: W.DB, cfg, lead: dict, phone: str, outcome: str, notes: str = "",
             callback_on: str | None = None, draft_email: bool = True, by: str = "") -> dict:
    """Save the call and move the lead along. Returns what happened."""
    import outreach as O
    init(db)
    dom = lead["domain"]
    db.x("INSERT INTO calls (domain, phone, outcome, notes, called_at, callback_on, by_name) VALUES (?,?,?,?,?,?,?)",
         (dom, phone, outcome, notes.strip(), W.now(), callback_on, by or None))
    done = []
    st = (O.get_outreach(db, dom) or {}).get("status") or "new"
    note = f"[Call{' by ' + by if by else ''} {dt.date.today().isoformat()}] {OUTCOME_LABELS.get(outcome, outcome)}" + (f": {notes.strip()}" if notes.strip() else "")
    old = (O.get_outreach(db, dom) or {}).get("notes") or ""
    fields = {"notes": (old + "\n" + note).strip()}
    if outcome == "booked":
        O.set_status(db, dom, "call_booked", **fields)
        done.append("Moved to Call booked")
    elif outcome == "interested":
        O.set_status(db, dom, "replied", **fields)
        done.append("Moved to Replied")
    elif outcome == "not_interested":
        O.set_status(db, dom, "lost", **fields)
        done.append("Moved to Lost; no more emails")
    elif outcome == "closed":
        O.set_status(db, dom, "lost", **fields)
        db.x("UPDATE messages SET status='cancelled', error='business closed' "
             "WHERE domain=? AND status IN ('draft','approved','failed')", (dom,))
        done.append("Marked closed: no more calls or emails")
    elif outcome == "do_not_call":
        O.set_status(db, dom, "do_not_contact", **fields)
        done.append("Marked Do not contact (no calls or emails)")
    elif outcome == "call_back":
        O.set_status(db, dom, st if st not in ("new",) else "replied", **fields)
        if callback_on:
            db.x("INSERT OR REPLACE INTO tasks (domain, kind, due, done) VALUES (?,?,?,0)",
                 (dom, "call_back", callback_on))
            done.append(f"Reminder set for {callback_on}")
    else:
        O.set_status(db, dom, st, **fields)
    if outcome in ("not_interested", "do_not_call", "booked", "wrong_number"):
        # stop pending follow-ups
        db.x("UPDATE messages SET status='cancelled', error='stopped after phone call' "
             "WHERE domain=? AND status IN ('draft','approved') AND step BETWEEN 2 AND 4", (dom,))
    if draft_email and outcome in FOLLOWUP:
        try:
            if followup_draft(db, cfg, lead, outcome):
                done.append("Follow-up email drafted (Outreach → To approve)")
        except Exception as e:
            W.log(f"  Could not draft follow-up: {e}")
    return {"done": done}


def stats_today(db: W.DB) -> dict:
    init(db)
    today = dt.date.today().isoformat()
    rows = db.q("SELECT outcome, COUNT(*) FROM calls WHERE substr(called_at,1,10)=? GROUP BY outcome", (today,))
    d = dict(rows)
    return {"calls": sum(d.values()), "talked": sum(v for k, v in d.items() if k in
            ("call_back", "interested", "booked", "not_interested", "gatekeeper", "do_not_call")),
            "booked": d.get("booked", 0) + d.get("interested", 0)}
