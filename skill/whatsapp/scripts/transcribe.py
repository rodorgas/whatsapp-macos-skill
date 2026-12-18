#!/usr/bin/env python3
"""Transcribe the voice messages of one WhatsApp chat, entirely on this Mac.

Usage: python3 -I transcribe.py CHAT [--limit N] [--lang pt] [--model medium]
       CHAT is a JID, id or name, as in `wa.py read`

Optional extra. Needs ffmpeg and faster-whisper with the model already downloaded (local_files_only:
nothing is fetched or uploaded). ffmpeg decodes first because faster-whisper's own decoder
(PyAV) fails on WhatsApp's .opus files.
"""
import argparse, os, subprocess, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wa import G, db, find_chat, out, sender, ts

VOICE = 3  # ZMESSAGETYPE


def main():
    p = argparse.ArgumentParser()
    p.add_argument("chat")
    p.add_argument("--limit", type=int, default=5, help="newest N voice messages")
    p.add_argument("--lang", default=None, help="language code, e.g. pt or en (default: auto-detect)")
    p.add_argument("--model", default="medium", help="faster-whisper model name (default: medium)")
    a = p.parse_args()
    c = db("ChatStorage.sqlite")
    chats = find_chat(c, a.chat)
    if len(chats) != 1:
        out({"error": "chat must match exactly one", "matches": [{"id": r[0], "jid": r[1], "name": r[2]} for r in chats]})
        return 1
    pk, jid, name = chats[0]
    rows = c.execute("select m.ZMESSAGEDATE, m.ZISFROMME, m.ZGROUPMEMBER, m.ZFROMJID, i.ZMOVIEDURATION, i.ZMEDIALOCALPATH "
                     "from ZWAMESSAGE m join ZWAMEDIAITEM i on i.ZMESSAGE=m.Z_PK "
                     "where m.ZCHATSESSION=? and m.ZMESSAGETYPE=? order by m.ZMESSAGEDATE desc limit ?",
                     (pk, VOICE, a.limit)).fetchall()
    model, res = None, []
    for at, me, member, from_jid, secs, path in reversed(rows):
        item = {"at": ts(at), "from": sender(c, me, member, from_jid, name), "seconds": secs}
        res.append(item)
        f = f"{G}/Message/{path}" if path else None
        if not f or not os.path.exists(f):
            item["error"] = "not downloaded: open the chat in WhatsApp Desktop and download it"
            continue
        if model is None:
            try:
                import numpy as np
                from faster_whisper import WhisperModel
            except ImportError:
                out({"error": "faster-whisper is not installed: pip install faster-whisper (see README)"})
                return 1
            model = WhisperModel(a.model, device="cpu", compute_type="int8", local_files_only=True)
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                           capture_output=True)
        if r.returncode:
            item["error"] = r.stderr.decode(errors="replace").strip()
            continue
        segments, _ = model.transcribe(np.frombuffer(r.stdout, dtype=np.float32), language=a.lang, beam_size=5)
        item["text"] = " ".join(s.text.strip() for s in segments)
    out({"chat": name, "jid": jid, "voice": res})


if __name__ == "__main__":
    sys.exit(main())
