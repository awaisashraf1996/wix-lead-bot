"""Today: everything that needs you, across every channel, in batches."""
from __future__ import annotations

import datetime as dt

import wixbot as W

DONE_STATUSES = ("replied", "call_booked", "proposal_sent", "won", "lost", "unsubscribed", "bounced",
                 "do_not_contact")


def summary(db, cfg) -> dict:
    import calls as C
    import outreach as O
    import social as SO
    O.init(db)
    C.init(db)
    today = dt.date.today().isoformat()
    recs = db.lead_records()
    status = {d: (st or "new") for d, st in db.q("SELECT domain, status FROM outreach")}
    first = {d: f for d, f in db.q("SELECT domain, first_sent_at FROM outreach")}

    # replies waiting for an answer
    replies = db.q("SELECT r.domain, r.from_addr, r.subject FROM replies r WHERE r.kind NOT IN ('spam','inquiry') "
                   "AND COALESCE(r.handled,0)=0 ORDER BY r.id DESC")

    # calls, best first
    cl = C.call_list(db)
    hot_calls = [r for r in cl if r["prio"] >= 85]
    follow_calls = [r for r in cl if r["prio"] < 85 and (r["why"].startswith("Emailed") or r["why"].startswith("Try"))]
    cold_calls = [r for r in cl if r not in hot_calls and r not in follow_calls]

    # Instagram / Facebook: emailed 2+ days ago, no answer, not messaged yet
    cutoff = (dt.date.today() - dt.timedelta(days=2)).isoformat()
    dms = []
    for lead in recs:
        nets = SO.links(lead)
        if not nets:
            continue
        st = status.get(lead["domain"], "new")
        if st in DONE_STATUSES or lead.get("no_solicit"):
            continue
        f = (first.get(lead["domain"]) or "")[:10]
        if not f or f > cutoff:
            continue
        if any(SO.sent_before(db, lead, n) for n in nets):
            continue
        dms.append(lead)

    # contact forms: Super/Hot leads we can't email, and emailed people who haven't answered
    forms = []
    for lead in recs:
        if lead["level"] not in ("super", "hot") or lead.get("no_solicit"):
            continue
        st = status.get(lead["domain"], "new")
        if st in DONE_STATUSES or "form" not in SO.channels(lead) or SO.sent_before(db, lead, "form"):
            continue
        f = (first.get(lead["domain"]) or "")[:10]
        no_email = not O.best_email(lead)
        if (no_email and st == "new") or (f and f <= cutoff):
            forms.append(lead)
    forms.sort(key=lambda l: (bool((first.get(l["domain"]) or "")), l["level"] != "super", -(l.get("score") or 0)))

    # new leads ready for a first email
    new = [l for l in recs if l["level"] in ("super", "hot") and not O.can_contact(db, l)]
    new.sort(key=lambda l: (l["level"] != "super", -(l.get("score") or 0)))

    # follow-ups queued / sent today
    queued = db.q("SELECT COUNT(*) FROM messages WHERE status='approved' AND step>=2")[0][0]
    sent_today = dict(db.q("SELECT CASE WHEN step=1 THEN 'first' ELSE 'follow' END, COUNT(*) FROM messages "
                           "WHERE status='sent' AND sent_at LIKE ? GROUP BY 1", (today + "%",)))
    dms_today = db.q("SELECT COUNT(*) FROM kv WHERE key LIKE 'dm:%' AND value LIKE ?", (today + "%",))[0][0]
    calls_today = db.q("SELECT COUNT(*) FROM calls WHERE called_at LIKE ?", (today + "%",))[0][0]
    return {"replies": replies, "hot_calls": hot_calls, "follow_calls": follow_calls, "cold_calls": cold_calls,
            "dms": dms, "forms": forms, "new": new, "followups_queued": queued,
            "today": {"first": sent_today.get("first", 0), "follow": sent_today.get("follow", 0),
                      "calls": calls_today, "dms": dms_today}}
