import json
import os
import re
import time
import unicodedata
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin, urlparse, unquote, quote_plus

import requests
from bs4 import BeautifulSoup

PHT = timezone(timedelta(hours=8))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

REMOVED_PLATFORMS = {"audius", "hearthis"}
REMOVED_DOMAINS = ("audius.co", "hearthis.at")

NEW_RELEASE_DAYS = 30
MAX_TRACK_SECONDS = 720  # Skip 15-90 min DJ mixtapes; keep singles/edits under 12 min
MAX_CRATE_SIZE = 1500

# Base Hypeddit & Droploud sources (all provide Free Download gates)
HTML_SOURCES = [
    # --- TOP 100 & NEW RELEASES (ALL GENRES) ---
    {
        "platform": "Hypeddit",
        "genre": "Chart",
        "url": "https://hypeddit.com/charts/downloads",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Hypeddit",
        "genre": "Chart",
        "url": "https://hypeddit.com/newreleases/genre/all",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": True,
    },
    {
        "platform": "Droploud",
        "genre": "Chart",
        "url": "https://droploud.com/charts",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Droploud",
        "genre": "Chart",
        "url": "https://droploud.com/charts?page=2",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    # --- HYPEDDIT R&B & HIP-HOP (TOP 100 + NEW RELEASES) ---
    {
        "platform": "Hypeddit",
        "genre": "Hip-Hop",
        "url": "https://hypeddit.com/charts/downloads/genre/hip-hop",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Hypeddit",
        "genre": "Hip-Hop",
        "url": "https://hypeddit.com/newreleases/genre/hip-hop",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": True,
    },
    {
        "platform": "Hypeddit",
        "genre": "R&B",
        "url": "https://hypeddit.com/charts/downloads/genre/funk-rb",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Hypeddit",
        "genre": "R&B",
        "url": "https://hypeddit.com/newreleases/genre/funk-rb",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": True,
    },
    # --- HYPEDDIT DANCEHALL, DUBSTEP, TRAP, AFRO HOUSE, BASS ---
    {
        "platform": "Hypeddit",
        "genre": "Dancehall",
        "url": "https://hypeddit.com/charts/downloads/genre/dancehall",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Hypeddit",
        "genre": "Dancehall",
        "url": "https://hypeddit.com/newreleases/genre/dancehall",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": True,
    },
    {
        "platform": "Hypeddit",
        "genre": "Dubstep",
        "url": "https://hypeddit.com/charts/downloads/genre/dubstep",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Hypeddit",
        "genre": "Dubstep",
        "url": "https://hypeddit.com/newreleases/genre/dubstep",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": True,
    },
    {
        "platform": "Hypeddit",
        "genre": "Trap",
        "url": "https://hypeddit.com/charts/downloads/genre/trap",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Hypeddit",
        "genre": "Trap",
        "url": "https://hypeddit.com/newreleases/genre/trap",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": True,
    },
    {
        "platform": "Hypeddit",
        "genre": "Afro House",
        "url": "https://hypeddit.com/charts/downloads/genre/afro-house",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Hypeddit",
        "genre": "Afro House",
        "url": "https://hypeddit.com/newreleases/genre/afro-house",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": True,
    },
    {
        "platform": "Hypeddit",
        "genre": "Bass",
        "url": "https://hypeddit.com/charts/downloads/genre/bass",
        "strict_filter": True,
        "is_top100": True,
        "is_new_release": False,
    },
    # --- DROPLOUD HIP-HOP, DANCEHALL CROSSOVER, DUBSTEP, TRAP, AFRO HOUSE ---
    # (Droploud R&B genre URL is auto-discovered from /charts at runtime + fallbacks)
    {
        "platform": "Droploud",
        "genre": "Hip-Hop",
        "url": "https://droploud.com/genre/hip-hop-rap",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Droploud",
        "genre": "Hip-Hop",
        "url": "https://droploud.com/genre/hip-hop-rap?page=2",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Droploud",
        "genre": "Dancehall",
        "url": "https://droploud.com/genre/latin-reggaeton",
        "strict_filter": True,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Droploud",
        "genre": "Dubstep",
        "url": "https://droploud.com/genre/dubstep",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Droploud",
        "genre": "Trap",
        "url": "https://droploud.com/genre/trap",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Droploud",
        "genre": "Afro House",
        "url": "https://droploud.com/genre/afro-house",
        "strict_filter": False,
        "is_top100": True,
        "is_new_release": False,
    },
    {
        "platform": "Droploud",
        "genre": "Discover",
        "url": "https://droploud.com/discover",
        "strict_filter": False,
        "is_top100": False,
        "is_new_release": True,
    },
]

CURRENT_YEAR = datetime.now(PHT).year

SOUNDCLOUD_SEARCH_QUERIES = [
    {"genre": "R&B", "query": "r&b free download"},
    {"genre": "R&B", "query": f"rnb edit flip free download {CURRENT_YEAR}"},
    {"genre": "Hip-Hop", "query": "hip hop free download"},
    {"genre": "Hip-Hop", "query": f"hip hop edit flip free download {CURRENT_YEAR}"},
    {"genre": "Hip-Hop", "query": "rap remix bootleg free download"},
    {"genre": "Dancehall", "query": "dancehall free download"},
    {"genre": "Dancehall", "query": "dancehall flip bootleg free download"},
    {"genre": "Dubstep", "query": "dubstep flip free download"},
    {"genre": "Trap", "query": "trap edit free download"},
    {"genre": "Afro House", "query": "afro house remix free download"},
]

# Only verified free-download gates (Audius & Hearthis excluded)
FREE_GATE_DOMAINS = (
    "hypeddit.com",
    "droploud.com",
    "toneden.io",
    "theartistunion.com",
    "hive.co",
    "pumpyoursound.com",
    "click.dj",
    "fanlink.to",
    "fanlink.tv",
    "bandcamp.com",
    "submithub.com",
    "dropbox.com",
    "drive.google.com",
    "mediafire.com",
)

EDIT_KEYWORDS = re.compile(
    r"\b(flip|edit|bootleg|vip|remix|rework|mashup|refix|redrum|blend|transition)\b",
    re.I,
)
GENRE_KEYWORDS = re.compile(
    r"\b(r\s*&\s*b|rnb|r'n'b|neo\s*soul|trapsoul|hip[\s-]?hop|rap|boom[\s-]?bap|"
    r"dancehall|riddim|bashment|moombahton|dembow|dubstep|trap|"
    r"afro\s*house|afrotech|afro-tech|bass)\b",
    re.I,
)

GENERIC_GENRES = {"Chart", "Discover", "New Releases", "Top 100", "Other", ""}

AUDIO_EXT_RE = re.compile(r"\.(mp3|wav|flac|aiff|aif|m4a|aac|ogg|alac|wma)$", re.I)
LEADING_META_RE = re.compile(r"^(?:\d{1,3}(?:\s*bpm)?|\d{1,2}[abm])[\s._-]+", re.I)

STOP_WORDS = {
    "extended", "original", "mix", "radio", "clean", "dirty", "intro", "outro",
    "short", "club", "instrumental", "acapella", "free", "download", "dl",
    "320", "320kbps", "kbps", "master", "mastered", "hq", "explicit",
    "feat", "ft", "featuring", "vs", "and", "the", "a", "an", "of", "in", "on",
    "out", "now", "hypeddit", "droploud", "soundcloud", "sc", "bpm",
    "official", "audio", "video", "premiere", "release", "version", "ver",
}

REMIX_MODIFIERS = {"flip", "bootleg", "vip", "remix", "rework", "mashup", "refix", "redrum", "blend"}

SC_RESERVED_USERS = {
    "login", "signup", "connect", "oauth", "you", "settings", "stream",
    "search", "popular", "people", "stations", "pro", "go", "imprint",
    "docs", "terms-of-use", "privacy", "cookies", "hypeddit", "droploud",
    "pages", "upload", "charts", "discover", "jobs", "press", "mobile",
    "downloads", "terms-of-service",
}
SC_RESERVED_TRACKS = {
    "sets", "tracks", "reposts", "likes", "following", "followers",
    "albums", "popular-tracks", "spotlight", "comments", "recommended",
}

MONTH_MAP = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}

DROPLOUD_GENRE_LABELS = [
    (re.compile(r"\br\s*&\s*b\b|\brnb\b|\bsoul\b", re.I), "R&B"),
    (re.compile(r"\bhip[\s-]?hop\b|\brap\b", re.I), "Hip-Hop"),
    (re.compile(r"\bdancehall\b|\bbashment\b|\bmoombahton\b|\bdembow\b", re.I), "Dancehall"),
    (re.compile(r"\bafro\s*house\b|\bafrotech\b|\bafro-tech\b", re.I), "Afro House"),
    (re.compile(r"\bdubstep\b|\briddim\b", re.I), "Dubstep"),
    (re.compile(r"\btrap\b", re.I), "Trap"),
    (re.compile(r"\buk\s*garage\b|\bbass\s*house\b|\btech\s*house\b|\bdeep\s*house\b|\bhouse\b", re.I), "House"),
    (re.compile(r"\bdance\s*/\s*pop\b|\bpop\b|\bdisco\b|\bnu\s*disco\b", re.I), "Pop / Dance"),
    (re.compile(r"\bhard\s*techno\b|\bmelodic\s*techno\b|\btechno\b|\btrance\b", re.I), "Techno"),
    (re.compile(r"\bindie\s*dance\b|\belectronic\b|\bedm\b", re.I), "EDM"),
]

DROPLOUD_NOISE = {
    "free dl", "free download", "no change", "dubstep", "trap", "afro house",
    "house", "tech house", "deep house", "bass house", "future house",
    "download", "latin / reggaeton", "hip hop / rap", "r&b", "rnb", "soul",
    "dance / pop", "uk garage", "hard techno", "techno", "melodic techno",
    "indie dance", "disco / nu disco", "edm", "electronic", "trance",
    "dj tools", "dancehall", "pop", "rock", "filter to soundcloud",
}


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def fold_ascii(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return nfkd.encode("ascii", "ignore").decode("ascii")


def is_removed_track(track: dict) -> bool:
    plat = (track.get("platform") or "").strip().lower()
    if plat in REMOVED_PLATFORMS:
        return True
    if track.get("downloadable", True) is False:
        return True
    for field in ("url", "download_url", "preview_url"):
        val = (track.get(field) or "").lower()
        if any(dom in val for dom in REMOVED_DOMAINS):
            return True
    return False


def detect_genre(text: str, fallback_genre: str) -> str:
    if re.search(r"\b(r\s*&\s*b|rnb|r'n'b|neo\s*soul|trapsoul|slow\s*jam)\b", text, re.I):
        return "R&B"
    if re.search(r"\b(hip[\s-]?hop|hiphop|boom[\s-]?bap|boombap|east\s*coast|west\s*coast|drill|rap)\b", text, re.I):
        return "Hip-Hop"
    if re.search(r"\b(dancehall|bashment|moombahton|dembow)\b", text, re.I):
        return "Dancehall"
    if re.search(r"\b(dubstep|riddim)\b", text, re.I):
        return "Dubstep"
    if re.search(r"\btrap\b", text, re.I):
        return "Trap"
    if re.search(r"\b(afro\s*house|afrotech|afro-tech)\b", text, re.I):
        return "Afro House"
    for pat, label in DROPLOUD_GENRE_LABELS:
        if fallback_genre in GENERIC_GENRES and pat.search(text):
            return label
    return "Top 100" if fallback_genre in GENERIC_GENRES else fallback_genre


def parse_release_info(raw_text: str, now_pht: datetime) -> dict:
    """Extracts release date (e.g. '29 DEC \'26' or '2w ago') and checks if within NEW_RELEASE_DAYS."""
    info = {}
    if not raw_text:
        return info

    # 1. Explicit date like "29 DEC '26" or "02 JAN 2027"
    m_date = re.search(
        r"\b(\d{1,2})\s+(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\s+'?(\d{2,4})\b",
        raw_text,
        re.I,
    )
    if m_date:
        day = int(m_date.group(1))
        month = MONTH_MAP[m_date.group(2).upper()]
        yr_raw = int(m_date.group(3))
        year = yr_raw + 2000 if yr_raw < 100 else yr_raw
        try:
            dt = datetime(year, month, day, tzinfo=PHT)
            age_days = (now_pht - dt).days
            info["release_date"] = dt.strftime("%Y-%m-%d")
            info["release_label"] = f"{day:02d} {m_date.group(2).upper()} '{year % 100:02d}"
            info["is_new_release"] = (-2 <= age_days <= NEW_RELEASE_DAYS)
            return info
        except ValueError:
            pass

    # 2. Relative age like "3d ago", "1w ago", "2mo ago", "5h ago"
    m_rel = re.search(r"\b(\d{1,2})\s*(h|d|w|mo|y)\s*ago\b", raw_text, re.I)
    if m_rel:
        qty = int(m_rel.group(1))
        unit = m_rel.group(2).lower()
        days = 0
        if unit == "h":
            days = 0
        elif unit == "d":
            days = qty
        elif unit == "w":
            days = qty * 7
        elif unit == "mo":
            days = qty * 30
        elif unit == "y":
            days = qty * 365
        dt = now_pht - timedelta(days=days)
        info["release_date"] = dt.strftime("%Y-%m-%d")
        info["release_label"] = f"{qty}{unit} ago"
        info["is_new_release"] = (days <= NEW_RELEASE_DAYS)
        return info

    return info


def tokenize_title(text: str) -> dict:
    s = fold_ascii(clean_text(text))
    s = AUDIO_EXT_RE.sub("", s)
    while True:
        nxt = LEADING_META_RE.sub("", s)
        if nxt == s:
            break
        s = nxt
    s = re.sub(r"\b(radio|short)\s+edit\b", " ", s, flags=re.I)
    s = re.sub(r"\b\d{1,2}[abm]\b", " ", s, flags=re.I)
    s = re.sub(r"\b\d{2,3}\s*bpm\b", " ", s, flags=re.I)
    s = s.lower().replace("&", " ")
    raw_tokens = re.findall(r"[a-z0-9]+", s)

    tokens = set()
    for tok in raw_tokens:
        if tok in STOP_WORDS:
            continue
        if len(tok) == 1 and not tok.isdigit():
            continue
        tokens.add(tok)

    mods = tokens & REMIX_MODIFIERS
    core = tokens - REMIX_MODIFIERS
    flat = "".join(sorted(tokens))
    return {"core": core, "mods": mods, "flat": flat}


def normalize_key(text: str) -> str:
    return tokenize_title(text)["flat"]


def is_owned_track(title: str, owned_profiles: list) -> bool:
    t_info = tokenize_title(title)
    t_core = t_info["core"]
    t_mods = t_info["mods"]
    if not t_core:
        return False

    for o_info in owned_profiles:
        if t_info["flat"] and t_info["flat"] == o_info["flat"]:
            return True
        if t_mods != o_info["mods"]:
            continue
        o_core = o_info["core"]
        if not o_core:
            continue
        common = t_core & o_core
        min_len = min(len(t_core), len(o_core))
        if min_len >= 2 and len(common) >= 2 and (len(common) / min_len) >= 0.80:
            return True
        if min_len == 1 and len(common) == 1 and len(next(iter(common))) >= 6:
            return True

    return False


def is_valid_soundcloud_track(url: str) -> bool:
    try:
        parsed = urlparse(url)
        if "soundcloud.com" not in parsed.netloc.lower():
            return False
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) != 2:
            return False
        user_slug, track_slug = parts[0].lower(), parts[1].lower()
        if user_slug in SC_RESERVED_USERS or track_slug in SC_RESERVED_TRACKS:
            return False
        return True
    except Exception:
        return False


def is_free_gate_url(url: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    try:
        host = urlparse(url).netloc.lower()
        if any(dom in host for dom in REMOVED_DOMAINS):
            return False
        return any(d in host for d in FREE_GATE_DOMAINS)
    except Exception:
        return False


def extract_gate_from_text(text: str) -> str:
    if not text:
        return ""
    for m in re.findall(r"https?://[^\s\x22\x27<>()]+", text):
        cleaned = m.rstrip(".,;:!?")
        if is_free_gate_url(cleaned):
            return cleaned
    return ""


def verify_soundcloud_downloadable(sc_url: str) -> dict:
    """Confirms a SoundCloud track has a native Free Download button ('downloadable': true)
    or an external free download gate link (Hypeddit, Droploud, ToneDen, Bandcamp, etc.)."""
    try:
        resp = requests.get(sc_url, headers=HEADERS, timeout=10)
        if resp.status_code != 200:
            return {"ok": False}
        html = resp.text

        has_native_dl = bool(re.search(r'"downloadable"\s*:\s*true', html))
        downloads_exhausted = bool(re.search(r'"has_downloads_left"\s*:\s*false', html))

        gate_url = ""
        purch_match = re.search(r'"purchase_url"\s*:\s*"(https?:[^"]+)"', html)
        if purch_match:
            candidate = purch_match.group(1).replace("\\u0026", "&").replace("\\/", "/")
            if is_free_gate_url(candidate):
                gate_url = candidate

        if not gate_url:
            gate_url = extract_gate_from_text(html)

        if has_native_dl and not downloads_exhausted:
            return {"ok": True, "download_url": sc_url}
        if gate_url:
            return {"ok": True, "download_url": gate_url}

        return {"ok": False}
    except Exception:
        return {"ok": False}


def discover_extra_genre_sources(existing_urls: set) -> list:
    """Auto-discovers exact R&B and Hip-Hop URLs from Droploud /charts and Hypeddit menus
    so genre slug changes never break scraping."""
    extras = []

    def add_if_new(platform: str, genre: str, url: str, is_top100: bool, is_new_release: bool):
        clean_u = url.split("#")[0].rstrip("/")
        if clean_u not in existing_urls:
            existing_urls.add(clean_u)
            extras.append({
                "platform": platform,
                "genre": genre,
                "url": clean_u,
                "strict_filter": False,
                "is_top100": is_top100,
                "is_new_release": is_new_release,
            })

    # 1. Discover Droploud R&B genre link from /charts
    found_droploud_rnb = False
    try:
        resp = requests.get("https://droploud.com/charts", headers=HEADERS, timeout=14)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                txt = clean_text(a.get_text()).lower()
                if "/genre/" not in href:
                    continue
                if re.search(r"\br\s*&\s*b\b|\brnb\b|r-b|r-and-b", txt + " " + href.lower()):
                    full_url = urljoin("https://droploud.com", href)
                    add_if_new("Droploud", "R&B", full_url, True, False)
                    add_if_new("Droploud", "R&B", full_url + "?page=2", True, False)
                    found_droploud_rnb = True
    except Exception as exc:
        print(f"  Droploud genre discovery skipped: {exc}")

    if not found_droploud_rnb:
        add_if_new("Droploud", "R&B", "https://droploud.com/genre/rnb", True, False)
        add_if_new("Droploud", "R&B", "https://droploud.com/genre/r-b", True, False)

    # 2. Discover Hypeddit R&B / Hip-Hop-R&B / Soul genre links from /charts/downloads
    try:
        resp = requests.get("https://hypeddit.com/charts/downloads", headers=HEADERS, timeout=14)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                txt = clean_text(a.get_text()).lower()
                if "/genre/" not in href:
                    continue
                full_url = urljoin("https://hypeddit.com", href)
                if "/charts/downloads/genre/" in href or "/newreleases/genre/" in href:
                    is_nr = "/newreleases/" in href
                    if re.search(r"hip[\s-]?hop.*r\s*&\s*b|hip-hop-rb|hip-hop-r-b", txt + " " + href.lower()):
                        add_if_new("Hypeddit", "Hip-Hop", full_url, True, is_nr)
                    elif re.search(r"\br\s*&\s*b\b|\brnb\b|funk-rb|r-b|\bsoul\b", txt + " " + href.lower()):
                        add_if_new("Hypeddit", "R&B", full_url, True, is_nr)
    except Exception as exc:
        print(f"  Hypeddit genre discovery skipped: {exc}")

    return extras


def fetch_preview_info(gate_url: str) -> dict:
    try:
        resp = requests.get(gate_url, headers=HEADERS, timeout=10)
        if resp.status_code != 200:
            return {}
        html = resp.text
        soup = BeautifulSoup(html, "html.parser")

        for iframe in soup.find_all("iframe", src=True):
            src = iframe["src"]
            if "w.soundcloud.com/player" in src:
                m = re.search(r"[?&]url=([^&]+)", src)
                if m:
                    sc_url = unquote(m.group(1)).split("?")[0]
                    if is_valid_soundcloud_track(sc_url):
                        return {"preview_type": "soundcloud", "preview_url": sc_url}

        for a in soup.find_all("a", href=True):
            href = a["href"].strip().split("?")[0]
            if is_valid_soundcloud_track(href):
                return {"preview_type": "soundcloud", "preview_url": href}

        sc_matches = re.findall(
            r"https?://(?:www\.|m\.)?soundcloud\.com/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+",
            html,
        )
        for sc_url in sc_matches:
            if is_valid_soundcloud_track(sc_url):
                return {"preview_type": "soundcloud", "preview_url": sc_url}

        og_audio = (
            soup.find("meta", attrs={"property": "og:audio"})
            or soup.find("meta", attrs={"name": "og:audio"})
        )
        if og_audio and og_audio.get("content", "").startswith("http"):
            return {"preview_type": "audio", "preview_url": og_audio["content"].strip()}

        for audio_tag in soup.find_all(["audio", "source"], src=True):
            src = urljoin(gate_url, audio_tag["src"].strip())
            if src.startswith("http"):
                return {"preview_type": "audio", "preview_url": src}

        sp_match = re.search(r"https?://open\.spotify\.com/(?:embed/)?track/([a-zA-Z0-9]{22})", html)
        if sp_match:
            track_id = sp_match.group(1)
            return {
                "preview_type": "spotify",
                "preview_url": f"https://open.spotify.com/embed/track/{track_id}?theme=0",
            }

        yt_match = re.search(
            r"https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([a-zA-Z0-9_-]{11})",
            html,
        )
        if yt_match:
            vid_id = yt_match.group(1)
            return {
                "preview_type": "youtube",
                "preview_url": f"https://www.youtube.com/embed/{vid_id}?autoplay=1",
            }

    except Exception as exc:
        print(f"    Preview lookup skipped for {gate_url}: {exc}")

    return {}


def load_existing(path: str = "tracks.json") -> list:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            tracks = data.get("tracks", [])
            cleaned = [t for t in tracks if not is_removed_track(t)]
            removed_count = len(tracks) - len(cleaned)
            if removed_count:
                print(f"Purged {removed_count} Audius/Hearthis/non-downloadable tracks from tracks.json")
            return cleaned
    except Exception as exc:
        print(f"Warning: could not read existing {path}: {exc}")
        return []


def load_owned_profiles(path: str = "owned_tracks.json") -> list:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            raw_list = data.get("tracks", []) if isinstance(data, dict) else data
            profiles = []
            seen_flats = set()
            for item in raw_list:
                name = item.get("title", "") if isinstance(item, dict) else str(item)
                info = tokenize_title(name)
                if info["core"] and info["flat"] not in seen_flats:
                    seen_flats.add(info["flat"])
                    profiles.append(info)
            return profiles
    except Exception as exc:
        print(f"Warning: could not read {path}: {exc}")
        return []


def parse_hypeddit(
    soup: BeautifulSoup,
    base_url: str,
    default_genre: str,
    is_top100: bool,
    is_new_release: bool,
    now_pht: datetime,
) -> list:
    found = []
    seen_local = set()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if "/track/" not in href:
            continue
        full_url = urljoin(base_url, href).split("?")[0]
        if full_url in seen_local:
            continue

        container = a.find_parent(["li", "div", "article"]) or a
        raw_lines = [clean_text(x) for x in container.stripped_strings]
        raw_joined = " ".join(raw_lines)

        # Extract chart rank (#01 .. #100) if present
        chart_rank = None
        for line in raw_lines:
            rm = re.match(r"^#?(\d{1,3})$", line)
            if rm:
                val = int(rm.group(1))
                if 1 <= val <= 100:
                    chart_rank = val
                    break

        # Check strictly standalone NEW badge tokens (avoid matching words like "New Gold")
        has_new_badge = any(line.lower() in {"new", "*new"} for line in raw_lines)
        rel_info = parse_release_info(raw_joined, now_pht)

        noise = {
            "get this track", "play", "download", "free download", "promoted",
            "share", "copy link", "play on spotify", "save on spotify",
            "listen now", "new", "*new",
        }
        lines = [
            line for line in raw_lines
            if line.lower() not in noise
            and not re.match(r"^#?\d+$", line)
            and not re.match(r"^\d+:\d+$", line)
            and not line.lower().startswith("genre:")
            and not line.lower().startswith("length:")
        ]

        link_text = clean_text(a.get_text())
        if link_text and link_text.lower() not in noise and len(link_text) > 2:
            title_candidate = link_text
        elif lines:
            title_candidate = " - ".join(lines[:2]) if len(lines) >= 2 else lines[0]
        else:
            continue

        if len(title_candidate) < 3 or len(title_candidate) > 140:
            continue

        # Infer genre hint from container metadata if scraping all-genre charts
        genre_hint = default_genre
        if default_genre in GENERIC_GENRES:
            gm = re.search(
                r"genre:\s*([A-Za-z0-9 &/\-]+?)(?=\s+length:|\s+\d+:\d+|$)",
                raw_joined,
                re.I,
            )
            if gm:
                genre_hint = detect_genre(gm.group(1), default_genre)

        seen_local.add(full_url)
        entry = {
            "title": title_candidate,
            "url": full_url,
            "download_url": full_url,
            "platform": "Hypeddit",
            "genre": genre_hint,
            "downloadable": True,
            "is_top100": is_top100 or (chart_rank is not None),
            "is_new_release": is_new_release or has_new_badge or bool(rel_info.get("is_new_release")),
        }
        if chart_rank is not None:
            entry["chart_rank"] = chart_rank
        if rel_info.get("release_date"):
            entry["release_date"] = rel_info["release_date"]
        if rel_info.get("release_label"):
            entry["release_label"] = rel_info["release_label"]
        found.append(entry)

    return found


def parse_droploud(
    soup: BeautifulSoup,
    base_url: str,
    default_genre: str,
    is_top100: bool,
    is_new_release: bool,
    now_pht: datetime,
) -> list:
    found = []
    seen_local = set()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if "/track/" not in href:
            continue
        full_url = urljoin(base_url, href).split("?")[0]
        if full_url in seen_local:
            continue

        container = a.find_parent(["li", "div", "article", "tr"]) or a
        raw_lines = [clean_text(x) for x in container.stripped_strings]
        raw_joined = " ".join(raw_lines)

        # Extract rank (01..100)
        chart_rank = None
        for line in raw_lines:
            rm = re.match(r"^#?(\d{1,2}|100)\.?$", line)
            if rm:
                val = int(rm.group(1))
                if 1 <= val <= 100:
                    chart_rank = val
                    break

        rel_info = parse_release_info(raw_joined, now_pht)

        # Detect genre printed inside Droploud row on mixed charts/discover pages
        row_genre = default_genre
        if default_genre in GENERIC_GENRES:
            for pat, label in DROPLOUD_GENRE_LABELS:
                if pat.search(raw_joined):
                    row_genre = label
                    break

        lines = [
            line for line in raw_lines
            if line.lower() not in DROPLOUD_NOISE
            and not re.match(r"^#?\d+\.?$", line)
            and not re.match(r"^(up|down)\s*\d+$", line, re.I)
            and not re.match(r"^\d{1,2}\s+[A-Z]{3}\s+'?\d{2,4}$", line, re.I)
            and not re.match(r"^\d{1,2}\s*(h|d|w|mo|y)\s*ago$", line, re.I)
            and line != "—"
        ]

        link_text = clean_text(a.get_text())
        if link_text and link_text.lower() not in DROPLOUD_NOISE and len(link_text) > 2:
            title_candidate = link_text
        elif lines:
            title_candidate = lines[0]
        else:
            continue

        if len(title_candidate) < 3 or len(title_candidate) > 140:
            continue

        seen_local.add(full_url)
        entry = {
            "title": title_candidate,
            "url": full_url,
            "download_url": full_url,
            "platform": "Droploud",
            "genre": row_genre,
            "downloadable": True,
            "is_top100": is_top100 or (chart_rank is not None),
            "is_new_release": is_new_release or bool(rel_info.get("is_new_release")),
        }
        if chart_rank is not None:
            entry["chart_rank"] = chart_rank
        if rel_info.get("release_date"):
            entry["release_date"] = rel_info["release_date"]
        if rel_info.get("release_label"):
            entry["release_label"] = rel_info["release_label"]
        found.append(entry)

    return found


def scrape_soundcloud_search(query: str, default_genre: str, now_pht: datetime) -> list:
    found = []
    search_url = f"https://soundcloud.com/search/sounds?q={quote_plus(query)}"
    print(f"Scanning SoundCloud Free DLs ({default_genre}): {search_url}")
    try:
        resp = requests.get(search_url, headers=HEADERS, timeout=16)
        if resp.status_code != 200:
            print(f"  SoundCloud skipped (HTTP {resp.status_code})")
            return found

        html = resp.text
        soup = BeautifulSoup(html, "html.parser")
        seen_local = set()

        hyd_match = re.search(r"window\.__sc_hydration\s*=\s*(\[.*?\]);</script>", html, re.S)
        if hyd_match:
            try:
                hyd_data = json.loads(hyd_match.group(1))
                for block in hyd_data:
                    data = block.get("data")
                    collection = data.get("collection", []) if isinstance(data, dict) else []
                    for item in collection:
                        if not isinstance(item, dict):
                            continue
                        permalink = item.get("permalink_url", "").split("?")[0]
                        title_text = clean_text(item.get("title", ""))
                        duration_ms = item.get("duration") or 0
                        if duration_ms and (duration_ms / 1000.0) > MAX_TRACK_SECONDS:
                            continue
                        if not is_valid_soundcloud_track(permalink) or permalink in seen_local:
                            continue
                        if not title_text or len(title_text) < 3:
                            continue

                        has_native_dl = (
                            bool(item.get("downloadable"))
                            and (item.get("has_downloads_left") is not False)
                        )
                        purchase_url = (item.get("purchase_url") or "").strip()
                        desc_gate = extract_gate_from_text(item.get("description") or "")

                        if has_native_dl:
                            dl_target = permalink
                        elif is_free_gate_url(purchase_url):
                            dl_target = purchase_url
                        elif desc_gate:
                            dl_target = desc_gate
                        else:
                            continue

                        artist = clean_text((item.get("user") or {}).get("username", ""))
                        display_title = (
                            f"{artist} - {title_text}"
                            if artist and artist.lower() not in title_text.lower()
                            else title_text
                        )

                        created_at = (item.get("created_at") or "").strip()
                        release_date = ""
                        release_label = ""
                        is_new = False
                        if created_at:
                            try:
                                dt = datetime.fromisoformat(created_at.replace("Z", "+00:00")).astimezone(PHT)
                                release_date = dt.strftime("%Y-%m-%d")
                                release_label = dt.strftime("%d %b '%y").upper()
                                is_new = (now_pht - dt).days <= NEW_RELEASE_DAYS
                            except ValueError:
                                pass

                        seen_local.add(permalink)
                        entry = {
                            "title": display_title[:140],
                            "url": permalink,
                            "download_url": dl_target,
                            "platform": "SoundCloud",
                            "genre": default_genre,
                            "preview_type": "soundcloud",
                            "preview_url": permalink,
                            "preview_checked": True,
                            "downloadable": True,
                            "is_top100": False,
                            "is_new_release": is_new,
                        }
                        if release_date:
                            entry["release_date"] = release_date
                        if release_label:
                            entry["release_label"] = release_label
                        found.append(entry)
            except Exception:
                pass

        if not found:
            ssr_candidates = []
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                full_url = urljoin("https://soundcloud.com", href).split("?")[0]
                if not is_valid_soundcloud_track(full_url) or full_url in seen_local:
                    continue
                title_text = clean_text(a.get_text())
                if not title_text or len(title_text) < 3 or len(title_text) > 140:
                    continue
                seen_local.add(full_url)
                ssr_candidates.append((title_text, full_url))

            for title_text, full_url in ssr_candidates[:8]:
                check = verify_soundcloud_downloadable(full_url)
                if check.get("ok"):
                    found.append({
                        "title": title_text,
                        "url": full_url,
                        "download_url": check.get("download_url", full_url),
                        "platform": "SoundCloud",
                        "genre": default_genre,
                        "preview_type": "soundcloud",
                        "preview_url": full_url,
                        "preview_checked": True,
                        "downloadable": True,
                        "is_top100": False,
                        "is_new_release": False,
                    })
                time.sleep(0.25)

        print(f"  Found {len(found)} verified free-download SoundCloud tracks")
    except Exception as exc:
        print(f"  Error scanning SoundCloud ({query}): {exc}")

    return found


def main():
    owned_profiles = load_owned_profiles("owned_tracks.json")
    print(f"Loaded {len(owned_profiles)} owned local tracks from owned_tracks.json")

    existing_tracks = load_existing("tracks.json")
    by_url = {}
    by_key = {}
    for t in existing_tracks:
        t["is_duplicate"] = is_owned_track(t.get("title", ""), owned_profiles)
        u = t.get("url", "").rstrip("/")
        k = normalize_key(t.get("title", ""))
        if u:
            by_url[u] = t
        if k:
            by_key[k] = t

    now_pht = datetime.now(PHT)
    timestamp_label = now_pht.strftime("%b %d, %I:%M %p PHT")
    iso_now = now_pht.isoformat()

    new_tracks = []
    preview_lookups = 0
    MAX_PREVIEW_LOOKUPS = 60

    def register_candidates(candidates: list, strict: bool = False):
        nonlocal preview_lookups
        for item in candidates:
            if not item.get("downloadable", False) or is_removed_track(item):
                continue

            title = item["title"]
            t_url = item["url"].rstrip("/")
            t_key = normalize_key(title)
            if not t_key:
                continue

            is_edit = bool(EDIT_KEYWORDS.search(title))
            matches_genre_kw = bool(GENRE_KEYWORDS.search(title))
            detected_genre = detect_genre(title, item["genre"])

            # Refresh Top 100 / New Release / Release Date metadata on already-known tracks
            existing = by_url.get(t_url) or by_key.get(t_key)
            if existing is not None:
                if item.get("is_top100"):
                    existing["is_top100"] = True
                if item.get("is_new_release"):
                    existing["is_new_release"] = True
                if item.get("chart_rank") is not None:
                    prev_rank = existing.get("chart_rank")
                    if prev_rank is None or item["chart_rank"] < prev_rank:
                        existing["chart_rank"] = item["chart_rank"]
                if item.get("release_date") and not existing.get("release_date"):
                    existing["release_date"] = item["release_date"]
                if item.get("release_label") and not existing.get("release_label"):
                    existing["release_label"] = item["release_label"]
                if existing.get("genre") in GENERIC_GENRES and detected_genre not in GENERIC_GENRES:
                    existing["genre"] = detected_genre
                continue

            if strict and not (is_edit or matches_genre_kw):
                continue

            preview = {}
            if item.get("preview_url"):
                preview = {
                    "preview_type": item.get("preview_type", "audio"),
                    "preview_url": item["preview_url"],
                    "preview_checked": True,
                }
            elif preview_lookups < MAX_PREVIEW_LOOKUPS:
                preview = fetch_preview_info(t_url)
                preview_lookups += 1
                time.sleep(0.2)

            track_entry = {
                "id": t_key[:24] + "_" + str(int(now_pht.timestamp())),
                "title": title,
                "url": t_url,
                "download_url": item.get("download_url") or t_url,
                "platform": item["platform"],
                "genre": detected_genre,
                "is_edit": is_edit,
                "is_duplicate": is_owned_track(title, owned_profiles),
                "is_top100": bool(item.get("is_top100", False)),
                "is_new_release": bool(item.get("is_new_release", False)),
                "downloadable": True,
                "found_at": timestamp_label,
                "found_iso": iso_now,
            }
            if item.get("chart_rank") is not None:
                track_entry["chart_rank"] = item["chart_rank"]
            if item.get("release_date"):
                track_entry["release_date"] = item["release_date"]
            if item.get("release_label"):
                track_entry["release_label"] = item["release_label"]
            track_entry.update(preview)

            by_url[t_url] = track_entry
            by_key[t_key] = track_entry
            new_tracks.append(track_entry)

    # Assemble source list + dynamically discovered R&B/Hip-Hop genre URLs
    source_urls = {s["url"].rstrip("/") for s in HTML_SOURCES}
    all_sources = list(HTML_SOURCES) + discover_extra_genre_sources(source_urls)

    # 1. Hypeddit & Droploud (Free Download gates, Top 100 charts, New Releases)
    for src in all_sources:
        url = src["url"]
        platform = src["platform"]
        genre = src["genre"]
        strict = src["strict_filter"]
        is_top100 = src.get("is_top100", False)
        is_new_release = src.get("is_new_release", False)

        print(f"Scanning {platform} ({genre}): {url}")
        try:
            resp = requests.get(url, headers=HEADERS, timeout=18)
            if resp.status_code != 200:
                print(f"  Skipped (HTTP {resp.status_code})")
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            if platform == "Hypeddit":
                items = parse_hypeddit(soup, url, genre, is_top100, is_new_release, now_pht)
            else:
                items = parse_droploud(soup, url, genre, is_top100, is_new_release, now_pht)
            print(f"  Found {len(items)} raw candidates")
            register_candidates(items, strict=strict)
        except Exception as exc:
            print(f"  Error scanning {url}: {exc}")

        time.sleep(0.5)

    # 2. SoundCloud (Strictly tracks with native Free Download button or external Free DL gate)
    for sc in SOUNDCLOUD_SEARCH_QUERIES:
        items = scrape_soundcloud_search(sc["query"], sc["genre"], now_pht)
        register_candidates(items, strict=False)
        time.sleep(0.5)

    # Backfill missing previews on older tracks
    for t in existing_tracks:
        if preview_lookups >= MAX_PREVIEW_LOOKUPS:
            break
        if not t.get("preview_checked"):
            preview = fetch_preview_info(t.get("url", ""))
            t["preview_checked"] = True
            t.update(preview)
            preview_lookups += 1
            time.sleep(0.2)

    print(f"Total brand-new downloadable tracks added: {len(new_tracks)}")

    combined = (new_tracks + existing_tracks)[:MAX_CRATE_SIZE]

    output = {
        "last_updated": timestamp_label,
        "total_tracks": len(combined),
        "tracks": combined,
    }

    with open("tracks.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
