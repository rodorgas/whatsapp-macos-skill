#!/usr/bin/env python3
"""Read and send WhatsApp messages as yourself, from WhatsApp Desktop's local store on macOS.

Reads are read-only SQLite queries. Sending goes through a macOS shortcut (default name
"WhatsApp Send (zap)", override with $ZAP_SHORTCUT) that calls WhatsApp's own Siri
send intent (INSendMessageIntent), and is verified in the local store.

Usage (run with `python3 -I`):
  wa.py chats [QUERY] [--limit N]        recent chats, optionally filtered by name
  wa.py read CHAT [--limit N]            last messages of one chat (name, JID or Z_PK)
  wa.py search TEXT [--limit N]          messages containing TEXT, newest first
  wa.py resolve NAME                     contacts matching NAME -> WhatsApp number + chat
  wa.py lookup DIGITS                    a number not in the contacts -> its live account (LID) + send_to
  wa.py send --to DIGITS --expect JID --text TEXT
                                         send (only after explicit approval), then verify it reached JID
  wa.py status --text TEXT               re-check where/how a sent message landed

Why lookup exists: many numbers now live on a LID account (`…@lid`). Given a phone number
WhatsApp does not already map to a live LID, the Siri intent sends to the bare phone JID
(`…@s.whatsapp.net`, with a local placeholder LID). The server then rejects it: the chat gets
a `<type 10>` notice ("Esse número de telefone está conectado a uma nova conta"), and the
message shows `sent` for a few seconds before it turns PENDING for good.
Opening `whatsapp://send?phone=…` (no text) makes WhatsApp ask the server. It writes or
refreshes the number's row in LID.sqlite ZWAZACCOUNT, with ZCREATEDAT set to the time of the
lookup and the number in its canonical form (in Brazil, often without the extra 9). Nothing is sent.
"""
import argparse, json, os, sqlite3, subprocess, sys, tempfile, time

G = os.path.expanduser("~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared")
APPLE_EPOCH = 978307200
SHORTCUT = os.environ.get("ZAP_SHORTCUT", "WhatsApp Send (zap)")
PENDING = "PENDING (not sent)"


def status(v):
    return PENDING if v == 1 else ("sent" if v and v >= 2 else f"unknown({v})")


def db(name):
    return sqlite3.connect(f"file:{G}/{name}?mode=ro", uri=True)


def ts(v):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(v + APPLE_EPOCH)) if v else "?"


def out(rows):
    print(json.dumps(rows, ensure_ascii=False, indent=1))


def find_chat(c, chat):
    if chat.isdigit():
        q = "select Z_PK, ZCONTACTJID, ZPARTNERNAME from ZWACHATSESSION where Z_PK=?"
        rows = c.execute(q, (int(chat),)).fetchall()
    elif "@" in chat:
        rows = c.execute("select Z_PK, ZCONTACTJID, ZPARTNERNAME from ZWACHATSESSION where ZCONTACTJID=?", (chat,)).fetchall()
    else:
        rows = c.execute("select Z_PK, ZCONTACTJID, ZPARTNERNAME from ZWACHATSESSION where ZPARTNERNAME like ? "
                         "and coalesce(ZREMOVED,0)=0 order by ZLASTMESSAGEDATE desc", (f"%{chat}%",)).fetchall()
    return rows


def sender(c, m_from_me, group_member, from_jid, chat_name):
    if m_from_me:
        return "me"
    if not group_member:
        return chat_name
    r = c.execute("select nullif(ZCONTACTNAME,''), ZMEMBERJID from ZWAGROUPMEMBER where Z_PK=?", (group_member,)).fetchone()
    if not r:
        return from_jid
    jid = r[1]
    contact = _contacts().execute("select nullif(ZFULLNAME,'') from ZWAADDRESSBOOKCONTACT where ZLID=? or ZWHATSAPPID=?",
                                  (jid, jid)).fetchone()
    push = c.execute("select nullif(ZPUSHNAME,'') from ZWAPROFILEPUSHNAME where ZJID=?", (jid,)).fetchone()
    return (contact and contact[0]) or r[0] or (push and push[0] and "~" + push[0]) or jid


_CONTACTS = None


def _contacts():
    global _CONTACTS
    if _CONTACTS is None:
        _CONTACTS = db("ContactsV2.sqlite")
    return _CONTACTS


def pb_fields(b):
    """Yield (field number, value) for each field of a protobuf message."""
    i = 0

    def varint():
        nonlocal i
        n = shift = 0
        while True:
            x = b[i]
            i += 1
            n |= (x & 127) << shift
            shift += 7
            if x < 128:
                return n

    while i < len(b):
        tag = varint()
        kind = tag & 7
        if kind == 0:
            yield tag >> 3, varint()
        else:
            size = {1: 8, 5: 4}.get(kind) or varint()
            yield tag >> 3, b[i:i + size]
            i += size


def buttons(meta):
    """Labels of a bot message's reply buttons (type 32).

    ZWAMEDIAITEM.ZMETADATA is a protobuf: field 51 > 1 holds the message, with one field 9 per
    button, whose label is at 2 > 1.
    """
    try:
        body = dict(pb_fields(dict(pb_fields(meta))[51]))[1]
        return [dict(pb_fields(dict(pb_fields(v))[2]))[1].decode() for f, v in pb_fields(body) if f == 9]
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None  # a layout this parser does not know


def menu(meta):
    """(text, rows) of a bot's list message (type 30), which WhatsApp shows behind one button.

    The text is not in ZTEXT. In ZMETADATA, field 43 > 1 holds it at 2, and each section at 5 has
    one field 2 per row: label at 1, description at 2.
    """
    try:
        body = dict(pb_fields(dict(pb_fields(meta))[43]))[1]
        rows = [dict(pb_fields(r)) for f, sec in pb_fields(body) if f == 5 for g, r in pb_fields(sec) if g == 2]
        return (dict(pb_fields(body)).get(2, b"").decode(),
                [{"label": r[1].decode(), "about": r.get(2, b"").decode()} for r in rows])
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None, None  # a layout this parser does not know


def cmd_chats(a):
    c = db("ChatStorage.sqlite")
    q = ("select s.Z_PK, s.ZPARTNERNAME, s.ZCONTACTJID, s.ZUNREADCOUNT, m.ZTEXT from ZWACHATSESSION s "
         "left join ZWAMESSAGE m on m.Z_PK=s.ZLASTMESSAGE "
         "where coalesce(s.ZREMOVED,0)=0 and s.ZPARTNERNAME like ? order by s.ZLASTMESSAGEDATE desc limit ?")
    out([{"id": r[0], "name": r[1], "jid": r[2], "unread": r[3], "last": (r[4] or "")[:80]}
         for r in c.execute(q, (f"%{a.query or ''}%", a.limit))])


def cmd_read(a):
    c = db("ChatStorage.sqlite")
    chats = find_chat(c, a.chat)
    if len(chats) != 1:
        out({"error": "chat must match exactly one", "matches": [{"id": r[0], "jid": r[1], "name": r[2]} for r in chats]})
        return 1
    pk, jid, name = chats[0]
    q = ("select ZMESSAGEDATE, ZISFROMME, ZGROUPMEMBER, ZFROMJID, ZPUSHNAME, ZTEXT, ZMESSAGETYPE, ZMESSAGESTATUS, "
         "(select ZMETADATA from ZWAMEDIAITEM where ZMESSAGE=ZWAMESSAGE.Z_PK) "
         "from ZWAMESSAGE where ZCHATSESSION=? order by ZMESSAGEDATE desc limit ?")
    rows = c.execute(q, (pk, a.limit)).fetchall()
    msgs = [{"at": ts(r[0]), "from": sender(c, r[1], r[2], r[3], name),
             "text": r[5] if r[5] is not None else f"<type {r[6]}>",
             **({"status": status(r[7])} if r[1] else {}),
             **({"buttons": buttons(r[8])} if r[6] == 32 else {})}
            for r in rows]
    for m, r in zip(msgs, rows):
        if r[6] == 30:
            text, m["list"] = menu(r[8])
            m["text"] = r[5] or text or m["text"]
    out({"chat": name, "jid": jid, "messages": list(reversed(msgs))})


def cmd_search(a):
    c = db("ChatStorage.sqlite")
    q = ("select m.ZMESSAGEDATE, s.ZPARTNERNAME, s.ZCONTACTJID, m.ZISFROMME, m.ZGROUPMEMBER, m.ZFROMJID, m.ZPUSHNAME, "
         "m.ZTEXT from ZWAMESSAGE m join ZWACHATSESSION s on m.ZCHATSESSION=s.Z_PK where m.ZTEXT like ? "
         "order by m.ZMESSAGEDATE desc limit ?")
    out([{"at": ts(r[0]), "chat": r[1], "jid": r[2], "from": sender(c, r[3], r[4], r[5], r[1]), "text": r[7]}
         for r in c.execute(q, (f"%{a.text}%", a.limit))])


def cmd_resolve(a):
    k = db("ContactsV2.sqlite")
    c = db("ChatStorage.sqlite")
    q = ("select ZFULLNAME, ZPHONENUMBER, ZWHATSAPPID, ZLID from ZWAADDRESSBOOKCONTACT "
         "where (ZFULLNAME like ? or ZGIVENNAME like ? or ZBUSINESSNAME like ?) and ZWHATSAPPID is not null")
    res = []
    for name, saved, waid, lid in k.execute(q, (f"%{a.name}%",) * 3):
        jids = [j for j in (waid, lid) if j]
        chat = c.execute(f"select ZPARTNERNAME, ZCONTACTJID from ZWACHATSESSION "
                         f"where ZCONTACTJID in ({','.join('?' * len(jids))}) and coalesce(ZREMOVED,0)=0 "
                         "order by ZLASTMESSAGEDATE desc limit 1", jids).fetchone()
        res.append({"name": name, "send_to": waid.split("@")[0], "saved_number": saved,
                    "whatsapp_id": waid, "lid": lid, "chat": chat[0] if chat else None,
                    "expect": chat[1] if chat else (lid or waid)})
    out(res)


def variants(d):
    """The number as given plus its Brazilian form with/without the extra 9 after the area code."""
    v = {d}
    if d.startswith("55") and len(d) == 13 and d[4] == "9":
        v.add(d[:4] + d[5:])
    if d.startswith("55") and len(d) == 12:
        v.add(d[:4] + "9" + d[4:])
    return sorted(v)


def cmd_lookup(a):
    d = a.digits.lstrip("+").replace(" ", "").replace("-", "")
    if not d.isdigit():
        out({"error": "give the number as digits with country code, e.g. 5511987654321"})
        return 1
    vs = variants(d)
    q = (f"select ZIDENTIFIER, ZPHONENUMBER, ZCREATEDAT from ZWAZACCOUNT where ZPHONENUMBER in ({','.join('?' * len(vs))}) "
         "and ZIDENTIFIER like '%@lid' and ZCREATEDAT>=? order by ZCREATEDAT desc limit 1")
    t0 = time.time() - 1
    subprocess.run(["open", "-g", f"whatsapp://send?phone={d}"], check=False)  # -g: don't raise the window if possible
    row = None
    for _ in range(15):
        time.sleep(2)
        row = db("LID.sqlite").execute(q, (*vs, t0 - APPLE_EPOCH)).fetchone()
        if row:
            break
    if not row:
        out({"error": "WhatsApp did not report a live account for this number within ~30 s. "
                      "It may have no WhatsApp, or WhatsApp Desktop is offline.", "tried": vs})
        return 2
    lid, phone, _ = row
    chat = db("ChatStorage.sqlite").execute("select ZPARTNERNAME from ZWACHATSESSION where ZCONTACTJID=? "
                                            "and coalesce(ZREMOVED,0)=0", (lid,)).fetchone()
    out({"send_to": phone, "lid": lid, "expect": lid, "chat": chat[0] if chat else None})


def landed(c, text, since):
    q = ("select m.ZMESSAGEDATE, s.ZPARTNERNAME, s.ZCONTACTJID, m.ZMESSAGESTATUS from ZWAMESSAGE m "
         "join ZWACHATSESSION s on m.ZCHATSESSION=s.Z_PK where m.ZISFROMME=1 and m.ZTEXT=? and m.ZMESSAGEDATE>=? "
         "order by m.ZMESSAGEDATE desc")
    return [{"at": ts(r[0]), "chat": r[1], "jid": r[2], "status": status(r[3])}
            for r in c.execute(q, (text, since - APPLE_EPOCH))]


def cmd_send(a):
    to = a.to.lstrip("+")
    if not to.isdigit():
        out({"error": "--to must be the digits of the contact's WhatsApp number (resolve -> send_to)"})
        return 1
    since = time.time() - 5
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump({"phone": "+" + to, "text": a.text}, f, ensure_ascii=False)
    r = subprocess.run(["shortcuts", "run", SHORTCUT, "-i", f.name], capture_output=True, text=True, timeout=120)
    os.unlink(f.name)
    # The store can lag the shortcut by several seconds, and a message to a dead phone JID shows
    # "sent" for a few seconds before it turns PENDING. So keep watching for SETTLE s after it lands.
    SETTLE, first, hits = 15, None, []
    for _ in range(20):
        time.sleep(3)
        hits = landed(db("ChatStorage.sqlite"), a.text, since)
        if hits and first is None:
            first = time.time()
        if first and time.time() - first >= SETTLE:
            break
    one = hits[0] if len(hits) == 1 else None
    right_chat = bool(one) and (one["jid"] == a.expect if a.expect else True)
    ok = bool(one) and one["status"] == "sent" and right_chat
    res = {"shortcut_exit": r.returncode, "shortcut_error": r.stderr.strip() or None, "landed": hits, "verified": ok}
    if one and not right_chat:
        res["problem"] = (f"landed in {one['jid']}, not the expected {a.expect}: "
                          "probably a dead account, so the message will not be delivered")
    out(res)
    return 0 if ok else 2


def cmd_status(a):
    out(landed(db("ChatStorage.sqlite"), a.text, time.time() - a.hours * 3600))


def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    x = s.add_parser("chats"); x.add_argument("query", nargs="?"); x.add_argument("--limit", type=int, default=30)
    x = s.add_parser("read"); x.add_argument("chat"); x.add_argument("--limit", type=int, default=30)
    x = s.add_parser("search"); x.add_argument("text"); x.add_argument("--limit", type=int, default=30)
    x = s.add_parser("resolve"); x.add_argument("name")
    x = s.add_parser("lookup"); x.add_argument("digits")
    x = s.add_parser("send"); x.add_argument("--to", required=True); x.add_argument("--text", required=True)
    x.add_argument("--expect", help="the chat JID the message must land in: lid from lookup/resolve")
    x = s.add_parser("status"); x.add_argument("--text", required=True); x.add_argument("--hours", type=float, default=24)
    a = p.parse_args()
    return {"chats": cmd_chats, "read": cmd_read, "search": cmd_search, "resolve": cmd_resolve,
            "lookup": cmd_lookup, "send": cmd_send, "status": cmd_status}[a.cmd](a) or 0


if __name__ == "__main__":
    sys.exit(main())
