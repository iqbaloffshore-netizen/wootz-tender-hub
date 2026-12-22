#!/usr/bin/env python3
"""
Wootz Solutions — Daily Public Tender Awards & Order-Win Fetcher
Pure Python 3 standard library (zero pip installs required).

Fetches public news/RSS order-win announcements across:
  - Broad "any one to anyone" Indian awards
  - Steel / TMT / Structural Fabrication / PEB
  - 8 PMC / EPCM Consultants (EIL, MECON, Toyo, tkUhde, Worley, Aker, Siemens Energy, Technip)
  - 5 Major EPC / Steel Buyers (L&T Hydrocarbon, Tata Projects, JSW Steel, AM/NS, Afcons)
  - 10 Railway authorities (3 focused query groups: Zonal incl. NWR, PSUs incl. MahaRail, EPC & Miral)
  - 1 Aviation authority (Airports Authority of India / AAI & airport EPC)
  - Fire & VESDA (Rs 1+ — core systems + all 12 brands)
  - Dangote & Africa (Indian winners)
  - Middle East / Gulf (UAE, Saudi, Qatar, Oman)

Strictly skips scrap auctions and Telegram integrations.
Never invents client/winner names from ambiguous headlines; marks auto rows "Verify in Source".
"""

import datetime
import email.utils
import hashlib
import html
import json
import os
import pathlib
import random
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

OUT_FILE = pathlib.Path("data.json")
MAX_ITEMS = 800
MAX_PER_QUERY = 30
LOOKBACK_DAYS = int(os.environ.get("LOOKBACK_DAYS", "3"))
DELAY_MIN_SEC = 2.0
DELAY_MAX_SEC = 3.2

# Focused query groups (split carefully because Google News RSS caps each query at 100 items)
SEARCH_GROUPS = [
    {
        "region": "India",
        "mode": "steel",
        "sector": "General Award",
        "query": '("bags order" OR "wins order" OR "awarded contract" OR "Letter of Award" OR "LOA" OR "L1 bidder") India',
    },
    {
        "region": "India",
        "mode": "steel",
        "sector": "Infra / Bridges / Roads",
        "query": '("structural steel" OR "steel structure" OR "PEB" OR "TMT" OR "fabrication" OR "steel girder") ("order" OR "contract" OR "LOA" OR "tender" OR "awarded") India',
    },
    {
        "region": "India",
        "mode": "steel",
        "sector": "Refinery / EPCM",
        "query": '("EIL" OR "Engineers India" OR "MECON" OR "Toyo Engineering" OR "thyssenkrupp Uhde" OR "Worley" OR "Aker Solutions" OR "Siemens Energy" OR "Technip Energies") ("contract" OR "order" OR "EPC" OR "EPCM" OR "PMC" OR "award" OR "tender")',
    },
    {
        "region": "India",
        "mode": "steel",
        "sector": "Infra / Bridges / Roads",
        "query": '("L&T Hydrocarbon" OR "Larsen & Toubro" OR "Tata Projects" OR "JSW Steel" OR "AM/NS India" OR "Afcons") ("bags" OR "wins" OR "order" OR "contract" OR "awarded" OR "LOA")',
    },
    # --- Railway Split 1 of 3: Zonal Railways (explicitly includes NWR!) ---
    {
        "region": "India",
        "mode": "steel",
        "sector": "Railway",
        "query": '("North Western Railway" OR "NWR" OR "Western Railway" OR "Central Railway") ("bags" OR "wins" OR "awarded" OR "L1" OR "LOA" OR "tender" OR "bridge" OR "EPC")',
    },
    # --- Railway Split 2 of 3: Railway PSUs & JVs (explicitly includes MahaRail!) ---
    {
        "region": "India",
        "mode": "steel",
        "sector": "Railway",
        "query": '("RVNL" OR "Rail Vikas Nigam" OR "MRVC" OR "Mumbai Railway Vikas" OR "MRIDC" OR "MahaRail" OR "DFCCIL" OR "Dedicated Freight Corridor") ("bags" OR "wins" OR "awarded" OR "L1" OR "LOA" OR "tender")',
    },
    # --- Railway Split 3 of 3: Railway EPC PSUs + Miral Infrastructure ---
    {
        "region": "India",
        "mode": "steel",
        "sector": "Railway",
        "query": '("RITES" OR "IRCON" OR "IPRCL" OR "Indian Port Rail" OR "Miral Infrastructure") ("bags" OR "wins" OR "awarded" OR "L1" OR "LOA" OR "tender" OR "order")',
    },
    # --- Aviation: AAI & Airport EPC ---
    {
        "region": "India",
        "mode": "steel",
        "sector": "Aviation",
        "query": '("Airports Authority of India" OR "AAI" OR "airport terminal" OR "greenfield airport") ("contract" OR "LOA" OR "L1" OR "awarded" OR "EPC" OR "order" OR "tender") India',
    },
    # --- Fire & VESDA (Rs 1+): Systems ---
    {
        "region": "India",
        "mode": "fire",
        "sector": "Fire & Safety",
        "query": '("fire alarm" OR "fire sprinkler" OR "smoke detector" OR "smoke alarm" OR "VESDA" OR "fire suppression" OR "clean agent") ("order" OR "contract" OR "tender" OR "awarded" OR "AMC") India',
    },
    # --- Fire & VESDA (Rs 1+): All 12 Verified Brands ---
    {
        "region": "India",
        "mode": "fire",
        "sector": "Fire & Safety",
        "query": '("Nitin Fire" OR "Tyco" OR "Johnson Controls" OR "Siemens Fire" OR "Honeywell" OR "Ceasefire" OR "Ravel Electronics" OR "Agni Devices" OR "Safex Fire" OR "NewAge Fire" OR "Gunnebo" OR "Minimax" OR "Zenith Fire") ("order" OR "contract" OR "tender" OR "awarded" OR "PO") India',
    },
    # --- Dangote & Africa ---
    {
        "region": "Dangote & Africa",
        "mode": "steel",
        "sector": "Refinery / EPCM",
        "query": '("Dangote" OR "Africa" OR "Nigeria" OR "Kenya" OR "Ethiopia" OR "Uganda") ("Indian" OR "EIL" OR "L&T" OR "KEC" OR "Kalpataru" OR "Afcons" OR "BHEL" OR "Texmaco" OR "GPT" OR "Kirloskar") ("order" OR "contract" OR "award" OR "refinery")',
    },
    # --- Middle East / Gulf ---
    {
        "region": "Middle East / Gulf",
        "mode": "steel",
        "sector": "Refinery / EPCM",
        "query": '("UAE" OR "Saudi" OR "Qatar" OR "Oman") ("L&T" OR "KEC" OR "Kalpataru" OR "EIL" OR "Afcons" OR "Tata Projects" OR "NBCC" OR "Indian") ("contract" OR "order" OR "LOA" OR "awarded")',
    },
]

# Explicitly exclude scrap auctions and unrelated noise
EXCLUDE_TERMS = [
    "scrap auction",
    "e-auction of scrap",
    "sale of scrap",
    "condemned scrap",
    "ferrous scrap",
    "non-ferrous scrap",
    "telegram",
    "stock tip",
    "share price target",
    "buy call",
    "multibagger",
]

CRORE_RE = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?)\s*(?:crore|cr\.?)\b", re.I)
LAKH_RE = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?)\s*(?:lakh|lac)s?\b", re.I)
THOUSAND_RE = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?)\s*(?:thousand|k)\b", re.I)
PLAIN_INR_RE = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]{4,}(?:\.\d+)?)\b", re.I)
FX_RE = re.compile(r"(\$|USD\s*|€|EUR\s*|ZAR\s*)([\d,]+(?:\.\d+)?)\s*(billion|million|bn|m|b)?\b", re.I)

TAG_RULES = {
    "TMT": ["tmt", "rebar", "reinforcement bar", "thermo mechanically"],
    "Raw Steel": ["structural steel", "steel girder", "steel plate", "steel structure", "transmission tower"],
    "Fabrication": ["fabricat", "pipe rack", "peb", "shed", "truss", "fob", "foot over bridge", "rob", "bridge"],
    "PEB/Cladding": ["peb", "pre-engineered", "cladding", "roofing"],
    "VESDA": ["vesda", "aspirating smoke", "very early smoke"],
    "Fire Alarm": ["fire alarm", "smoke detector", "smoke alarm", "heat detector", "addressable panel"],
    "Sprinkler": ["sprinkler", "hydrant", "fire fighting", "firefighting"],
    "Gas Suppression": ["suppression", "clean agent", "fm200", "fm-200", "novec", "co2 flooding", "gas flooding"],
    "AMC": ["amc", "annual maintenance", "maintenance contract", "hydrotesting"],
}

ENTITY_WATCH = [
    "North Western Railway", "NWR", "Western Railway", "Central Railway",
    "RVNL", "Rail Vikas Nigam", "MRVC", "Mumbai Railway Vikas",
    "MRIDC", "MahaRail", "RITES", "IRCON", "DFCCIL", "Dedicated Freight Corridor",
    "IPRCL", "Indian Port Rail", "Miral Infrastructure", "AAI", "Airports Authority",
    "EIL", "Engineers India", "MECON", "Toyo Engineering", "thyssenkrupp Uhde",
    "Worley", "Aker Solutions", "Siemens Energy", "Technip Energies",
    "L&T", "Tata Projects", "JSW Steel", "AM/NS", "Afcons", "BHEL", "KEC", "Kalpataru",
    "Nitin Fire", "Tyco", "Johnson Controls", "Siemens Fire", "Honeywell",
    "Ceasefire", "Ravel", "Agni Devices", "Safex", "NewAge", "Gunnebo", "Minimax", "Zenith Fire",
    "Dangote", "HPCL", "BPCL", "IOCL", "ONGC", "GAIL", "SAIL", "Petronet",
]

MMR_WEST_RE = re.compile(
    r"\b(mumbai|navi mumbai|thane|mmr|kurla|bhiwandi|vashi|airoli|ghansoli|kanjurmarg|vikhroli|andheri|sion|bkc|pune|nashik|nagpur|raigad|dolvi|gujarat|bharuch|ahmedabad|hazira|vadodara|surat|rajkot|godhra|maharashtra)\b",
    re.I,
)


def clean_text(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = re.sub(r"<[^>]+>", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def is_excluded(text: str) -> bool:
    low = text.lower()
    return any(term in low for term in EXCLUDE_TERMS)


def parse_value(text: str):
    m = CRORE_RE.search(text)
    if m:
        num = float(m.group(1).replace(",", ""))
        return f"₹{num:g} Cr", round(num, 4), True

    m = LAKH_RE.search(text)
    if m:
        num = float(m.group(1).replace(",", ""))
        return f"₹{num:g} Lakh", round(num / 100.0, 6), True

    m = THOUSAND_RE.search(text)
    if m:
        num = float(m.group(1).replace(",", ""))
        return f"₹{num:g} K", round(num / 10000.0, 6), True

    m = PLAIN_INR_RE.search(text)
    if m:
        num = float(m.group(1).replace(",", ""))
        if num >= 1:
            return f"₹{num:,.0f}", round(num / 1e7, 6), True

    m = FX_RE.search(text)
    if m:
        unit = (m.group(3) or "").strip()
        raw_val = f"{m.group(1).strip()}{m.group(2)}{(' ' + unit) if unit else ''}"
        return raw_val, 0.0, False

    return "Refer Source", 0.0, False


def detect_tags(text: str):
    low = text.lower()
    tags = [tag for tag, kws in TAG_RULES.items() if any(k in low for k in kws)]
    return tags or ["General Tender"]


def detect_entities(text: str):
    low = text.lower()
    hits = []
    for name in ENTITY_WATCH:
        if name.lower() in low and name not in hits:
            hits.append(name)
    return hits[:6]


def detect_mode(default_mode: str, tags: list, entities: list) -> str:
    fire_markers = {"VESDA", "Fire Alarm", "Sprinkler", "Gas Suppression"}
    fire_brands = {
        "Nitin Fire", "Tyco", "Johnson Controls", "Siemens Fire", "Honeywell",
        "Ceasefire", "Ravel", "Agni Devices", "Safex", "NewAge", "Gunnebo", "Minimax", "Zenith Fire",
    }
    if default_mode == "fire" or any(t in fire_markers for t in tags) or any(e in fire_brands for e in entities):
        return "fire"
    return "steel"


def detect_sector(default_sector: str, mode: str, text: str) -> str:
    low = text.lower()
    if mode == "fire":
        return "Fire & Safety"
    if any(k in low for k in ["railway", "rvnl", "mrvc", "mridc", "maharail", "rites", "ircon", "dfccil", "iprcl", "nwr"]):
        return "Railway"
    if any(k in low for k in ["aai", "airports authority", "airport terminal", "greenfield airport"]):
        return "Aviation"
    if any(k in low for k in ["refinery", "petrochem", "lng", "oil & gas", "epcm", "dangote", "eil", "mecon", "technip", "toyo", "uhde"]):
        return "Refinery / EPCM"
    return default_sector


def detect_fit(mode: str, tags: list) -> str:
    if mode == "fire" or any(t in tags for t in ["Fabrication", "PEB/Cladding", "VESDA"]):
        return "Very High"
    if any(t in tags for t in ["TMT", "Raw Steel", "Fire Alarm", "Sprinkler"]):
        return "High"
    return "Medium"


def detect_stage(title: str) -> str:
    low = title.lower()
    if re.search(r"\bl[- ]?1\b|lowest bidder", low):
        return "L1 Declared"
    if any(k in low for k in ["tender", "rfq", "nit", "eoi", "bids invited"]):
        return "Open / Recent Tender"
    return "Auto-Detected Award"


def parse_date(pub_date: str) -> str:
    try:
        dt = email.utils.parsedate_to_datetime(pub_date)
        return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def normalize_title_key(title: str) -> str:
    return re.sub(r"\W+", "", (title or "").lower())[:72]


def make_item_id(link: str, title: str) -> str:
    seed = (link or title).strip().encode("utf-8")
    return "auto-" + hashlib.sha1(seed).hexdigest()[:12]


def fetch_rss(query: str, lookback_days: int = LOOKBACK_DAYS):
    url = (
        "https://news.google.com/rss/search?q="
        + urllib.parse.quote(f"{query} when:{lookback_days}d")
        + "&hl=en-IN&gl=IN&ceid=IN:en"
    )
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; WootzTenderHubBot/2.0; +https://github.com)",
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=22) as resp:
        raw = resp.read()
    root = ET.fromstring(raw)
    return root.findall("./channel/item")


def load_existing(path: pathlib.Path):
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            return payload
        return payload.get("items", [])
    except Exception as exc:
        print(f"[WARN] Could not parse existing {path}: {exc}")
        return []


def parse_rss_items(entries, grp: dict, seen_ids: set, seen_titles: set):
    found = []
    for entry in entries[:MAX_PER_QUERY]:
        raw_title = clean_text(entry.findtext("title", ""))
        link = (entry.findtext("link") or "").strip()
        pub = entry.findtext("pubDate", "")
        desc = clean_text(entry.findtext("description", ""))
        source_el = entry.find("source")
        source_name = clean_text(source_el.text) if source_el is not None else "Public News RSS"

        # Strip trailing " - Publisher Name" appended by Google News RSS
        title = re.sub(r"\s+-\s+[^-]{2,60}$", "", raw_title).strip() or raw_title
        combined = f"{title} {desc}"

        if not title or is_excluded(combined):
            continue

        item_id = make_item_id(link, title)
        norm_key = normalize_title_key(title)
        if item_id in seen_ids or norm_key in seen_titles:
            continue

        value_text, value_cr, value_known = parse_value(combined)
        tags = detect_tags(combined)
        entities = detect_entities(combined)
        mode = detect_mode(grp["mode"], tags, entities)
        sector = detect_sector(grp["sector"], mode, combined)
        date_str = parse_date(pub)
        region = grp["region"]
        mmr_hit = bool(MMR_WEST_RE.search(combined))
        if region == "India" and mmr_hit:
            region = "Mumbai / West"

        found.append({
            "id": item_id,
            "date": date_str,
            "mode": mode,
            "title": title,
            "client": "Verify in Source (Auto-Fetched)",
            "clientVerified": False,
            "winner": "Verify in Source (Auto-Fetched)",
            "consultant": source_name,
            "matchedEntities": entities,
            "region": region,
            "buyerSector": sector,
            "mmrPriority": bool(re.search(r"\b(mumbai|navi mumbai|thane|mmr|kurla|vashi|airoli|ghansoli|bhiwandi|raigad|dolvi|pune)\b", combined, re.I)),
            "location": region,
            "valueText": value_text,
            "valueCr": value_cr,
            "valueKnown": value_known,
            "timeline": "Refer Source",
            "stage": detect_stage(title),
            "steelFit": detect_fit(mode, tags),
            "supplyTags": tags,
            "scope": desc if desc and desc != title else title,
            "exclusions": "Auto-fetched headline — open source link to verify exact awarding client, winner, BOQ & exclusions.",
            "wootzAngle": (
                "Open source notice, run X-Ray search for Fire/VESDA/Procurement Lead, and log matching lead to CRM."
                if mode == "fire"
                else "Open source notice, run X-Ray search for Purchase/Project Head, and evaluate TMT/Fabrication/PEB supply angle."
            ),
            "sourceUrl": link,
            "autoFetched": True,
        })
        seen_ids.add(item_id)
        seen_titles.add(norm_key)
    return found


def write_json_atomic(path: pathlib.Path, payload: dict):
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def main():
    existing = load_existing(OUT_FILE)
    seen_ids = {item.get("id") for item in existing if item.get("id")}
    seen_titles = {normalize_title_key(item.get("title", "")) for item in existing if item.get("title")}
    added = []

    print(f"Starting Wootz daily sweep | Lookback: {LOOKBACK_DAYS}d | Queries: {len(SEARCH_GROUPS)}")

    for idx, grp in enumerate(SEARCH_GROUPS):
        if idx > 0:
            sleep_s = round(random.uniform(DELAY_MIN_SEC, DELAY_MAX_SEC), 2)
            time.sleep(sleep_s)
        try:
            entries = fetch_rss(grp["query"], LOOKBACK_DAYS)
            grp_new = parse_rss_items(entries, grp, seen_ids, seen_titles)
            added.extend(grp_new)
            print(f"  [{idx + 1:02d}/{len(SEARCH_GROUPS):02d}] {grp['sector']} ({grp['region']}): {len(entries)} raw, +{len(grp_new)} new")
        except Exception as exc:
            print(f"  [WARN] Query {idx + 1} failed ({grp['sector']}): {exc}")

    merged = sorted(added + existing, key=lambda x: (x.get("date", ""), x.get("id", "")), reverse=True)[:MAX_ITEMS]
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_ist = now_utc + datetime.timedelta(hours=5, minutes=30)

    output = {
        "schemaVersion": "2.0",
        "lastUpdated": now_ist.strftime("%d %b %Y, %I:%M %p IST"),
        "lastUpdatedUtc": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
        "lookbackDays": LOOKBACK_DAYS,
        "newThisRun": len(added),
        "total": len(merged),
        "items": merged,
    }
    write_json_atomic(OUT_FILE, output)
    print(f"Done. +{len(added)} new items saved. Total items in {OUT_FILE}: {len(merged)}")


if __name__ == "__main__":
    main()
