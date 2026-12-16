import os
import time
import requests
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

# ─── الإعدادات ────────────────────────────────────────────────
OWM_API_KEY       = os.environ.get("OWM_API_KEY", "").strip()
TELEGRAM_TOKEN    = os.environ.get("NEWS_TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID  = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

# نفس المصدر ما يساهم بأكثر من هالعدد في أول تمريرة (تنويع)
# لو ما اكتمل العدد المطلوب، نعوّض الناقص من أي مصدر بدون تكرار نفس العنوان
MAX_PER_SOURCE = 2

# أقصى عمر للخبر (بالساعات) — أي خبر أقدم من يومين يُستبعد
MAX_AGE_HOURS = 48
KUWAIT_TZ = timezone(timedelta(hours=3))

CITIES = [
    {"name": "الأحمدي", "q_owm": "Al Ahmadi,KW",  "q_wttr": "Al-Ahmadi"},
    {"name": "الوفرة",  "q_owm": "Al Wafra,KW",   "q_wttr": "Al-Wafra"},
]

NEWS_SOURCES = [
    # 🇰🇼 أخبار الكويت — عربي
    {"name": "أخبار الكويت",     "url": "https://news.google.com/rss/search?q=الكويت&hl=ar&gl=KW&ceid=KW:ar",                      "cat": "kw",      "lang": "ar"},
    {"name": "حكومة الكويت",     "url": "https://news.google.com/rss/search?q=مجلس+الوزراء+الكويت&hl=ar&gl=KW&ceid=KW:ar",         "cat": "kw",      "lang": "ar"},
    {"name": "أمن الكويت",       "url": "https://news.google.com/rss/search?q=الداخلية+الكويت+الجيش&hl=ar&gl=KW&ceid=KW:ar",       "cat": "kw",      "lang": "ar"},
    {"name": "مجلس الأمة",       "url": "https://news.google.com/rss/search?q=مجلس+الأمة+الكويت&hl=ar&gl=KW&ceid=KW:ar",           "cat": "kw",      "lang": "ar"},
    {"name": "الكويت اليوم",     "url": "https://news.google.com/rss/search?q=الكويت+اليوم&hl=ar&gl=KW&ceid=KW:ar",                "cat": "kw",      "lang": "ar"},
    {"name": "KUNA",             "url": "https://www.kuna.net.kw/rss/rssfeeds.aspx?l=ar",                                           "cat": "kw",      "lang": "ar"},
    {"name": "القبس",            "url": "https://www.alqabas.com/feed/",                                                            "cat": "kw",      "lang": "ar"},
    {"name": "الأنباء",          "url": "https://www.alanba.com.kw/rss/",                                                           "cat": "kw",      "lang": "ar"},
    {"name": "الجريدة الكويتية", "url": "https://www.aljarida.com/feed/",                                                           "cat": "kw",      "lang": "ar"},
    {"name": "الراي",            "url": "https://www.alraimedia.com/feed/",                                                         "cat": "kw",      "lang": "ar"},
    # 🇰🇼 أخبار الكويت — إنجليزي (تُترجم)
    {"name": "KUNA English",     "url": "https://www.kuna.net.kw/rss/rssfeeds.aspx?l=en",                                          "cat": "kw_en",   "lang": "en"},
    {"name": "Kuwait Google",    "url": "https://news.google.com/rss/search?q=kuwait+news&hl=en-KW&gl=KW&ceid=KW:en",              "cat": "kw_en",   "lang": "en"},
    # 🌍 عالمية
    {"name": "BBC عربي",         "url": "https://feeds.bbci.co.uk/arabic/rss.xml",                                                  "cat": "world",   "lang": "ar"},
    {"name": "سكاي نيوز",        "url": "https://www.skynewsarabia.com/rss.xml",                                                    "cat": "world",   "lang": "ar"},
    {"name": "RT عربي",          "url": "https://arabic.rt.com/rss/",                                                               "cat": "world",   "lang": "ar"},
    {"name": "Fox News",         "url": "https://feeds.foxnews.com/foxnews/world",                                                  "cat": "fox",     "lang": "en"},
    # 💰 اقتصاد
    {"name": "اقتصاد الكويت",    "url": "https://news.google.com/rss/search?q=اقتصاد+الكويت&hl=ar&gl=KW&ceid=KW:ar",              "cat": "economy", "lang": "ar"},
    {"name": "CNBC عربية",       "url": "https://arabic.cnbc.com/rss/feeds/",                                                       "cat": "economy", "lang": "ar"},
    # 💻 تقنية
    {"name": "تقنية",            "url": "https://news.google.com/rss/search?q=تقنية+ذكاء+اصطناعي&hl=ar&gl=KW&ceid=KW:ar",         "cat": "tech",    "lang": "ar"},
    # 🤖 الذكاء الاصطناعي (أحدث الأخبار — آخر 24 ساعة)
    {"name": "ذكاء اصطناعي",     "url": "https://news.google.com/rss/search?q=الذكاء+الاصطناعي+when:1d&hl=ar&gl=KW&ceid=KW:ar",     "cat": "ai",      "lang": "ar"},
    # ✨ جديد كلود
    {"name": "كلود",             "url": "https://news.google.com/rss/search?q=كلود+أنثروبيك&hl=ar&gl=KW&ceid=KW:ar",               "cat": "claude",  "lang": "ar"},
    {"name": "Claude News",      "url": "https://news.google.com/rss/search?q=Anthropic+Claude&hl=en-US&gl=US&ceid=US:en",         "cat": "claude",  "lang": "en"},
    {"name": "AI News",          "url": "https://news.google.com/rss/search?q=artificial+intelligence+when:1d&hl=en-US&gl=US&ceid=US:en", "cat": "ai", "lang": "en"},
]

# ─── ترجمة مجانية (Google + احتياطي MyMemory) ─────────────────
def _translate_google(title: str) -> str | None:
    url = (f"https://translate.googleapis.com/translate_a/single"
           f"?client=gtx&sl=en&tl=ar&dt=t&q={urllib.parse.quote(title)}")
    r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.json()[0][0][0]

def _translate_mymemory(title: str) -> str | None:
    url = (f"https://api.mymemory.translated.net/get"
           f"?q={urllib.parse.quote(title)}&langpair=en|ar")
    r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.json()["responseData"]["translatedText"]

def translate_titles(titles_en: list[str]) -> list[str]:
    if not titles_en:
        return titles_en

    translated = []
    for title in titles_en:
        result = None

        # المحاولة عبر Google — مع إعادة محاولة عند 429 (طلبات كثيرة)
        for attempt in range(3):
            try:
                result = _translate_google(title)
                print(f"✅ ترجمة (Google): {title[:40]} ← {result[:40]}")
                break
            except requests.exceptions.HTTPError as e:
                if e.response is not None and e.response.status_code == 429:
                    wait = 3 * (attempt + 1)
                    print(f"⏳ 429 من Google، انتظار {wait}ث قبل إعادة المحاولة...")
                    time.sleep(wait)
                    continue
                print(f"⚠️ خطأ Google في الترجمة: {e}")
                break
            except Exception as e:
                print(f"⚠️ خطأ Google في الترجمة: {e}")
                break

        # لو Google فشل نهائياً، نجرب مصدر احتياطي
        if result is None:
            try:
                result = _translate_mymemory(title)
                print(f"✅ ترجمة (MyMemory): {title[:40]} ← {result[:40]}")
            except Exception as e:
                print(f"⚠️ خطأ MyMemory في الترجمة: {e}")

        translated.append(result if result else title)
        time.sleep(1.2)  # فاصل بين كل طلب لتفادي الحظر

    return translated

# ─── جلب الطقس ───────────────────────────────────────────────
def get_weather_owm(city):
    url = (f"https://api.openweathermap.org/data/2.5/weather"
           f"?q={urllib.parse.quote(city['q_owm'])}"
           f"&appid={OWM_API_KEY}&units=metric&lang=ar")
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    d = r.json()
    if d.get("cod") != 200:
        raise ValueError(d.get("message"))
    temp     = round(d["main"]["temp"])
    feels    = round(d["main"]["feels_like"])
    humidity = d["main"]["humidity"]
    wind     = round(d["wind"]["speed"] * 3.6)
    desc     = d["weather"][0]["description"]
    main_w   = d["weather"][0]["main"].lower()
    icon = ("☀️" if "clear" in main_w else "⛅" if "cloud" in main_w else
            "🌧️" if "rain" in main_w else "🌫️" if "haze" in main_w or "dust" in main_w else "🌡️")
    return (f"{icon} *{city['name']}:* {temp}°م (يبدو {feels}°م)\n"
            f"   💧 {humidity}%  💨 {wind} كم/س  | {desc}")

def get_weather_wttr(city):
    url = f"https://wttr.in/{city['q_wttr']}?format=j1"
    r = requests.get(url, timeout=10, headers={"User-Agent": "curl/7.0"})
    r.raise_for_status()
    d = r.json()
    cur  = d["current_condition"][0]
    temp = cur["temp_C"]; feels = cur["FeelsLikeC"]
    humidity = cur["humidity"]; wind = cur["windspeedKmph"]
    desc = cur["weatherDesc"][0]["value"]
    code = int(cur["weatherCode"])
    icon = ("☀️" if code == 113 else "⛅" if code in [116,119,122] else
            "🌧️" if code >= 263 else "🌡️")
    return (f"{icon} *{city['name']}:* {temp}°م (يبدو {feels}°م)\n"
            f"   💧 {humidity}%  💨 {wind} كم/س  | {desc}")

def get_weather():
    lines = ["☁️ *الطقس الآن*"]
    for city in CITIES:
        try:
            lines.append(get_weather_owm(city) if OWM_API_KEY else (_ for _ in ()).throw(ValueError()))
        except Exception:
            try:
                lines.append(get_weather_wttr(city))
            except Exception:
                lines.append(f"⚠️ {city['name']}: تعذّر جلب الطقس")
    return "\n".join(lines)

# ─── جلب الأخبار ─────────────────────────────────────────────
def _parse_date(item):
    """يقرأ تاريخ نشر الخبر من RSS (pubDate) أو Atom (published/updated)."""
    raw = (item.findtext("pubDate") or
           item.findtext("{http://purl.org/dc/elements/1.1/}date") or
           item.findtext("{http://www.w3.org/2005/Atom}published") or
           item.findtext("{http://www.w3.org/2005/Atom}updated") or "").strip()
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
    except Exception:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except Exception:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt

def _with_recent_filter(url):
    """يضيف when:2d لروابط Google News حتى ترجع أخبار آخر يومين فقط."""
    if "news.google.com" in url and "when:" not in url:
        return url.replace("&hl=", "+when:2d&hl=", 1)
    return url

def fetch_titles(src, limit):
    titles = []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS)
    try:
        r = requests.get(_with_recent_filter(src["url"]), timeout=10,
                         headers={"User-Agent": "Mozilla/5.0"})
        root = ET.fromstring(r.content)
        items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        for item in items[:limit*6]:
            t = (item.findtext("title") or
                 item.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
            # عنوان نظيف: أول سطر فقط وبحد أقصى 160 حرف (منشورات فيسبوك تأتي بنص طويل)
            t = t.splitlines()[0].strip() if t else ""
            if len(t) > 160:
                t = t[:157].rstrip() + "…"
            if not t:
                continue
            dt = _parse_date(item)
            # بدون تاريخ أو أقدم من يومين ← يُستبعد
            if dt is None or dt < cutoff or dt > datetime.now(timezone.utc) + timedelta(hours=3):
                continue
            # اسم الناشر الحقيقي (أخبار جوجل تضعه في <source> وفي آخر العنوان)
            publisher = (item.findtext("source") or "").strip()
            if publisher and t.endswith(" - " + publisher):
                t = t[: -len(" - " + publisher)].strip()
            titles.append((publisher or src["name"], t, src.get("lang", "ar"), dt))
            if len(titles) >= limit:
                break
    except Exception:
        pass
    # الأحدث أولاً
    titles.sort(key=lambda x: x[3], reverse=True)
    return titles

def _date_label(dt, src=""):
    """يرجع المصدر وتاريخ الخبر بتوقيت الكويت مثل: اليوم السابع — 16/12 09:30"""
    d = dt.astimezone(KUWAIT_TZ).strftime("%d/%m %H:%M")
    src = src.replace("_", " ").replace("*", "").strip()
    return f"{src} — {d}" if src else d

def get_news():
    seen = set()
    sections = []

    def collect_section(cat_sources, fetch_limit, target_count, max_per_source=MAX_PER_SOURCE):
        fetched = {s["name"]: fetch_titles(s, fetch_limit) for s in cat_sources}
        items = []
        counts = {}

        def try_add(name, title, lang, dt, respect_cap):
            key = title[:30]
            if key in seen:
                return False
            if respect_cap and counts.get(name, 0) >= max_per_source:
                return False
            seen.add(key)
            counts[name] = counts.get(name, 0) + 1
            items.append((name, title, lang, dt))
            return True

        for s in cat_sources:
            for name, title, lang, dt in fetched[s["name"]]:
                if len(items) >= target_count:
                    break
                try_add(name, title, lang, dt, respect_cap=True)
            if len(items) >= target_count:
                break

        if len(items) < target_count:
            for s in cat_sources:
                for name, title, lang, dt in fetched[s["name"]]:
                    if len(items) >= target_count:
                        break
                    try_add(name, title, lang, dt, respect_cap=False)
                if len(items) >= target_count:
                    break

        items.sort(key=lambda x: x[3], reverse=True)
        return items

    kw_sources = [s for s in NEWS_SOURCES if s["cat"] == "kw"]
    kw_items = collect_section(kw_sources, 5, 15)
    if kw_items:
        lines = ["\n🇰🇼 *أخبار الكويت*"]
        for i, (src, title, lang, dt) in enumerate(kw_items[:15], 1):
            lines.append(f"{i}. {title} _({_date_label(dt, src)})_")
        sections.append("\n".join(lines))

    kw_en_sources = [s for s in NEWS_SOURCES if s["cat"] == "kw_en"]
    kw_en_items = collect_section(kw_en_sources, 5, 3)
    if kw_en_items:
        en_indices = [i for i, (_, _, lang, _) in enumerate(kw_en_items) if lang == "en"]
        en_titles = [kw_en_items[i][1] for i in en_indices]
        translated = translate_titles(en_titles)
        kw_en_items = list(kw_en_items)
        for idx, new_title in zip(en_indices, translated):
            name, _, lang, dt = kw_en_items[idx]
            kw_en_items[idx] = (name, new_title, lang, dt)

        lines = ["\n🇰🇼 *الكويت — صحافة إنجليزية*"]
        for i, (src, title, lang, dt) in enumerate(kw_en_items[:3], 1):
            lines.append(f"{i}. {title} _({_date_label(dt, src)})_")
        sections.append("\n".join(lines))

    categories = [
        ("world",   "🌍 *عالمية*",            2),
        ("fox",     "🦊*Fox News*",           2),
        ("economy", "💰 *اقتصاد*",            2),
        ("tech",    "💻 *تقنية*",             2),
        ("ai",      "🤖 *الذكاء الاصطناعي*",  5),
        ("claude",  "✨ *جديد كلود*",         3),
    ]
    for cat, label, count in categories:
        cat_sources = [s for s in NEWS_SOURCES if s["cat"] == cat]
        items = collect_section(cat_sources, max(3, count), count)

        en_indices = [i for i, (_, _, lang, _) in enumerate(items) if lang == "en"]
        if en_indices:
            en_titles = [items[i][1] for i in en_indices]
            translated = translate_titles(en_titles)
            items = list(items)
            for idx, new_title in zip(en_indices, translated):
                name, _, lang, dt = items[idx]
                items[idx] = (name, new_title, lang, dt)

        if items:
            lines = [f"\n{label}"]
            for i, (src, title, lang, dt) in enumerate(items[:count], 1):
                lines.append(f"{i}. {title} _({_date_label(dt, src)})_")
            sections.append("\n".join(lines))

    return "📰 *أبرز الأخبار*\n" + "\n".join(sections)

TELEGRAM_LIMIT = 3900  # حد تيليغرام 4096 حرف — نترك هامش أمان

def _split_message(message: str):
    """يقسم الرسالة إلى أجزاء أقل من حد تيليغرام دون قطع السطر."""
    parts, current = [], ""
    for line in message.split("\n"):
        while len(line) > TELEGRAM_LIMIT:
            if current:
                parts.append(current); current = ""
            parts.append(line[:TELEGRAM_LIMIT]); line = line[TELEGRAM_LIMIT:]
        if len(current) + len(line) + 1 > TELEGRAM_LIMIT:
            parts.append(current); current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        parts.append(current)
    return parts

def _send_one(text: str) -> bool:
    url  = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "Markdown"}
    r = requests.post(url, json=data, timeout=15)
    print(f"Telegram: {r.status_code} | {r.text[:200]}")
    if r.status_code == 400:
        # لو التنسيق خرب بسبب رمز في عنوان خبر، نرسل نفس النص بدون تنسيق
        data.pop("parse_mode")
        r = requests.post(url, json=data, timeout=15)
        print(f"Telegram (بدون تنسيق): {r.status_code} | {r.text[:200]}")
    return r.status_code == 200

def send_telegram(message: str):
    parts = _split_message(message)
    ok = True
    for i, part in enumerate(parts, 1):
        print(f"إرسال الجزء {i}/{len(parts)} ({len(part)} حرف)")
        ok = _send_one(part) and ok
        time.sleep(1)
    return ok

def main():
    kuwait_tz = timezone(timedelta(hours=3))
    now_kw    = datetime.now(kuwait_tz)
    now       = now_kw.strftime("%A، %d %B %Y — %I:%M %p")
    period    = "🌅 الصباحية" if now_kw.hour < 12 else "🌆 المسائية"

    header  = f"*📋 نشرة {period}*\n_{now}_\n"
    weather = get_weather()
    news    = get_news()

    full_message = f"{header}\n{weather}\n\n{news}"

    print("─── الرسالة ─────────────────────")
    print(full_message)
    print("────────────────────────────────────────")

    ok = send_telegram(full_message)
    print("✅ أُرسلت بنجاح!" if ok else "❭ فشل الإرسال")

if __name__ == "__main__":
    main()
