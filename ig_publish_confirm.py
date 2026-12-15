"""Email confirmation for every Instagram post of @ftm8.__ published by hadi907/ftm8-ig-publisher.

Reads the publisher's public schedule.json and sends one email per post when it is
published (with link), fails (status error/skipped, with the reason), or is overdue
(still pending 45 min after its time). Uses the same Gmail secrets as check_instagram_publish.py.
State: seen_ig_publish.json (post id -> event already reported).
"""
import json, os, smtplib, sys, urllib.request
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

SCHEDULE_URL = "https://raw.githubusercontent.com/hadi907/ftm8-ig-publisher/main/schedule.json"
STATE = Path(__file__).with_name("seen_ig_publish.json")
EMAIL_FROM = os.environ.get("EMAIL_FROM", "")
EMAIL_PASS = os.environ.get("EMAIL_PASS", "")
EMAIL_TO = os.environ.get("EMAIL_TO", "hadi@ftm8.com")
KW = timezone(timedelta(hours=3))
OVERDUE = timedelta(minutes=45)
DRY = "--dry" in sys.argv
SEED = "--seed" in sys.argv


def load_schedule():
    req = urllib.request.Request(SCHEDULE_URL, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))["posts"]


def title(p):
    return (p.get("caption") or p["id"]).split("\n")[0].strip()


def ig_link(p):
    mid = p.get("ig_media_id")
    if not mid:
        return "https://www.instagram.com/ftm8.__/"
    tok = os.environ.get("IG_TOKEN")
    if tok:
        for host in ("graph.facebook.com", "graph.instagram.com"):
            try:
                url = f"https://{host}/v23.0/{mid}?fields=permalink&access_token={tok}"
                with urllib.request.urlopen(url, timeout=30) as r:
                    link = json.loads(r.read()).get("permalink")
                    if link:
                        return link
            except Exception:
                pass
    return "https://www.instagram.com/ftm8.__/"


def event_of(p, now):
    st = p.get("status", "pending")
    if st == "published":
        return "published"
    if st in ("error", "skipped"):
        return "failed"
    if st == "pending":
        t = datetime.fromisoformat(p["time"])
        if now - t > OVERDUE:
            return "overdue"
    return None


def send(subject, body_html):
    if DRY:
        print("DRY:", subject)
        return
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, EMAIL_FROM, EMAIL_TO
    msg.attach(MIMEText(body_html, "html", "utf-8"))
    with smtplib.SMTP("smtp.gmail.com", 587) as s:
        s.ehlo(); s.starttls(); s.ehlo()
        s.login(EMAIL_FROM, EMAIL_PASS)
        s.sendmail(EMAIL_FROM, EMAIL_TO, msg.as_string())
    print("sent:", subject)


def card(color, heading, rows):
    trs = "".join(f"<tr><td style='padding:6px;color:#666'>{k}</td><td style='padding:6px'>{v}</td></tr>" for k, v in rows)
    return (f"<!DOCTYPE html><html lang='ar' dir='rtl'><head><meta charset='UTF-8'></head>"
            f"<body style='font-family:Tahoma,Arial;background:#f5f5f5;padding:20px;direction:rtl'>"
            f"<div style='background:#fff;border-radius:12px;padding:20px;border:1px solid #e0e0e0'>"
            f"<h2 style='color:{color};margin-top:0'>{heading}</h2><table>{trs}</table>"
            f"<p style='color:#999;font-size:11px'>ناشر انستغرام المجاني (GitHub) — @ftm8.__</p></div></body></html>")


def main():
    now = datetime.now(KW)
    seen = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    posts = load_schedule()
    for p in posts:
        ev = event_of(p, now)
        if not ev or seen.get(p["id"]) == ev:
            continue
        if seen.get(p["id"]) in ("published", "failed") and ev == "overdue":
            continue
        if SEED:
            seen[p["id"]] = ev
            continue
        when = datetime.fromisoformat(p["time"]).astimezone(KW).strftime("%Y-%m-%d %H:%M")
        name = title(p)
        if ev == "published":
            link = ig_link(p)
            send(f"✅ FTM8 — نُشر على انستغرام: {name}",
                 card("#1b5e20", "✅ تم النشر على انستغرام", [
                     ("المنشور", name), ("النوع", p.get("type", "")), ("الموعد", when),
                     ("وقت النشر", p.get("published_at", "")), ("الرابط", f"<a href='{link}'>{link}</a>")]))
        elif ev == "failed":
            send(f"❌ FTM8 — فشل النشر على انستغرام: {name}",
                 card("#b71c1c", "❌ لم يُنشر على انستغرام", [
                     ("المنشور", name), ("الموعد", when), ("الحالة", p.get("status")),
                     ("السبب", p.get("error", "غير معروف")),
                     ("المتابعة", "<a href='https://github.com/hadi907/ftm8-ig-publisher/actions'>سجل الناشر على GitHub</a>")]))
        else:
            send(f"⚠️ FTM8 — تأخر النشر على انستغرام: {name}",
                 card("#e65100", "⚠️ لم يُنشر بعد رغم مرور موعده", [
                     ("المنشور", name), ("الموعد", when), ("المحاولات", p.get("attempts", 0)),
                     ("آخر خطأ", p.get("error", "—")),
                     ("المتابعة", "<a href='https://github.com/hadi907/ftm8-ig-publisher/actions'>سجل الناشر على GitHub</a>")]))
        seen[p["id"]] = ev
    STATE.write_text(json.dumps(seen, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
