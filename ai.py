"""Gemini (Google AI Studio API key, free tier is enough for text):
- an approach plan + custom first email for each business
- sorting replies and drafting an answer
Also: a ready-to-paste mockup prompt for the Gemini app (no API needed).
Nothing here sends anything; drafts still wait for your approval.
"""
from __future__ import annotations

import json
import re
import time

import requests

import wixbot as W

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MODELS = ["gemini-flash-latest", "gemini-2.5-flash", "gemini-2.0-flash"]
GEMINI_APP = "https://gemini.google.com/app"
SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_plans (domain TEXT PRIMARY KEY, data TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT, domain TEXT, from_addr TEXT, subject TEXT,
    snippet TEXT, kind TEXT, received_at TEXT, handled INTEGER DEFAULT 0,
    UNIQUE(domain, subject, snippet)
);
"""
REPLY_KINDS = {"interested": "Interested", "question": "Question / price", "later": "Not now",
               "no": "Not interested", "unsubscribe": "Unsubscribe", "other": "Other",
               "inquiry": "Website inquiry", "spam": "Spam"}
_last_call = [0.0]


def init(db: W.DB) -> None:
    with db.lock:
        db.conn.executescript(SCHEMA)
        db.conn.commit()


def _key(cfg) -> str:
    import security
    return security.get_secret(cfg, "gemini_key")


def enabled(cfg) -> bool:
    return bool(_key(cfg))


def ask(cfg, prompt: str, want_json: bool = True, temperature: float = 0.6) -> dict | str:
    """Call Gemini. Paces itself (free tier allows ~10 requests a minute)."""
    key = _key(cfg)
    if not key:
        raise RuntimeError("Add your Gemini API key in Settings > AI & audit first.")
    wait = 6.5 - (time.time() - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature}}
    if want_json:
        body["generationConfig"]["responseMimeType"] = "application/json"
    model = (cfg.get("ai", {}) or {}).get("model") or ""
    names = list(dict.fromkeys(([model] if model else []) + MODELS))
    last = ""
    errs = []
    for base in _endpoints(key):
        tried = list(names)
        found = _discover(base, key)          # models this key can really use
        tried += [m for m in found if m not in tried]
        for m in tried:
            res, last, gone = _try(base, m, key, body, want_json, last)
            if res is None and last and not last.startswith("model "):
                errs.append(("Google AI Studio: " if base == GL else "Google Cloud: ") + last)
            if res is not None:
                if (cfg.get("ai", {}) or {}).get("model") != m or (cfg.get("ai", {}) or {}).get("base") != base:
                    cfg.set("ai", {"model": m, "base": base})   # remember what works
                    try:
                        cfg.save()
                    except Exception:
                        pass
                return res
            if not gone:
                break                          # a real error, not a missing model
    why = "\n".join(dict.fromkeys(errs)) or last
    raise RuntimeError(f"Gemini didn't answer.\n{why}\n\nMake a free key at aistudio.google.com/apikey "
                       "(Create API key > new project).")


GL = "https://generativelanguage.googleapis.com/v1beta"
VERTEX = "https://aiplatform.googleapis.com/v1/publishers/google"   # Google Cloud "express" keys


def _endpoints(key: str) -> list[str]:
    # AI Studio keys start with AIza; Google Cloud keys (AQ.) may only work on Vertex.
    return [GL, VERTEX]


def _discover(base: str, key: str) -> list[str]:
    if base != GL:
        return ["gemini-2.5-flash", "gemini-2.0-flash-001", "gemini-2.5-flash-lite"]
    try:
        r = requests.get(GL + "/models", params={"pageSize": 200}, headers={"x-goog-api-key": key}, timeout=20)
        if r.status_code != 200:
            return []
        out = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
               if "generateContent" in m.get("supportedGenerationMethods", [])
               and "flash" in m["name"] and "image" not in m["name"] and "tts" not in m["name"]]
        return sorted(out, key=lambda n: ("lite" in n, "preview" in n or "exp" in n, n), reverse=False)
    except (requests.RequestException, ValueError, KeyError):
        return []


def _try(base, m, key, body, want_json, last):
    """Returns (answer or None, last error, model_missing)."""
    url = f"{base}/models/{m}:generateContent"
    for attempt in range(3):
        _last_call[0] = time.time()
        try:
            r = requests.post(url, headers={"x-goog-api-key": key}, json=body, timeout=90)
        except requests.RequestException as e:
            last = str(e)
            time.sleep(5)
            continue
        if r.status_code == 200:
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError, ValueError):
                return None, "empty answer", True
            if not want_json:
                return text.strip(), last, False
            try:
                return json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()), last, False
            except ValueError:
                last = "answer wasn't valid JSON"
                continue
        try:
            msg = r.json().get("error", {}).get("message", "")
        except ValueError:
            msg = r.text[:200]
        if r.status_code == 404:
            return None, f"model {m} not available", True
        if r.status_code == 402:
            return None, ("Google wants billing turned on for this key's project (HTTP 402). Make a free key at "
                          "aistudio.google.com/apikey instead" + (f": {msg[:120]}" if msg else "")), True
        if r.status_code in (429, 503):
            last = "Gemini is busy or the free limit was reached"
            time.sleep(20 * (attempt + 1))
            continue
        if r.status_code in (400, 401, 403):
            # Wrong address for this kind of key: let the caller try the other one.
            if any(w in msg.lower() for w in ("api key", "permission", "not enabled", "unauthenticated",
                                               "credentials", "disabled", "blocked", "not been used")):
                return None, f"Gemini refused the key: {msg}", True
            raise RuntimeError(f"Gemini refused the request: {msg}")
        last = f"HTTP {r.status_code} {msg[:120]}"
    return None, last, True


# ---------------------------------------------------------------------------
# Per-business plan + custom email
# ---------------------------------------------------------------------------
def _phone_words(sc: dict) -> str:
    """Scores turned into what a visitor feels (Gemini must not quote numbers)."""
    perf = (sc or {}).get("performance")
    if perf is None:
        return "not tested"
    if perf < 50:
        return "slow to open on a phone; many visitors give up before it loads"
    if perf < 80:
        return "a little slow on a phone"
    return "opens quickly on a phone"


def _lead_facts(lead: dict, audit_data: dict | None) -> str:
    import audit as A
    import outreach as O
    cat = W.load_categories().get(lead.get("category") or "", {}).get("label", lead.get("category"))
    import calls as C
    plain = [p for p, _ in O._issue_points(lead)]
    tech = [f for f in (A.top_findings(audit_data, 8) or []) if not re.search(r"\d+/100", f)]
    findings = plain + [f for f in tech if f not in plain]
    sc = (audit_data or {}).get("psi", {}).get("scores", {})
    return "\n".join([
        f"Business name: {C.clean_name(lead)}",
        f"Type of business: {cat}",
        ("Their website is built on WordPress (NOT Wix): never mention Wix to them; say we build and look after "
         "WordPress websites. Good WordPress points: out-of-date WordPress or plugins (security), slow pages, "
         "no padlock, hard to update yourself."
         if lead.get("platform") == "wordpress" else "Their website is built on Wix."),
        f"Location: {', '.join(x for x in (lead.get('city'), lead.get('region_name')) if x) or 'USA/Canada'}",
        f"Website: {lead.get('final_url') or lead.get('website')}",
        "Website built with: Wix",
        f"Homepage title: {lead.get('title') or ''}",
        f"Description on site: {(lead.get('meta_desc') or '')[:300]}",
        f"Phone experience: {_phone_words(sc)}",
        f"Marketing found on the site: {lead.get('marketing') or 'none'}"
        + (" (they PAY for ads that send visitors to this website: a weak site wastes that ad money)"
           if any(x in (lead.get('marketing') or '') for x in W.ADS_LABELS) else ""),
        "Problems found (plain-English ones first; the rest are technical notes to translate or skip):\n- "
        + "\n- ".join(findings or ["nothing major"]),
    ])


def make_plan(db: W.DB, cfg, lead: dict, audit_data: dict | None = None) -> dict:
    """Ask Gemini for an approach plan + first email. Saves and returns it."""
    import outreach as O
    init(db)
    s = O.settings(cfg)
    prompt = f"""You help {s['sender_name']} from {s['company']}, a Wix Legend Partner web design studio,
win local businesses in the USA and Canada as website redesign clients. He only takes meetings
booked through {s['calendly']}. Prices: 3-5 pages $350, 5-10 pages $600, online store +30%.
Proof you may use (true): Wix Legend Partner, about 2,000 websites built over 8 years, 24/7 support,
fixed written quote before work starts, free support after launch. Portfolio: {s.get('portfolio_url', '')}

Business facts:
{_lead_facts(lead, audit_data)}

HOW {s['sender_name'].upper()} WRITES (copy this voice exactly): short, plain, friendly sentences, simple everyday words, like a
real person typing a quick note, not a marketer. Example of his own email:
"I just spoke to your staff regarding the website and she said it is with the doctor. This is regarding your
website, which seems quite old and has a few problems I can see. I have made the report already. If you are
free anytime soon, just call us back or book a meeting directly. Thank you"
No buzzwords ("elevate", "streamline", "boost your online presence"), no exclamation marks, no long lists.

HOW TO TALK ABOUT THE WEBSITE (very important):
Wix owners chose Wix because they are NOT technical. Talk only about what a customer SEES and DOES on
the site, in everyday words. Focus on design and getting more calls and bookings:
- buttons and calls to action: is there a clear "Call now" / "Book now" / "Get a quote" button near the top?
- the phone experience: text too small, things cut off, hard to tap, slow to open on a phone
- online booking: can customers book or request a quote without calling?
- first impression: dated look, old footer year, missing photos of their work, unclear headline about what they do and where
- trust: reviews, address, opening hours easy to find
- broken or missing domain: free wixsite.com address, domain not connected, links or pages that don't work
Translate technical findings into what the owner would notice ("customers searching Google may not find you"),
and leave out anything you can't say that way. NEVER mention: scores or numbers out of 100, PageSpeed, SEO terms
(meta, title tags, H1, alt text, schema, indexing, keywords), LCP/CLS, pixels, analytics, DNS, code, plugins.

Write JSON with these keys:
"angle": one sentence, the single strongest reason THIS business should care (more calls, bookings, trust),
"package": which package fits and why (one sentence),
"talking_points": 3-5 short bullet strings for the sales call, in the same plain, design-focused language,
"objections": 2-3 likely objections with a one-line answer each, as strings,
"followup_ideas": 3 strings, one fresh design-focused idea for each follow-up email (day 3, 7, 14),
"subject": always exactly "Regarding Your Website on Wix - <business name>",
"email": the cold email body. Rules: 50-90 words, plain text, NO bullet points and NO lists. Open with
"I was looking at your website and noticed one thing that's probably costing you customers — " then name
ONLY the single most visible problem in one plain sentence (what a customer experiences, e.g. "on a phone
there's no button to call or book you"). Do NOT list the other problems — instead say there are a couple of
other quick wins too and you have put them in a short, free review for them (this creates curiosity so they
reply). One short line of proof (Wix Legend Partner, about 2,000 websites). No prices.
End with: "If you are free anytime soon, just call me back on {s.get('phone', '')} or book a meeting directly
here: {s['calendly']}". Start with "Hi {{greeting}}," and end with:
Thank you,
{s['sender_name']}
{s['company']} · Wix Legend Partner
{s['website']}
Do not add an unsubscribe line or address (added automatically). Do not invent facts."""
    data = ask(cfg, prompt)
    if not isinstance(data, dict) or not data.get("email"):
        raise RuntimeError("Gemini's answer was missing the email.")
    db.x("INSERT OR REPLACE INTO ai_plans VALUES (?,?,?)",
         (lead["domain"], json.dumps(data), W.now()))
    return data


def get_plan(db: W.DB, domain: str) -> dict | None:
    init(db)
    r = db.q("SELECT data FROM ai_plans WHERE domain=?", (domain,))
    return json.loads(r[0][0]) if r else None


# ---------------------------------------------------------------------------
# Replies
# ---------------------------------------------------------------------------
KEYWORDS = [("unsubscribe", r"\bunsubscribe\b|\bremove me\b|\bstop (emailing|contacting)\b|\btake me off\b"),
            ("no", r"\bnot interested\b|\bno thanks?\b|\bwe'?re (good|all set)\b|\bhappy with\b"),
            ("later", r"\bnot (right )?now\b|\bmaybe later\b|\bnext (month|year|quarter)\b|\bbusy\b"),
            ("question", r"\bhow much\b|\bprice\b|\bcost\b|\bquote\b|\?"),
            ("interested", r"\binterested\b|\bsounds good\b|\blet'?s (talk|chat)\b|\bsure\b|\byes\b|\bcall me\b")]


def classify(cfg, text: str) -> str:
    """Sort a reply. Uses Gemini if set up, otherwise keywords."""
    if enabled(cfg):
        try:
            out = ask(cfg, "Classify this reply to a cold sales email from a web designer. Answer JSON "
                      '{"kind": one of "interested","question","later","no","unsubscribe","other"}.\n\n'
                      f"Reply:\n{text[:2500]}", temperature=0)
            if isinstance(out, dict) and out.get("kind") in REPLY_KINDS:
                return out["kind"]
        except RuntimeError:
            pass
    for kind, pat in KEYWORDS:
        if re.search(pat, text, re.I):
            return kind
    return "other"


def draft_reply(cfg, lead: dict, reply_text: str, kind: str) -> str:
    import outreach as O
    s = O.settings(cfg)
    if not enabled(cfg):
        base = {"interested": "Great to hear! The easiest next step is a free 15-minute call where I "
                              f"walk you through what I found and what I'd change. Pick any time here: {s['calendly']}",
                "question": "Happy to answer. Our Wix redesigns start at $350 for 3-5 pages and $600 for "
                            "5-10 pages. The quickest way to get an exact quote is a free 15-minute call: "
                            f"{s['calendly']}",
                "later": "No problem at all. I'll check back in a couple of months. If anything changes "
                         f"sooner, you can book a quick call any time: {s['calendly']}"}
        return f"Hi,\n\n{base.get(kind, 'Thanks for getting back to me.')}\n\n{s['sender_name']}\n{s['company']}"
    return ask(cfg, f"""Write a short, warm reply (under 90 words, plain text) from {s['sender_name']} at
{s['company']} (Wix Legend Partner web design studio) to this reply from a business owner.
Reply type: {REPLY_KINDS.get(kind, kind)}. Prices if asked: 3-5 pages $350, 5-10 pages $600,
online store +30%. Always steer to a free 15-minute call at {s['calendly']}. If they said not now,
be gracious and say you'll check back later. Never push. Sign as {s['sender_name']}, {s['company']}.

Business: {lead.get('name') or lead.get('domain')}
Their reply:
{reply_text[:2500]}""", want_json=False)


# ---------------------------------------------------------------------------
# Mockup prompt for the Gemini app (paste it yourself, no API)
# ---------------------------------------------------------------------------
def mockup_prompt(lead: dict, audit_data: dict | None = None, plan: dict | None = None) -> str:
    import audit as A
    c = W.load_categories().get(lead.get("category") or "", {})
    cat = (c.get("short") or c.get("label") or (lead.get("category") or "local business").replace("_", " ")).split(" (")[0]
    name = lead.get("name") or lead.get("site_name") or lead.get("domain")
    city = ", ".join(x for x in (W.city_from_address(lead.get("city") or ""), lead.get("region_name")) if x)
    fixes = A.top_findings(audit_data, 6)
    phone = (lead.get("phones") or lead.get("listed_phone") or "").split(";")[0].strip()
    lines = [
        f"Create a modern, high-converting homepage mockup for \"{name}\" (category: {cat.lower()})"
        f"{(', located in ' + city) if city else ''}. Current website: {lead.get('final_url') or lead.get('website')}",
        "",
        "Show it as a realistic desktop website screenshot (16:10), plus a small phone version beside it.",
        "",
        "Layout, top to bottom:",
        f"1. Clean header with the business name \"{name}\", simple menu (Home, Services, About, Reviews, Contact) "
        f"and a bold \"Book now\" button{(' and the phone number ' + phone) if phone else ''}.",
        f"2. Hero section: large real-looking photo that fits this kind of business ({cat.lower()}), a clear headline saying what they do "
        f"and where{(' (' + city + ')') if city else ''}, a one-line benefit, and two buttons: \"Book an appointment\" "
        "and \"Call now\".",
        "3. Trust bar: Google star rating, years in business, a few short badges.",
        "4. Services: 3-6 cards with icons and one line each.",
        "5. Reviews: 3 customer testimonial cards with stars.",
        "6. About / team section with a friendly photo.",
        "7. Location: map, hours, address, phone, and a short contact form.",
        "8. Footer with social icons and the current year.",
        "",
        "Style: professional, warm and trustworthy; generous white space; modern sans-serif font; "
        "consistent brand colours that suit this business; real-looking photos (no cartoons); readable text "
        "with good contrast; clearly designed for mobile too.",
    ]
    if fixes:
        lines += ["", "The new design must visibly fix these problems with the current site:"]
        lines += [f"- {f}" for f in fixes]
    if plan and plan.get("angle"):
        lines += ["", f"Main selling point to make obvious: {plan['angle']}"]
    lines += ["", "Keep all text in English, spelled correctly, and don't invent awards or fake claims."]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Follow-ups written from your notes
# ---------------------------------------------------------------------------
STEP_CONTEXT = {2: "a first follow-up, 3 days after the first email",
                3: "a second follow-up, about a week after the first email",
                4: "a last, friendly follow-up, two weeks after the first email",
                5: "a check-back email, a couple of months after they said 'not now'"}


def followup_email(db, cfg, lead: dict, notes: str, situation: str, step: int = 0) -> dict:
    """{'subject', 'body'}: a follow-up that picks up from what you noted (calls, replies, notes)."""
    import outreach as O
    s = O.settings(cfg)
    sent = db.q("SELECT subject, body FROM messages WHERE domain=? AND status='sent' ORDER BY id DESC LIMIT 1",
                (lead["domain"],))
    last = (f"Subject: {sent[0][0]}\n{(sent[0][1] or '')[:900]}" if sent else "none")
    prompt = f"""You write a short follow-up email for {s['sender_name']} at {s['company']}, a Wix Legend Partner
web design studio, to a small business owner in the USA/Canada.

Situation: {situation or STEP_CONTEXT.get(step, 'a follow-up')}

Business facts:
{_lead_facts(lead, None)}

Our private notes about this lead, newest last (calls, replies, what they told us). Use them to make the email
feel personal and to pick up exactly where things were left; never quote them word for word, never mention
"notes" or a "system", and don't mention a phone call unless the notes say one happened:
{notes.strip() or 'none'}

Last email we sent:
{last}

HOW {s['sender_name'].upper()} WRITES (copy this voice exactly): short, plain, friendly sentences, simple everyday words, like a
real person typing a quick note, not a marketer. Example of his own email:
"I just spoke to your staff regarding the website and she said it is with the doctor. This is regarding your
website, which seems quite old and has a few problems I can see. I have made the report already. If you are
free anytime soon, just call us back or book a meeting directly. Thank you"
No buzzwords ("elevate", "streamline", "boost your online presence"), no exclamation marks, no long lists.

Rules: 40-90 words, plain text, warm, human, to the point. Wix owners are not technical: talk about what their
customers see and do (call/book buttons, the phone view, first impression, a missing or broken domain), never
scores or SEO terms. Don't repeat the last email; add one new useful point or answer what they raised.
One clear call to action: "just call me back on {s.get('phone', '')} or book a meeting here: {s['calendly']}". No prices unless the notes say they
asked. Start with "Hi {{greeting}}," and end with:
{s['sender_name']}
{s['company']} · Wix Legend Partner
{s['website']}

Reply ONLY with JSON: {{"subject": "Regarding Your Website on Wix - <business name>", "body": "the email"}}"""
    out = ask(cfg, prompt, temperature=0.6)
    if not isinstance(out, dict) or not out.get("body"):
        raise RuntimeError("Gemini's answer was missing the email.")
    return {"subject": (out.get("subject") or "").strip(), "body": out["body"].strip()}
