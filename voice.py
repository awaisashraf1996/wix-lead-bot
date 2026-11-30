"""Ava, the phone assistant (inbound calls only).

Your Twilio number -> nadevelopers.com (NA Lead Bot Bridge plugin) -> Gemini.
This module: connects your Twilio number to the website, sends Ava her settings,
and brings every call she takes into the app (Dashboard to-do + lead notes).
"""
from __future__ import annotations

import datetime as dt
import re

import requests

import security as S
import wixbot as W

TW = "https://api.twilio.com/2010-04-01/Accounts/{sid}"
VOICES = {"Joanna (US, female)": "Polly.Joanna-Neural", "Matthew (US, male)": "Polly.Matthew-Neural",
          "Ruth (US, female)": "Polly.Ruth-Neural", "Stephen (US, male)": "Polly.Stephen-Neural"}
DEFAULT_PRICES = ("Quick Fix Pack $149: fixes the problems found on their site (Google title and description, "
                  "booking or call button, footer year, mobile fixes) within 48 hours. Starter redesign $350 for "
                  "3-5 pages. Growth redesign $600 for 5-10 pages. Online store +30%. Care plan $49 a month for "
                  "monthly edits, fixes and checks. Free 15-minute call to look at their site together.")
DEFAULTS = {"enabled": False, "sid": "", "number_sid": "", "number": "", "voice": "Polly.Joanna-Neural",
            "prices": DEFAULT_PRICES}


def settings(cfg) -> dict:
    s = dict(DEFAULTS)
    s.update(cfg.get("voice", {}) or {})
    return s


def _auth(cfg):
    s = settings(cfg)
    tok = S.get_secret(cfg, "twilio_token")
    if not s["sid"] or not tok:
        raise RuntimeError("Add your Twilio Account SID and Auth Token first.")
    return s["sid"], tok


def numbers(cfg) -> list[dict]:
    """Phone numbers in your Twilio account."""
    sid, tok = _auth(cfg)
    r = requests.get(TW.format(sid=sid) + "/IncomingPhoneNumbers.json", auth=(sid, tok), timeout=20)
    if r.status_code == 401:
        raise RuntimeError("Twilio didn't accept the Account SID / Auth Token.")
    r.raise_for_status()
    return [{"sid": n["sid"], "number": n["phone_number"], "name": n.get("friendly_name") or n["phone_number"],
             "voice_url": n.get("voice_url") or ""} for n in r.json().get("incoming_phone_numbers", [])]


def connect(db, cfg) -> dict:
    """Send Ava her settings and point your Twilio number at the website."""
    import outreach as O
    import website as WS
    s = settings(cfg)
    if not WS.enabled(cfg):
        raise RuntimeError("Connect your website first (Settings > Website).")
    sid, tok = _auth(cfg)
    gem = S.get_secret(cfg, "gemini_key")
    if not gem:
        raise RuntimeError("Ava needs your Gemini key (Settings > AI & audit).")
    o = O.settings(cfg)
    ai_cfg = cfg.get("ai", {}) or {}
    res = WS._call(cfg, "POST", "/portal/voice-config", {
        "enabled": bool(s["enabled"]), "gemini_key": gem, "gemini_base": ai_cfg.get("base") or "",
        "gemini_model": ai_cfg.get("model") or "", "twilio_token": tok, "twilio_sid": sid, "voice": s["voice"],
        "company": o.get("company") or "NA Developers", "owner_name": (o.get("sender_name") or "Awais").split()[0],
        "owner_email": o.get("email") or "", "calendly": o.get("calendly") or "",
        "website": o.get("website") or "", "prices": s["prices"]})
    if not s["number_sid"]:
        raise RuntimeError("Pick your Twilio phone number.")
    r = requests.post(TW.format(sid=sid) + f"/IncomingPhoneNumbers/{s['number_sid']}.json", auth=(sid, tok), timeout=20,
                      data={"VoiceUrl": res["webhook"], "VoiceMethod": "POST",
                            "StatusCallback": res["status"], "StatusCallbackMethod": "POST"})
    if r.status_code >= 300:
        raise RuntimeError(f"Twilio refused the number update: {r.text[:200]}")
    return {"webhook": res["webhook"], "number": s["number"]}


def pull_calls(db, cfg) -> list[dict]:
    """New calls Ava took -> Dashboard to-do and lead notes. Returns the new calls."""
    import outreach as O
    import website as WS
    O.init(db)
    since = int(db.get_kv("voice_call_id", "0") or 0)
    res = WS._call(cfg, "GET", "/portal/calls-in", params={"since": since}) or {}
    out = []
    for c in res.get("calls") or []:
        d = c.get("data") or {}
        f = d.get("fields") or {}
        dom = c.get("domain") or ""
        num = re.sub(r"\D", "", c.get("from_num") or "")
        key = dom or f"tel:+{num}"
        who = f.get("name") or d.get("lead_name") or c.get("from_num")
        line = (f"[Ava, {(c.get('created_at') or '')[:16]}] {who} called ({c.get('from_num')}). "
                f"Needs: {f.get('need') or '-'}. Outcome: {d.get('outcome')}"
                + (" (booking link emailed)" if d.get("link_sent") else "")
                + (f". Call back: {f['callback_time']}" if f.get("callback_time") else "")
                + (f". Email: {f['email']}" if f.get("email") else ""))
        if dom:
            st = O.get_outreach(db, dom) or {}
            new_status = st.get("status") or "new"
            if new_status in ("new", "draft", "emailed", "no_reply"):
                new_status = "replied"
            O.set_status(db, dom, new_status, notes=((st.get("notes") or "") + "\n" + line).strip())
        db.x("INSERT OR REPLACE INTO tasks (domain, kind, due, done) VALUES (?,?,?,0)",
             (key, "inbound", dt.date.today().isoformat()))
        db.set_kv(f"ava_call:{key}", line + "\n\n" + (d.get("transcript") or ""))
        out.append({"who": who, "key": key, "line": line})
        since = max(since, int(c["id"]))
    db.set_kv("voice_call_id", str(since))
    return out
