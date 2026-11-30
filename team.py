"""Team: a marketing person works from nadevelopers.com/lead-portal/.

Every few minutes (while the app is open and the website is connected):
- push the shared leads up (no lead sources: no "found via", no "email found on" pages),
- push what happened (emails sent, lead replies, calls) so the portal's History is complete,
- pull what the marketer did (emails written, calls logged, notes) and act on it here:
  emails go out from your mailbox with the normal daily limit, warm-up and tracking.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json

import wixbot as W

DEFAULTS = {"enabled": False, "share": "super_hot", "approve": False}
SHARE = {"super_hot": ("super", "hot"), "all": ("super", "hot", "normal")}
BLOCKED = {"do_not_contact", "unsubscribed", "bounced", "won", "lost"}


def settings(cfg) -> dict:
    s = dict(DEFAULTS)
    s.update(cfg.get("team", {}) or {})
    return s


def enabled(cfg) -> bool:
    import website as WS
    return bool(settings(cfg)["enabled"]) and WS.enabled(cfg)


def _api(cfg, method, path, payload=None, params=None):
    import website as WS
    return WS._call(cfg, method, path, payload=payload, params=params)


# ---------------------------------------------------------------------------
# Leads up
# ---------------------------------------------------------------------------
def _draft_for(db, cfg, lead, s) -> dict:
    """The waiting first email for this lead (without the footer), or the template one."""
    import outreach as O
    footer = O._fill(O.FOOTER, lead, s)
    r = db.q("SELECT subject, body FROM messages WHERE domain=? AND step=1 AND status IN ('draft','approved','failed') "
             "ORDER BY id DESC LIMIT 1", (lead["domain"],))
    if r:
        subj, body = r[0]
        return {"subject": subj, "body": body.replace(footer, "").rstrip()}
    sent = db.q("SELECT MAX(step) FROM messages WHERE domain=? AND status='sent' AND step BETWEEN 1 AND 4",
                (lead["domain"],))[0][0]
    step = min(4, (sent or 0) + 1)       # already emailed: offer the next follow-up
    subj, body = O.templates(cfg)[step]
    return {"subject": O._fill(subj, lead, s), "body": O._fill(body, lead, s)}


def lead_record(db, cfg, lead, why_map, viewed, s) -> dict:
    import calls as C
    import outreach as O
    import website as WS
    st = O.get_outreach(db, lead["domain"]) or {}
    status = st.get("status") or "new"
    emails = [e for e in (lead.get("emails") or "").split(";") if e.strip()]
    emails = [e.strip() for e in emails if not O.is_suppressed(db, e.strip(), lead["domain"])]
    sc = db.q("SELECT data FROM call_scripts WHERE domain=?", (lead["domain"],))
    if C.is_free_site(lead):
        script = C.free_site_script(db, cfg, lead)
    else:
        script = json.loads(sc[0][0]) if sc and not sc[0][0].startswith('{"goal": "Book a free') \
            else C.template_script(db, cfg, lead)
    ok, when = C.good_time(lead)
    try:
        review = WS.audit_url(db, lead["domain"]) or ""
    except Exception:
        review = ""
    cat = W.load_categories().get(lead.get("category") or "", {}).get("label") or (lead.get("category") or "")
    rec = {
        "domain": lead["domain"], "name": C.clean_name(lead), "level": lead["level"],
        "status": O.STATUS_LABELS.get(status, status), "region": lead.get("region") or "",
        "category": cat, "city": lead.get("city") or "",
        "prio": why_map.get(lead["domain"], (0, ""))[0], "why": why_map.get(lead["domain"], (0, ""))[1],
        "phones": [C.pretty(p) for p in C.phones(lead)], "emails": emails,
        "website": lead.get("final_url") or lead.get("website") or ("https://" + lead["domain"]),
        "problems": [p for p, _ in O._issue_points(lead)],
        "ads": ", ".join(x for x in (lead.get("marketing") or "").split(";") if x in W.ADS_LABELS),
        "review": review, "viewed": lead["domain"] in viewed, "script": script,
        "draft": _draft_for(db, cfg, lead, s), "notes": st.get("notes") or "",
        "blocked": status in ("do_not_contact", "unsubscribed") or bool(lead.get("no_solicit")),
    }
    h = hashlib.sha1(json.dumps(rec, sort_keys=True).encode()).hexdigest()[:16]
    rec["local_time"], rec["good_time"] = when, ok
    return rec, h


def shared_leads(db, cfg) -> list[dict]:
    import calls as C
    import outreach as O
    levels = SHARE.get(settings(cfg)["share"], SHARE["super_hot"])
    out = []
    for lead in db.lead_records():
        if lead["level"] not in levels or lead.get("no_solicit"):
            continue
        if not (lead.get("emails") or C.phones(lead)):
            continue
        st = (O.get_outreach(db, lead["domain"]) or {}).get("status") or "new"
        if st in BLOCKED:
            continue
        out.append(lead)
    return out


def push_leads(db, cfg, full: bool = False) -> dict:
    import calls as C
    import outreach as O
    C.init(db)
    s = O.settings(cfg)
    leads = shared_leads(db, cfg)
    why = {r["domain"]: (r["prio"], r["why"]) for r in C.call_list(db, limit=100000)}
    viewed = {r[0] for r in db.q("SELECT domain FROM tasks WHERE kind='viewed'")}
    hashes = json.loads(db.get_kv("portal_hashes", "{}") or "{}")
    if full:
        hashes = {}
    batch, new_hashes, sent = [], {}, 0
    for lead in leads:
        rec, h = lead_record(db, cfg, lead, why, viewed, s)
        new_hashes[lead["domain"]] = h
        if hashes.get(lead["domain"]) != h:
            batch.append(rec)
        if len(batch) >= 80:
            _api(cfg, "POST", "/portal/leads", {"leads": batch})
            sent += len(batch)
            batch = []
    gone = [d for d in hashes if d not in new_hashes]
    if batch or gone:
        _api(cfg, "POST", "/portal/leads", {"leads": batch, "remove": gone})
        sent += len(batch)
    if full:
        _api(cfg, "POST", "/portal/leads", {"leads": [], "replace_all": list(new_hashes)})
    db.set_kv("portal_hashes", json.dumps(new_hashes))
    return {"shared": len(new_hashes), "updated": sent, "removed": len(gone)}


# ---------------------------------------------------------------------------
# Events up
# ---------------------------------------------------------------------------
def push_events(db, cfg) -> int:
    import calls as C
    import outreach as O
    C.init(db)
    O.init(db)
    since = (dt.date.today() - dt.timedelta(days=90)).isoformat()
    ev = []
    last_m = int(db.get_kv("portal_msg_id", "0") or 0)
    camp = dict(db.q("SELECT id, name FROM campaigns"))
    rows = db.q("SELECT id, domain, subject, body, sent_at, campaign_id FROM messages WHERE status='sent' AND id>? "
                "AND sent_at>=? ORDER BY id LIMIT 300", (last_m, since))
    for mid, dom, subj, body, at, cid in rows:
        by = (camp.get(cid) or "")
        by = by[len("Marketer: "):] if by.startswith("Marketer: ") else ""
        ev.append({"ref": f"sent-{mid}", "domain": dom, "kind": "sent", "subject": subj,
                   "body": (body or "")[:700], "at": (at or "").replace("T", " "), "by": by})
        last_m = max(last_m, mid)
    last_r = int(db.get_kv("portal_reply_id", "0") or 0)
    rows = db.q("SELECT id, domain, subject, snippet, kind, received_at FROM replies WHERE id>? "
                "AND kind NOT IN ('spam','inquiry') ORDER BY id LIMIT 300", (last_r,))
    for rid, dom, subj, snip, kind, at in rows:
        ev.append({"ref": f"reply-{rid}", "domain": dom, "kind": "reply", "subject": subj, "snippet": (snip or "")[:500],
                   "reply_kind": kind, "at": (at or W.now()).replace("T", " ")[:19]})
        last_r = max(last_r, rid)
    last_c = int(db.get_kv("portal_call_id", "0") or 0)
    for cid_, dom, outcome, notes, at, by in db.q(
            "SELECT id, domain, outcome, notes, called_at, COALESCE(by_name,'') FROM calls WHERE id>? ORDER BY id LIMIT 300",
            (last_c,)):
        ev.append({"ref": f"call-{cid_}", "domain": dom, "kind": "call", "outcome": outcome, "notes": notes or "",
                   "at": (at or "").replace("T", " "), "by": by or O.settings(cfg)["sender_name"]})
        last_c = max(last_c, cid_)
    if ev:
        for i in range(0, len(ev), 100):
            _api(cfg, "POST", "/portal/events", {"events": ev[i:i + 100]})
        db.set_kv("portal_msg_id", str(last_m))
        db.set_kv("portal_reply_id", str(last_r))
        db.set_kv("portal_call_id", str(last_c))
    return len(ev)


# ---------------------------------------------------------------------------
# Marketer's work down
# ---------------------------------------------------------------------------
def _campaign_for(db, by) -> int:
    import outreach as O
    name = f"Marketer: {by}"
    r = db.q("SELECT id FROM campaigns WHERE name=?", (name,))
    return r[0][0] if r else O.new_campaign(db, name)


def _queue_email(db, cfg, lead, a, by) -> str:
    import outreach as O
    d = a["data"] or {}
    to = (d.get("to") or "").strip().lower()
    emails = [e.strip().lower() for e in (lead.get("emails") or "").split(";")]
    if to not in emails:
        return "not sent: not the lead's own address"
    if O.is_suppressed(db, to, lead["domain"]):
        return "not sent: this address unsubscribed or bounced"
    st = (O.get_outreach(db, lead["domain"]) or {}).get("status") or "new"
    if st in ("do_not_contact", "unsubscribed"):
        return "not sent: lead asked not to be contacted"
    first_sent = db.q("SELECT 1 FROM messages WHERE domain=? AND step=1 AND status='sent'", (lead["domain"],))
    waiting = db.q("SELECT id FROM messages WHERE domain=? AND step=1 AND status IN ('draft','approved','failed') "
                   "ORDER BY id DESC LIMIT 1", (lead["domain"],))
    s = O.settings(cfg)
    if not first_sent and waiting:
        mid = waiting[0][0]
        body = d["body"].rstrip() + O._fill(O.FOOTER, lead, s)
        body = body.replace("{greeting}", O._fill("{greeting}", lead, s))
        O.update_message(db, mid, to_addr=to, subject=d["subject"], body=body)
    else:
        mid = O.make_draft(db, cfg, lead, 0 if first_sent else 1, to_addr=to, subject=d["subject"], body=d["body"])
        if not mid:
            return "not sent: this lead can't be emailed"
    db.x("UPDATE messages SET campaign_id=? WHERE id=?", (_campaign_for(db, by), mid))
    if settings(cfg)["approve"]:
        return "waiting for approval"
    O.update_message(db, mid, status="approved", approved_at=W.now(), error=None)
    db.x("UPDATE messages SET auto_send=1 WHERE id=?", (mid,))
    return "queued"


def pull_actions(db, cfg) -> dict:
    import calls as C
    import outreach as O
    C.init(db)
    res = _api(cfg, "GET", "/portal/actions") or {}
    acts = res.get("actions") or []
    out = {"emails": 0, "calls": 0, "notes": 0, "approval": 0}
    results = {}
    leads = {}
    for a in acts:
        dom = a.get("domain")
        if dom not in leads:
            r = db.lead_records("s.domain=?", [dom])
            leads[dom] = r[0] if r else None
        lead = leads[dom]
        by = a.get("by") or "Marketer"
        if not lead:
            results[a["id"]] = "lead not found in the app"
            continue
        try:
            if a["kind"] == "email":
                r = _queue_email(db, cfg, lead, a, by)
                results[a["id"]] = r
                if r == "queued":
                    out["emails"] += 1
                elif r.startswith("waiting"):
                    out["approval"] += 1
            elif a["kind"] == "call":
                d = a["data"] or {}
                C.log_call(db, cfg, lead, d.get("phone", ""), d.get("outcome", "no_answer"), d.get("notes", ""),
                           d.get("callback_on") or None, draft_email=False, by=by)
                results[a["id"]] = "saved"
                out["calls"] += 1
            elif a["kind"] == "note":
                st = O.get_outreach(db, dom) or {}
                note = f"[Note by {by} {dt.date.today().isoformat()}] {(a['data'] or {}).get('note', '')}"
                O.set_status(db, dom, st.get("status") or "new", notes=((st.get("notes") or "") + "\n" + note).strip())
                results[a["id"]] = "saved"
                out["notes"] += 1
            else:
                results[a["id"]] = "unknown"
        except Exception as e:
            results[a["id"]] = f"error: {e}"[:200]
    if results:
        _api(cfg, "POST", "/portal/ack", {"results": {str(k): v for k, v in results.items()}})
    return out


def team_list(cfg) -> dict:
    return _api(cfg, "GET", "/portal/team") or {}


def sync(db, cfg, full: bool = False) -> dict:
    """One round: their work down first (so it's in the pushed data), then leads and events up."""
    out = {"pulled": pull_actions(db, cfg)}
    last = db.get_kv("portal_full_at", "")
    full = full or not last or last[:10] != dt.date.today().isoformat()
    out["leads"] = push_leads(db, cfg, full=full)
    if full:
        db.set_kv("portal_full_at", W.now())
    out["events"] = push_events(db, cfg)
    db.set_kv("portal_synced_at", W.now())
    return out
