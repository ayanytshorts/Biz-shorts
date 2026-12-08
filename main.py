
#!/usr/bin/env python3
"""
Business-math Shorts (Pakistan, Urdu).

PBS prices -> Gemini business model -> Python calculations
-> Urdu story -> QA -> Urdu voiceover -> animated video -> YouTube upload.

DEMO=true renders a sample with Urdu voiceover and does not upload.
PBS fallback does not force private upload. Failed QA skips upload.
"""

import asyncio
import datetime
import json
import math
import os
import pathlib
import random
import re
import subprocess
import sys
import time
import wave

import requests

import render
from render import FPS, H, ICON_NAMES, W
from urdu import fill, fmt_num, tokens_in

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"
HIST = ROOT / "history.json"

VOICE = os.environ.get("TTS_VOICE", "ur-PK-AsadNeural")
RATE = os.environ.get("TTS_RATE", "-2%")
PITCH = os.environ.get("TTS_PITCH", "+0Hz")
MAX_VIDEO_SECONDS = 60
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")


def log(*a):
    print(*a, flush=True)


# ============================================================================
# 1. PBS official prices + fallback
# ============================================================================

PBS_BASE = "https://www.pbs.gov.pk/wp-content/uploads/2020/07/"

PBS_ITEMS = [
    ("milk_l", r"Milk fresh", 1.0, "litre"),
    ("sugar_kg", r"Sugar Refined", 1.0, "kg"),
    ("tea_cup", r"Tea Prepared Ordinary", 1.0, "cup"),
    ("potato_kg", r"Potatoes", 1.0, "kg"),
    ("onion_kg", r"Onions", 1.0, "kg"),
    ("tomato_kg", r"Tomatoes", 1.0, "kg"),
    ("oil_litre", r"Cooking Oil DALDA.*5 Litre", 0.2, "litre"),
    ("daal_plate", r"Cooked Daal", 1.0, "plate"),
    ("beef_plate", r"Cooked Beef", 1.0, "plate"),
    ("eggs_dozen", r"\bEggs\b", 1.0, "dozen"),
    ("chicken_kg", r"Chicken", 1.0, "kg"),
    ("lpg_cylinder", r"\bLPG\b", 1.0, "cylinder"),
]

# Approximate fallback values. These are NOT live-verified prices.
PBS_SNAPSHOT = {
    "milk_l": 220,
    "sugar_kg": 142,
    "tea_cup": 70,
    "potato_kg": 70,
    "onion_kg": 150,
    "tomato_kg": 137,
    "oil_litre": 623,
    "daal_plate": 195,
    "beef_plate": 339,
}

SNAPSHOT_LABEL = "fallback estimate, not live"
FLOAT_RE = re.compile(r"\d[\d,]*\.\d{2}")


def parse_pbs(text):
    found = {}

    for line in text.splitlines():
        m = re.match(r"^\s*(\d{1,2})\s+(.*)$", line)

        if not m:
            continue

        body = m.group(2)
        vals = [float(x.replace(",", "")) for x in FLOAT_RE.findall(body)]

        if len(vals) < 3:
            continue

        if len(vals) % 3:
            vals = vals[len(vals) % 3:]

        avgs = vals[1::3]

        for key, pat, mult, unit in PBS_ITEMS:
            if re.search(pat, body, re.I):
                found.setdefault(key, []).extend(avgs)

    book = {}

    for key, pat, mult, unit in PBS_ITEMS:
        vs = sorted(v for v in found.get(key, []) if v > 0)

        if vs:
            n = len(vs)

            med = (
                vs[n // 2]
                if n % 2
                else (vs[n // 2 - 1] + vs[n // 2]) / 2
            )

            book[key] = {
                "price": max(1, round(med * mult)),
                "unit": unit,
                "live": True,
            }

    return book


def fallback_book():
    return {
        k: {
            "price": v,
            "unit": next(u for kk, _, _, u in PBS_ITEMS if kk == k),
            "live": False,
        }
        for k, v in PBS_SNAPSHOT.items()
    }


def fetch_pbs():
    today = datetime.date.today()
    d = today

    while d.weekday() != 3:
        d -= datetime.timedelta(days=1)

    for w in range(8):
        dd = d - datetime.timedelta(days=7 * w)

        for name in (
            f"Annex_{dd:%d.%m.%Y}.pdf",
            f"Annex_{dd:%d.%m}.pdf",
        ):
            url = PBS_BASE + name

            try:
                r = requests.get(
                    url,
                    timeout=30,
                    headers={"User-Agent": "Mozilla/5.0"},
                )

                if r.status_code != 200 or not r.content.startswith(b"%PDF"):
                    continue

                pdf = OUT / "pbs.pdf"
                pdf.write_bytes(r.content)

                txt = subprocess.run(
                    ["pdftotext", "-layout", str(pdf), "-"],
                    capture_output=True,
                    text=True,
                    timeout=60,
                ).stdout

                book = parse_pbs(txt)

                if len(book) >= 4:
                    log(f"[pbs] {name}: {len(book)} items fetched")

                    return book, f"{dd:%d %b %Y}", True, url

            except Exception as e:
                log("[pbs] error:", name, repr(e))

    log("[pbs] live fetch failed; using fallback estimates")

    return fallback_book(), SNAPSHOT_LABEL, False, None


# ============================================================================
# 2. Gemini helpers
# ============================================================================

class GeminiFatal(RuntimeError):
    pass


def gemini(prompt, system=None, as_json=False, ground=False, temperature=0.8):
    key = os.environ["GEMINI_API_KEY"]

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent"
    )

    body = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": prompt}],
            }
        ],
        "generationConfig": {
            "temperature": temperature,
        },
    }

    if system:
        body["systemInstruction"] = {
            "parts": [{"text": system}],
        }

    if ground:
        body["tools"] = [{"google_search": {}}]

    elif as_json:
        body["generationConfig"]["responseMimeType"] = "application/json"

    last = None

    for attempt in range(4):
        try:
            r = requests.post(
                url,
                headers={
                    "x-goog-api-key": key,
                    "Content-Type": "application/json",
                },
                json=body,
                timeout=180,
            )

            if r.status_code in (429, 500, 502, 503, 504):
                last = f"HTTP {r.status_code}"
                time.sleep(8 * (attempt + 1))
                continue

            if r.status_code in (400, 401, 403, 404):
                raise GeminiFatal(
                    f"Gemini HTTP {r.status_code}: {r.text[:300]}"
                )

            r.raise_for_status()

            cand = r.json()["candidates"][0]

            result_text = "".join(
                p.get("text", "")
                for p in cand["content"]["parts"]
            )

            sources = []

            for c in cand.get(
                "groundingMetadata", {}
            ).get("groundingChunks", []):

                web = c.get("web", {})

                if web.get("uri"):
                    sources.append({
                        "title": web.get("title", ""),
                        "uri": web["uri"],
                    })

            return result_text.strip(), sources

        except GeminiFatal:
            raise

        except Exception as e:
            last = repr(e)
            time.sleep(5 * (attempt + 1))

    raise RuntimeError(f"Gemini failed: {last}")


def parse_json(text):
    text = re.sub(
        r"^```(?:json)?|```$",
        "",
        text.strip(),
        flags=re.M,
    ).strip()

    return json.loads(text)


def resolve_sources(srcs, limit=5):
    out = []
    seen = set()

    for s in srcs or []:
        uri = s.get("uri")

        if not uri or uri in seen:
            continue

        seen.add(uri)
        final = uri

        try:
            r = requests.get(
                uri,
                allow_redirects=True,
                stream=True,
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0"},
            )

            final = r.url or uri
            r.close()

        except Exception:
            pass

        out.append({
            "title": s.get("title") or final,
            "url": final,
            "grounding_uri": uri,
        })

        if len(out) >= limit:
            break

    return out


def rates_note(pbs_ok, label):
    # No PBS/fallback label is displayed in the video.
    return ""


def build_description(story, pbs_ok, label, pbs_url, sources):
    desc = (story.get("description") or "").strip()

    if pbs_ok:
        desc += (
            f"\n\nQeematein: Pakistan Bureau of Statistics (PBS) "
            f"ke haftawar rates ({label}), live fetch. "
            "Baqi cheezein andaza hain."
        )

    else:
        desc += (
            "\n\nNote: PBS live rates available nahi thay. "
            "Is video mein kuch qeematein built-in approximate "
            "estimates se li gayi hain; ye live ya verified "
            "current PBS prices nahi hain. Baqi kharche bhi andazay hain."
        )

    desc += (
        "\nYe sirf maloomat ke liye hai, mali ya karobari mashwara nahi. "
        "Asal kamai jagah, mehnat aur mausam par munhasir hai."
    )

    lines = []

    if pbs_ok and pbs_url:
        lines.append(
            f"PBS weekly price annex ({label}): {pbs_url}"
        )

    for s in (sources or [])[:4]:
        lines.append(f"{s['title']}: {s['url']}")

    if lines:
        desc += "\n\nSources (research):\n" + "\n".join(lines)

    desc += "\n\n#Shorts #BusinessIdeas #Pakistan #Urdu"

    return desc


# ============================================================================
# 3. Business pool + model generation
# ============================================================================

BUSINESSES = [
    ("Nukkad ki chai ka thela", "thela", "cup", "road", "night", "CHAI"),
    ("Samosa pakora ka thela", "thela", "plate", "bazaar", "evening", "SAMOSA PAKORA"),
    ("Gol gappay ka thela", "thela", "plate", "school", "day", "GOL GAPPAY"),
    ("Anda paratha nashta ka thela", "thela", "roti", "road", "day", "ANDA PARATHA"),
    ("Chana chaat ka thela", "thela", "plate", "park", "evening", "CHANA CHAAT"),
    ("Burger ka thela", "thela", "burger", "busstop", "night", "BURGER"),
    ("Bun kabab ka thela", "thela", "burger", "bazaar", "evening", "BUN KABAB"),
    ("Fruit chaat ka thela", "thela", "fruit", "park", "day", "FRUIT CHAAT"),
    ("Daal chawal plate ka thela", "thela", "plate", "highway", "day", "DAAL CHAWAL"),
    ("Kulfi falooda ka thela", "thela", "glass", "park", "night", "KULFI"),
    ("Bhutta ka thela", "thela", "corn", "road", "evening", "BHUTTA"),
    ("Dahi bhalla papri chaat ka thela", "thela", "plate", "bazaar", "day", "DAHI BHALLA"),
    ("Moongphali chanay ka thela", "thela", "bag", "park", "evening", "MOONGPHALI"),
    ("Sabzi ka thela", "thela", "veg", "bazaar", "day", "SABZI"),
    ("Mausmi phal ka thela", "thela", "fruit", "road", "day", "PHAL"),
    ("Ubley anday ka thela", "thela", "egg", "busstop", "day", "ANDAY"),
    ("Seekh kabab BBQ ka thela", "thela", "meat", "road", "night", "BBQ"),
    ("Haleem ka stall", "stall", "plate", "bazaar", "evening", "HALEEM"),
    ("Ganne ke ras ki thari", "stall", "glass", "road", "day", "GANNE KA RAS"),
    ("Fresh juice corner", "stall", "glass", "bazaar", "day", "FRESH JUICE"),
    ("Shawarma stall", "stall", "burger", "busstop", "night", "SHAWARMA"),
    ("Sharbat nimbu pani ka stall", "stall", "glass", "highway", "day", "SHARBAT"),
    ("Pani ki bottle aur cold drink ka stall", "stall", "bottle", "school", "day", "COLD DRINK"),
    ("Pakora jalebi ka stall", "stall", "plate", "bazaar", "evening", "JALEBI"),
    ("Paan ka khokha", "stall", "tea", "road", "night", "PAAN"),
    ("Tandoor par naan roti ki dukaan", "dukaan", "roti", "bazaar", "evening", "NAAN"),
    ("Lassi ki dukaan", "dukaan", "glass", "bazaar", "day", "LASSI"),
    ("Mobile repair ki chhoti dukaan", "dukaan", "phone", "bazaar", "day", "MOBILE REPAIR"),
    ("Easyload aur sim ki dukaan", "dukaan", "phone", "road", "day", "EASYLOAD"),
    ("Gents barber ki dukaan", "dukaan", "scissors", "road", "day", "BARBER"),
    ("Darzi (tailor) ki dukaan", "dukaan", "scissors", "bazaar", "day", "TAILOR"),
    ("Doodh dahi ki dukaan", "dukaan", "milk", "road", "evening", "DOODH DAHI"),
    ("Kiryana general store", "dukaan", "box", "road", "day", "GENERAL STORE"),
    ("Tyre puncture ki dukaan", "dukaan", "wheel", "highway", "day", "PUNCTURE"),
    ("Photocopy aur printing ki dukaan", "dukaan", "paper", "school", "day", "PHOTOCOPY"),
]

assert len(BUSINESSES) == 35

PRODUCT_ICONS = [
    "cup", "glass", "plate", "roti", "burger", "fruit", "phone",
    "scissors", "bag", "milk", "egg", "veg", "meat", "bottle",
    "corn", "wheel", "paper", "box", "tea",
]

HOOK_STYLES = [
    "Maan lo/Farz karo se shuru",
    "Hairat wala sawal",
    "Galat fehmi se shuru",
    "Salary wala vs thele wala comparison",
    "Seedha chunauti",
    "Rozmarrah scene se shuru",
]

BANNED = [
    "guaranteed", "guarantee", "pakka munafa", "100% profit",
    "risk free", "risk-free", "یقینی منافع", "گارنٹی", "ڈبل پیسے",
]


def pick_business(hist):
    used = [u.get("topic") for u in hist["used"]]

    left = [
        b for b in BUSINESSES
        if b[0] not in used
    ] or BUSINESSES

    biz = random.choice(left)
    # Keep the regular format focused enough for a sub-60-second Short.
    # Startup payback is intentionally excluded from this short format.
    mode = "daily_profit"

    return biz, mode


def book_is_live(book):
    return any(v.get("live") for v in book.values())


def book_text(book):
    return json.dumps({
        k: f"Rs {v['price']} per {v['unit']}"
        for k, v in book.items()
    }, ensure_ascii=False)


MODEL_SYSTEM = """Tum Pakistan ke street-business ka sakht, imandar analyst ho.
Tum sirf andaze (inputs) dete ho; hisaab Python karega.
Haqeeqat pasand raho: best-case nahi, aam darmiyani din ka andaza.
Jahan PRICE BOOK me cheez ho wahan us ka ref key use karo."""


def model_prompt(biz, mode, book, notes, feedback=""):
    return f"""BUSINESS: {biz[0]} (shop style: {biz[1]}, product: {biz[2]})
MODE: {mode}

PRICE BOOK (Rs):
{book_text(book)}

RESEARCH NOTES:
{notes}

{('PICHLI GALTIYAN, theek karo: ' + feedback) if feedback else ''}

Sirf JSON do:
{{
 "business_ur": "urdu script mein naam",
 "business_roman": "Roman Urdu mein naam",
 "unit_ur": "bikne wali ek cheez Urdu script mein",
 "unit_roman": "same Roman mein",
 "shop": "thela|dukaan|stall",
 "product_icon": "{'|'.join(PRODUCT_ICONS)}",
 "sell_price": 100,
 "units_per_day": 100,
 "cost_lines": [
  {{
   "name_ur":"urdu",
   "name_roman":"roman",
   "icon":"valid icon",
   "ref":"PRICE BOOK key ya null",
   "buy_price":100,
   "buy_unit":"kg",
   "units_per_buy":10
  }}
 ],
 "fixed_daily": [
  {{
   "name_ur":"urdu",
   "name_roman":"roman",
   "icon":"house|person|bolt|box",
   "amount":100
  }}
 ],
 "days_per_month": 26,
 "setup_items": []
}}

Rules:
- cost_lines 3 se 5 hon.
- fixed_daily 1 se 3 hon.
- units_per_buy haqeeqat par mabni hon.
- Material ka total kharcha bikri qeemat ke 5% se 85% ke andar ho.
- Setup items sirf startup_payback mode mein do.
"""


def compute(m, book):
    errs = []

    try:
        sell = int(round(float(m["sell_price"])))
        units = int(round(float(m["units_per_day"])))
        days = int(m.get("days_per_month") or 26)

    except Exception:
        return ["sell_price/units_per_day number nahi"], None

    if not (2 <= sell <= 50000):
        errs.append("sell_price ghair-haqeeqi")

    if not (10 <= units <= 3000):
        errs.append("units_per_day ghair-haqeeqi")

    days = min(30, max(20, days))

    lines = m.get("cost_lines") or []

    if not (3 <= len(lines) <= 5):
        errs.append("cost_lines 3-5 hon")

    out_lines = []

    for cl in lines:
        try:
            ref = cl.get("ref")

            if ref:
                if ref not in book:
                    errs.append(f"ref '{ref}' price book me nahi")
                    continue

                buy = book[ref]["price"]

            else:
                buy = float(cl["buy_price"])

            upb = float(cl["units_per_buy"])

            if upb <= 0 or buy <= 0:
                errs.append("qeemat/units_per_buy > 0 hon")
                continue

            per = max(1, int(round(buy / upb)))

            icon = (
                cl.get("icon")
                if cl.get("icon") in ICON_NAMES
                else "box"
            )

            out_lines.append({
                "name_ur": str(cl["name_ur"])[:24],
                "name_roman": str(cl["name_roman"])[:20],
                "icon": icon,
                "per": per,
            })

        except Exception as e:
            errs.append(f"cost line kharab: {e!r}")

    fixed = []

    for f in (m.get("fixed_daily") or [])[:3]:
        try:
            amt = int(round(float(f["amount"])))

            if amt > 0:
                fixed.append({
                    "name_ur": str(f["name_ur"])[:24],
                    "name_roman": str(f["name_roman"])[:20],
                    "icon": (
                        f.get("icon")
                        if f.get("icon") in ICON_NAMES
                        else "box"
                    ),
                    "value": amt,
                })

        except Exception:
            errs.append("fixed_daily line kharab")

    setup = []

    for s in (m.get("setup_items") or [])[:5]:
        try:
            amt = int(round(float(s["amount"])))

            if amt > 0:
                setup.append({
                    "name_ur": str(s["name_ur"])[:24],
                    "name_roman": str(s["name_roman"])[:20],
                    "icon": (
                        s.get("icon")
                        if s.get("icon") in ICON_NAMES
                        else "box"
                    ),
                    "value": amt,
                })

        except Exception:
            pass

    if errs:
        return errs, None

    unit_cost = sum(l["per"] for l in out_lines)
    unit_profit = sell - unit_cost

    if not (0.05 * sell <= unit_cost <= 0.85 * sell):
        errs.append(
            f"material kharcha {unit_cost} bikri {sell} ke 5%-85% ke andar nahi"
        )

    gross = unit_profit * units
    fixed_total = sum(f["value"] for f in fixed)
    daily = gross - fixed_total

    if daily <= 0:
        errs.append("roz ka munafa zero ya manfi hai")

    if errs:
        return errs, None

    month = daily * days

    calc = {
        "sell": sell,
        "units": units,
        "rev": sell * units,
        "unit_cost": unit_cost,
        "unit_profit": unit_profit,
        "gross": gross,
        "fixed": fixed_total,
        "daily_profit": daily,
        "days": days,
        "month_profit": month,
        "lines": out_lines,
        "fixed_lines": fixed,
        "setup_lines": setup,
        "setup_total": sum(s["value"] for s in setup),
        "payback": 0,
    }

    if calc["setup_total"] and month > 0:
        calc["payback"] = max(
            1,
            math.ceil(calc["setup_total"] / month),
        )

    return [], calc


def qa_model(m, calc, notes):
    prompt = f"""Tum sakht fact-checker ho.
Pakistan ke street business ka model check karo.

MODEL:
{json.dumps(m, ensure_ascii=False)}

COMPUTED:
unit_cost={calc['unit_cost']}
sell={calc['sell']}
daily_profit={calc['daily_profit']}
month_profit={calc['month_profit']}

NOTES:
{notes[:1500]}

Sirf JSON:
{{"ok": true, "issues": []}}
"""

    txt, _ = gemini(
        prompt,
        as_json=True,
        temperature=0.2,
    )

    result = parse_json(txt)

    return bool(result.get("ok")), result.get("issues", [])


def make_model(biz, mode, book):
    try:
        notes, sources = gemini(
            f"Pakistan me '{biz[0]}' ka kaam kaisa chalta hai? "
            "Roz kitne units bikte hain, kya cheezein lagti hain, "
            "ek unit me kitni miqdar, aam qeemat-e-farokht aur "
            "roz ke kharche. Andazon ko andaza likho. Google Search istemal karo.",
            ground=True,
            temperature=0.3,
        )

    except Exception as e:
        log("[research] Search grounding failed:", e)

        notes, sources = gemini(
            f"Pakistan me '{biz[0]}' ka mukhtasar operating hisaab (andaze).",
            temperature=0.3,
        )

    log(
        "[research] sources:",
        [s["title"] for s in sources[:4]] or "none",
    )

    feedback = ""
    last = None

    for attempt in range(1, 5):
        txt, _ = gemini(
            model_prompt(biz, mode, book, notes, feedback),
            system=MODEL_SYSTEM,
            as_json=True,
        )

        try:
            m = parse_json(txt)

        except Exception as e:
            feedback = f"JSON error {e}"
            continue

        m["shop"] = biz[1]

        if m.get("product_icon") not in PRODUCT_ICONS:
            m["product_icon"] = biz[2]

        m["setting"] = biz[3]
        m["tod"] = biz[4]
        m["sign"] = biz[5]

        errs, calc = compute(m, book)

        if errs:
            feedback = "; ".join(errs)
            log(f"[model] attempt {attempt} rejected:", feedback)
            continue

        last = (m, calc)

        ok, issues = qa_model(m, calc, notes)

        log(f"[model-qa] ok={ok} {issues}")

        if ok:
            return m, calc, True, sources

        feedback = "QA: " + "; ".join(issues)

    if last:
        return last[0], last[1], False, sources

    raise RuntimeError(
        "Business model ban nahi saka: " + feedback
    )


# ============================================================================
# 4. Story generation
# ============================================================================

NUM_TOKENS = [
    "sell", "units", "rev", "unit_cost", "unit_profit",
    "gross", "fixed", "daily_profit", "days", "month_profit",
    "setup_total", "payback",
]

TXT_TOKENS = [
    "unit_ur", "unit_roman", "business_ur", "business_roman",
]

STORY_SYSTEM = """Tum Pakistan ke liye professional Pakistani Urdu documentary narrator ho.
Sirf fitri, saaf, aam Pakistani Urdu mein bolo — aisi Urdu jo Pakistan mein roz boli aur foran samjhi jati hai.
Urdu ko English ya Hindi se lafzi tarjuma karke mat likho. Jumlon ki tartib aur lehja fitri Pakistani Urdu wala ho.
Mushkil Farsi/Arabi aur kitabi alfaaz, ghair-zaroori English, Hindi ke ghair-maamooli alfaaz aur banawati dramatic jumle mat use karo.
Narration likhi hui Urdu nahi, bolne wali Urdu lage: mukammal, rawan jumle aur fitri waqfay.
Voiceover Urdu script mein hoga. Screen captions Roman Urdu mein honge.
Roman caption usi Urdu sentence ka seedha Roman Urdu roop ho — English translation ya paraphrase nahi.
Numbers aur amounts voiceover mein Urdu alfaaz mein bolo; caption mein wohi amount Roman Urdu/digits mein dikhao.
Har number aur business detail diye gaye data ke mutabiq hi rehni chahiye."""


def story_prompt(m, calc, mode, hook_style, feedback=""):
    nums = {
        k: calc[k]
        for k in NUM_TOKENS
        if k in calc
    }

    if mode != "startup_payback":
        nums.pop("setup_total", None)
        nums.pop("payback", None)

    return f"""BUSINESS: {m['business_roman']} ({m['business_ur']})
UNIT: {m['unit_roman']} ({m['unit_ur']})
MODE: {mode}

TOKENS:
{json.dumps(nums)}

TEXT TOKENS:
{{unit_ur}} {{unit_roman}} {{business_ur}} {{business_roman}}

HOOK STYLE:
{hook_style}

{('PICHLI GALTIYAN: ' + feedback) if feedback else ''}

Sirf JSON do:
{{
 "title": "Roman Urdu title ending #Shorts",
 "description": "2 jumlay Roman Urdu",
 "tags": ["8 tags"],
 "hook": [
  {{"ur":"Urdu sentence with {{sell}}", "roman":"Roman sentence with {{sell}}"}},
  {{"ur":"Urdu sentence with {{units}}", "roman":"Roman sentence with {{units}}"}}
 ],
 "caveats": [
  {{"ur":"Urdu reality check", "roman":"Roman Urdu", "icon":"clock"}},
  {{"ur":"Urdu reality check", "roman":"Roman Urdu", "icon":"weather"}}
 ],
 "takeaway": {{"ur":"Urdu lesson", "roman":"Short Roman Urdu"}},
 "question": {{"ur":"Urdu question", "roman":"Short Roman Urdu"}}
}}

Rules:
- ur sirf fitri Pakistani Urdu script mein ho; English ya Hindi jumlon ka tarjuma na lage.
- roman sirf Latin letters mein ho aur wohi Urdu sentence Roman Urdu mein likhe; English translation ya paraphrase nahi.
- Har Urdu jumla chhota, mukammal, bolne mein asaan aur aam-fahm ho; 4 se 7 alfaaz behtar hain.
- Puri narration 45 se 52 seconds ke liye likho; filler, repeat aur lambi tamheed nahi.
- Mushkil talaffuz wale lafz ke bajaye asaan, rozmarrah Pakistani Urdu ka lafz chuno.
- Voiceover Urdu script mein aur visible caption Roman Urdu mein lazmi hai.
- Caption mein jitne numbers/amounts hon, wohi voiceover mein bole jayen; koi number badalna ya chhorna nahi.
- Koi wada ya guaranteed profit nahi.
- Koi mashwara nahi.
"""


def validate_story(s, mode):
    errs = []

    if not isinstance(s, dict):
        return ["object nahi"]

    allowed = set(NUM_TOKENS) | set(TXT_TOKENS)

    if mode != "startup_payback":
        allowed -= {"setup_total", "payback"}

    arabic = re.compile(r"[\u0600-\u06FF]")

    hook = s.get("hook") or []

    if len(hook) != 2:
        errs.append("hook me 2 jumlay chahiyen")

    else:
        if "{sell}" not in hook[0].get("ur", ""):
            errs.append("hook[0] Urdu me {sell} chahiye")

        if "{sell}" not in hook[0].get("roman", ""):
            errs.append("hook[0] Roman me {sell} chahiye")

        if "{units}" not in hook[1].get("ur", ""):
            errs.append("hook[1] Urdu me {units} chahiye")

        if "{units}" not in hook[1].get("roman", ""):
            errs.append("hook[1] Roman me {units} chahiye")

    cav = s.get("caveats") or []

    if len(cav) != 2:
        errs.append("caveats 2 chahiyen")

    for k in ("takeaway", "question"):
        if not isinstance(s.get(k), dict):
            errs.append(f"{k} missing")

    beats = (
        list(hook)
        + list(cav)
        + [s.get("takeaway") or {}, s.get("question") or {}]
    )

    for i, b in enumerate(beats):
        ur = str(b.get("ur", ""))
        ro = str(b.get("roman", ""))

        if not arabic.search(ur) or re.search(r"[0-9]", ur):
            errs.append(f"beat {i+1}: Urdu script/digits check")

        if arabic.search(ro) or not ro.strip():
            errs.append(f"beat {i+1}: Roman Urdu check")

        if re.search(
            r"[0-9]",
            re.sub(r"\{\w+\}", "", ro),
        ):
            errs.append(f"beat {i+1}: Roman digits not allowed")

        bad = (tokens_in(ur) | tokens_in(ro)) - allowed

        if bad:
            errs.append(f"beat {i+1}: invalid tokens {sorted(bad)}")

        if len(ur) > 78 or len(ro) > 48:
            errs.append(f"beat {i+1}: too long")

    blob = json.dumps(s, ensure_ascii=False).lower()

    for w in BANNED:
        if w.lower() in blob:
            errs.append(f"mamnoo lafz: {w}")

    if not str(s.get("title", "")).strip():
        errs.append("title missing")

    return errs


def make_story(m, calc, mode):
    feedback = ""

    for attempt in range(1, 5):
        txt, _ = gemini(
            story_prompt(
                m,
                calc,
                mode,
                random.choice(HOOK_STYLES),
                feedback,
            ),
            system=STORY_SYSTEM,
            as_json=True,
            temperature=0.9,
        )

        try:
            s = parse_json(txt)

        except Exception as e:
            feedback = f"JSON error {e}"
            continue

        errs = validate_story(s, mode)

        if errs:
            feedback = "; ".join(errs)
            log(f"[story] attempt {attempt} rejected:", feedback)
            continue

        return s

    raise RuntimeError("Story nahi ban saki: " + feedback)


# ============================================================================
# 5. Scenes
# ============================================================================

T_REV1 = [
    "روزانہ {units} {unit_ur} کی فروخت، اور ایک {unit_ur} کی قیمت {sell} روپے۔",
    "دن بھر میں {units} {unit_ur} کی فروخت، ہر ایک {sell} روپے کا۔",
]

T_REV2 = [
    "تو دن کی کل فروخت بنتی ہے {rev} روپے۔",
    "یعنی دن بھر کی کل بکری {rev} روپے۔",
]

T_COST_INTRO = [
    "لیکن یہ ساری کمائی نہیں ہے۔ ایک {unit_ur} بنانے پر خرچہ بھی آتا ہے۔",
    "مگر رکیں! یہ سارا منافع نہیں۔ ہر {unit_ur} بنانے میں خرچہ لگتا ہے۔",
]

T_COST_LINE = [
    "{name} پر {x} روپے۔",
    "{name} کا خرچہ {x} روپے۔",
    "{name}: ایک {unit_ur} پر {x} روپے۔",
]

T_COST_TOTAL = [
    "یعنی ایک {unit_ur} بنانے کا کل خرچہ {unit_cost} روپے۔",
    "تو ایک {unit_ur} کی کل لاگت {unit_cost} روپے بنتی ہے۔",
]

T_UNIT1 = "ایک {unit_ur} کی قیمت {sell} روپے، اور اس کا خرچہ {unit_cost} روپے۔"
T_UNIT2 = "تو ہر {unit_ur} پر بچت {unit_profit} روپے۔"
T_DAILY1 = "{units} {unit_ur} پر کل بچت {gross} روپے بنتی ہے۔"

T_FIXED = [
    "{name}: روزانہ {x} روپے۔",
    "روزانہ {name} کے {x} روپے۔",
]

T_DAILY_FINAL = [
    "ان سب کے بعد، دن کی اصل کمائی {daily_profit} روپے۔",
    "یعنی روزانہ کی اصل بچت {daily_profit} روپے۔",
]

T_MONTH = "مہینے میں {days} دن کام کریں، تو کمائی تقریباً {month_profit} روپے۔"

T_SETUP_INTRO = "اب شروع کرنے کا ایک بار کا خرچہ دیکھتے ہیں۔"
T_SETUP_LINE = "{name}: {x} روپے۔"
T_SETUP_TOTAL = "کل ابتدائی خرچہ تقریباً {setup_total} روپے۔"
T_PAYBACK = "تو یہ لاگت تقریباً {payback} مہینے میں واپس آ جاتی ہے۔"

T_DISCLAIMER = "یہ حساب جگہ، موسم اور محنت سے بدل سکتا ہے۔"


def build_scenes(m, calc, story, mode, rates_text):
    """Build a compact narration while retaining the existing visual scenes."""
    nums = {k: calc[k] for k in NUM_TOKENS if k in calc}
    texts = {k: m[k] for k in TXT_TOKENS if k in m}
    R = random.choice

    def B(ur, cap, **kw):
        d = {
            "ur": fill(ur, nums, texts, "ur"),
            "caption": fill(cap, nums, texts, "roman"),
        }
        d.update(kw)
        return d

    scenes = []
    h = story["hook"]
    scenes.append({
        "type": "hook",
        "beats": [B(h[0]["ur"], h[0]["roman"]), B(h[1]["ur"], h[1]["roman"])],
    })

    scenes.append({
        "type": "revenue",
        "beats": [
            B("روزانہ {units} {unit_ur}، ہر ایک {sell} روپے کا۔", "Rozana {units} {unit_roman}, har aik Rs {sell} ka."),
            B("کل فروخت {rev} روپے۔", "Kul farokht Rs {rev}."),
        ],
    })

    # Show up to three key input costs; Python still calculates every cost line.
    cost_beats = [B("اب خرچہ نکالتے ہیں۔", "Ab kharcha nikalte hain.")]
    rows = []
    for i, ln in enumerate(calc["lines"][:2]):
        local = dict(nums, x=ln["per"])
        ur = f"{ln['name_ur']}: {{x}} روپے۔"
        cost_beats.append({
            "ur": fill(ur, local, texts, "ur"),
            "caption": f"{ln['name_roman']}: Rs {fmt_num(ln['per'])}",
        })
        rows.append({
            "icon": ln["icon"], "name": ln["name_roman"],
            "value": ln["per"], "beat": i + 1,
        })

    cost_beats.append(B("ایک {unit_ur} کی لاگت {unit_cost} روپے۔", "Aik {unit_roman} ki lagat Rs {unit_cost}."))
    scenes.append({
        "type": "rows", "title": f"1 {m['unit_roman']} ka kharcha",
        "beats": cost_beats, "rows": rows,
        "total_beat": len(cost_beats) - 1,
        "total_label": "1 unit ki total lagat",
        "total_value": calc["unit_cost"], "neg": True,
    })

    scenes.append({
        "type": "unit_profit",
        "beats": [
            B("قیمت {sell}، لاگت {unit_cost} روپے۔", "Qeemat Rs {sell}, lagat Rs {unit_cost}."),
            B("ہر {unit_ur} پر بچت {unit_profit} روپے۔", "Har {unit_roman} par bachat Rs {unit_profit}."),
        ],
    })

    daily_beats = [B(
        "روزانہ مجموعی بچت {gross} روپے۔",
        "Rozana majmooi bachat Rs {gross}.",
        val_from=0, val_to=calc["gross"], label="kul bachat",
    )]
    cur = calc["gross"]
    for f in calc["fixed_lines"][:1]:
        local = dict(nums, x=f["value"])
        ur = f"{f['name_ur']}: {{x}} روپے روزانہ۔"
        nxt = cur - f["value"]
        daily_beats.append({
            "ur": fill(ur, local, texts, "ur"),
            "caption": f"{f['name_roman']}: Rs {fmt_num(f['value'])} rozana",
            "val_from": cur, "val_to": nxt, "label": "baqi bachat",
            "row": {"icon": f["icon"], "name": f["name_roman"], "value": f["value"]},
        })
        cur = nxt

    daily_beats.append(B(
        "تمام خرچوں کے بعد {daily_profit} روپے۔",
        "Tamam kharchon ke baad Rs {daily_profit}.",
        val_from=cur, val_to=calc["daily_profit"],
        label="din ki asal kamai", final=True,
    ))
    scenes.append({"type": "counter", "title": "Ek din ka hisaab", "beats": daily_beats})

    scenes.append({
        "type": "month", "title": "Ek mahine ka hisaab",
        "beats": [B("چھبیس دن میں تقریباً {month_profit} روپے۔", "Chhabbis din mein taqreeban Rs {month_profit}.")],
    })

    cav = story.get("caveats") or []
    reality_beats = []
    if cav:
        c = cav[0]
        reality_beats.append(B(c["ur"], c["roman"], icon=(c.get("icon") if c.get("icon") in ("clock", "weather", "people", "warning") else "warning")))
    if not reality_beats:
        reality_beats.append(B(
            T_DISCLAIMER,
            "Yeh hisaab jagah, mausam aur mehnat se badal sakta hai.",
            icon="warning",
        ))
    scenes.append({"type": "reality", "beats": reality_beats[:1]})

    tk, q = story["takeaway"], story["question"]
    scenes.append({
        "type": "outro",
        "beats": [
            B(q["ur"], q["roman"], kind="question"),
        ],
    })
    return scenes


# ============================================================================
# 6. Urdu voiceover
# ============================================================================

async def _edge(text, path):
    import edge_tts

    await edge_tts.Communicate(
        text,
        VOICE,
        rate=RATE,
        pitch=PITCH,
        volume="+0%",
    ).save(path)


def tts(text, mp3):
    """Use one consistent Pakistani Urdu voice; never silently switch to gTTS."""
    last_error = None
    for attempt in range(3):
        try:
            asyncio.run(_edge(text, mp3))
            if os.path.exists(mp3) and os.path.getsize(mp3) > 1000:
                return
            last_error = RuntimeError("Edge TTS ne khali audio banaya")
        except Exception as e:
            last_error = e
            log("[tts] Edge TTS attempt", attempt + 1, "failed:", repr(e))
        time.sleep(2 * (attempt + 1))

    raise RuntimeError(
        "Pakistani Urdu AsadNeural voice generate nahi hui. "
        "gTTS fallback jaan-boojh kar band hai taake voice consistency rahe. "
        + repr(last_error)
    )


def to_wav(src, dst):
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            src,
            "-ar",
            "44100",
            "-ac",
            "1",
            "-af",
            "highpass=f=75,lowpass=f=11500,acompressor=threshold=-18dB:ratio=2.2:attack=15:release=180,loudnorm=I=-16:TP=-1.5:LRA=11,apad=pad_dur=0.18",
            dst,
        ],
        check=True,
    )


def wav_len(p):
    with wave.open(str(p), "rb") as w:
        return w.getnframes() / w.getframerate()


def build_audio(scenes, demo=False):
    tmp = OUT / "audio"
    tmp.mkdir(parents=True, exist_ok=True)

    wavs = []
    n = 0

    for sc in scenes:
        t = 0.0

        for b in sc["beats"]:
            wav = tmp / f"b{n:03d}.wav"
            mp3 = tmp / f"b{n:03d}.mp3"

            # Demo and normal video both use real Urdu voiceover.
            tts(b["ur"], str(mp3))
            to_wav(str(mp3), str(wav))

            d = wav_len(wav)

            b["start"] = t
            b["dur"] = d

            t += d
            wavs.append(wav)
            n += 1

        sc["dur"] = t

    final = OUT / "voice.wav"

    with wave.open(str(final), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(44100)

        for wv in wavs:
            with wave.open(str(wv), "rb") as r:
                out.writeframes(r.readframes(r.getnframes()))

    return final


# ============================================================================
# 7. Video render
# ============================================================================

def render_video(scenes, audio, ctx, path, pal_idx):
    total = sum(s["dur"] for s in scenes)

    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(audio),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "21",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(path),
    ]

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
    )

    bg = render.make_bg(pal_idx)
    done = 0.0

    for i, sc in enumerate(scenes):
        n = max(
            1,
            int(math.ceil(sc["dur"] * FPS)),
        )

        for f in range(n):
            t = f / FPS

            img = render.render_frame(
                bg,
                sc,
                t,
                ctx,
                (done + t) / total,
            )

            proc.stdin.write(img.tobytes())

        done += sc["dur"]

        log(
            f"[render] {i+1}/{len(scenes)} "
            f"{sc['type']} {sc['dur']:.1f}s"
        )

    proc.stdin.close()

    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")

    log(f"[render] done {path} ({total:.1f}s)")


# ============================================================================
# 8. YouTube upload
# ============================================================================

def have_youtube():
    return all(
        os.environ.get(k)
        for k in (
            "YT_CLIENT_ID",
            "YT_CLIENT_SECRET",
            "YT_REFRESH_TOKEN",
        )
    )


def upload_youtube(path, title, desc, tags, privacy):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=[
            "https://www.googleapis.com/auth/youtube.upload"
        ],
    )

    yt = build(
        "youtube",
        "v3",
        credentials=creds,
        cache_discovery=False,
    )

    body = {
        "snippet": {
            "title": title[:100],
            "description": desc[:4900],
            "tags": tags,
            "categoryId": "27",
            "defaultLanguage": "ur",
            "defaultAudioLanguage": "ur",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    req = yt.videos().insert(
        part="snippet,status",
        body=body,
        media_body=MediaFileUpload(
            str(path),
            mimetype="video/mp4",
            chunksize=-1,
            resumable=True,
        ),
    )

    resp = None

    while resp is None:
        _, resp = req.next_chunk()

    log(
        "[youtube] uploaded",
        resp["id"],
        "requested:",
        privacy,
        "| actual:",
        resp.get("status", {}).get("privacyStatus"),
    )

    return resp["id"]


# ============================================================================
# 9. Demo data
# ============================================================================

DEMO_MODEL = {
    "business_ur": "نکڑ والی چائے کا ٹھیلا",
    "business_roman": "Nukkad ki chai ka thela",
    "unit_ur": "کپ",
    "unit_roman": "cup",
    "shop": "thela",
    "product_icon": "cup",
    "setting": "road",
    "tod": "night",
    "sign": "CHAI",
    "sell_price": 60,
    "units_per_day": 120,
    "days_per_month": 26,

    "cost_lines": [
        {
            "name_ur": "دودھ",
            "name_roman": "Doodh",
            "icon": "milk",
            "ref": "milk_l",
            "units_per_buy": 10,
        },
        {
            "name_ur": "چائے کی پتی",
            "name_roman": "Chai patti",
            "icon": "tea",
            "ref": None,
            "buy_price": 1800,
            "buy_unit": "kg",
            "units_per_buy": 250,
        },
        {
            "name_ur": "چینی",
            "name_roman": "Cheeni",
            "icon": "sugar",
            "ref": "sugar_kg",
            "units_per_buy": 120,
        },
        {
            "name_ur": "گیس",
            "name_roman": "Gas",
            "icon": "gas",
            "ref": None,
            "buy_price": 3300,
            "buy_unit": "cylinder",
            "units_per_buy": 900,
        },
    ],

    "fixed_daily": [
        {
            "name_ur": "جگہ کا کرایہ",
            "name_roman": "Jagah ka kiraya",
            "icon": "house",
            "amount": 500,
        },
        {
            "name_ur": "مددگار",
            "name_roman": "Madadgar",
            "icon": "person",
            "amount": 900,
        },
    ],

    "setup_items": [],
}


DEMO_STORY = {
    "title": "Nukkad ki chai wala din ka kitna bachata hai? #Shorts",

    "description": (
        "Pakistan me chai ke thele ka asaan hisaab "
        "aur rozana kharchay ka andaza."
    ),

    "tags": [
        "chai business",
        "pakistan",
        "street food business",
        "urdu",
        "business idea",
    ],

    "hook": [
        {
            "ur": "ایک {unit_ur} {sell} روپے کا ہے۔",
            "roman": "Aik {unit_roman} Rs {sell} ka hai",
        },
        {
            "ur": "روز {units} {unit_ur} بکیں، تو کتنا بچے گا؟",
            "roman": "Roz {units} {unit_roman}; kitna bachega?",
        },
    ],

    "caveats": [
        {
            "ur": "یہ سارا دن کی لمبی محنت ہے۔",
            "roman": "Poore din ki lambi mehnat",
            "icon": "clock",
        },
        {
            "ur": "موسم اور جگہ کے حساب سے بکری بدلتی رہتی ہے۔",
            "roman": "Mausam aur jagah se bikri badalti hai",
            "icon": "weather",
        },
    ],

    "takeaway": {
        "ur": "اصل بات درست حساب ہے۔",
        "roman": "Asal baat sahi hisaab hai",
    },

    "question": {
        "ur": "آپ کس کاروبار کا حساب دیکھنا چاہیں گے؟",
        "roman": "Agla hisaab kis business ka ho?",
    },
}


# ============================================================================
# 10. History + main
# ============================================================================

def load_hist():
    if HIST.exists():
        try:
            return json.loads(HIST.read_text())
        except Exception:
            pass

    return {"used": []}


def main():
    OUT.mkdir(exist_ok=True)

    demo = (
        os.environ.get("DEMO", "")
        .strip()
        .lower()
        in ("1", "true", "yes")
    )

    hist = load_hist()

    qa_ok = True
    sources = []
    biz_name = "demo"

    if demo:
        log("[demo] sample business, Urdu voiceover, no upload")

        book = fallback_book()

        label = SNAPSHOT_LABEL
        pbs_ok = False
        pbs_url = None

        m = DEMO_MODEL
        story = DEMO_STORY
        mode = "daily_profit"

        errs, calc = compute(m, book)

        if errs:
            raise RuntimeError(
                "Demo calculation failed: " + "; ".join(errs)
            )

    else:
        book, label, pbs_ok, pbs_url = fetch_pbs()

        biz, mode = pick_business(hist)
        biz_name = biz[0]

        log(f"[business] {biz_name} mode={mode}")

        m, calc, qa_ok, sources = make_model(
            biz,
            mode,
            book,
        )

        story = make_story(m, calc, mode)

    scenes = build_scenes(
        m,
        calc,
        story,
        mode,
        rates_note(pbs_ok, label),
    )

    nums = {
        k: calc[k]
        for k in NUM_TOKENS
        if k in calc
    }

    texts = {
        k: m[k]
        for k in TXT_TOKENS
        if k in m
    }

    title = fill(
        story["title"],
        nums,
        texts,
        "roman",
    )

    if "#shorts" not in title.lower():
        title = title[:88] + " #Shorts"

    src_links = (
        resolve_sources(sources)
        if sources
        else []
    )

    script_data = {
        "model": m,
        "calc": calc,
        "title": title,

        "rates": {
            "live": pbs_ok,
            "kind": (
                "pbs_live"
                if pbs_ok
                else "fallback_snapshot_not_verified"
            ),
            "label": label,
            "source_url": pbs_url,
        },

        "qa_passed": qa_ok,
        "grounded": bool(src_links),

        "sources": (
            [
                {
                    "title": f"PBS weekly price annex ({label})",
                    "url": pbs_url,
                    "grounding_uri": None,
                }
            ]
            if pbs_ok and pbs_url
            else []
        ) + src_links,

        "scenes": [
            {
                "type": s["type"],
                "beats": [
                    {
                        k: v
                        for k, v in b.items()
                        if k in ("ur", "caption")
                    }
                    for b in s["beats"]
                ],
            }
            for s in scenes
        ],
    }

    (OUT / "script.json").write_text(
        json.dumps(
            script_data,
            ensure_ascii=False,
            indent=1,
        )
    )

    # Final safety scan of spoken and displayed text.
    blob = json.dumps(
        scenes,
        ensure_ascii=False,
    ).lower()

    for w in BANNED:
        if w.lower() in blob:
            raise RuntimeError(
                "mamnoo lafz mila: " + w
            )

    # Captions must stay Roman Urdu; voiceover remains in Urdu script.
    for scene_index, scene in enumerate(scenes, 1):
        for beat_index, beat in enumerate(scene.get("beats", []), 1):
            spoken = str(beat.get("ur", "")).strip()
            caption = str(beat.get("caption", "")).strip()
            if not spoken or not caption:
                raise RuntimeError(f"Missing voiceover/caption at scene {scene_index}, beat {beat_index}")
            if re.search(r"[\u0600-\u06FF]", caption) or not re.search(r"[A-Za-z]", caption):
                raise RuntimeError(f"Caption must be Roman Urdu at scene {scene_index}, beat {beat_index}")

    # Urdu voiceover in demo and production.
    audio = build_audio(scenes, demo)
    duration = sum(float(sc.get("dur", 0)) for sc in scenes)
    log(f"[audio] narration duration: {duration:.1f}s")
    if duration > MAX_VIDEO_SECONDS:
        raise RuntimeError(
            f"Narration {duration:.1f}s hai; {MAX_VIDEO_SECONDS}s limit cross ho gayi. "
            "Video render nahi ki gayi taake narration beech se cut na ho."
        )

    ctx = {
        "model": m,
        "calc": calc,
        "accent": (226, 70, 60),
        "street": (
            os.environ.get("STREET")
            or m.get("tod")
            or "evening"
        ),
        "setting": (
            os.environ.get("SETTING")
            or m.get("setting")
            or "road"
        ),
    }

    video = OUT / "video.mp4"

    render_video(
        scenes,
        audio,
        ctx,
        video,
        pal_idx=sum(
            map(ord, m["business_roman"])
        ) % 5,
    )

    # Demo stops here. It never uploads.
    if demo:
        log("[demo] complete: out/video.mp4")
        return

    if not have_youtube():
        log(
            "[youtube] keys nahi mile: "
            "video sirf artifact me (out/video.mp4)"
        )
        return

    # Failed QA means no upload.
    if not qa_ok:
        log(
            "[safety] QA pass nahi hua -> upload skipped"
        )
        return

    # PBS fallback alone does NOT force private upload.
    privacy = (
        os.environ.get("PRIVACY") or "public"
    ).strip().lower()

    if privacy not in ("public", "private", "unlisted"):
        privacy = "public"

    desc = build_description(
        story,
        pbs_ok,
        label,
        pbs_url,
        src_links,
    )

    vid = upload_youtube(
        video,
        title,
        desc,
        story.get("tags", [])[:10],
        privacy,
    )

    hist["used"].append({
        "date": datetime.date.today().isoformat(),
        "topic": biz_name,
        "mode": mode,
        "title": title,
        "video_id": vid,
        "privacy": privacy,
        "rates_live": pbs_ok,
    })

    hist["used"] = hist["used"][-300:]

    HIST.write_text(
        json.dumps(
            hist,
            ensure_ascii=False,
            indent=1,
        )
    )


if __name__ == "__main__":
    try:
        main()

    except Exception as e:
        log("FATAL:", repr(e))
        sys.exit(1)
