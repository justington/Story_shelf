"""Nightly catalog builder for Story Shelf.

Runs in GitHub Actions (server side, so no browser CORS limits) and writes small JSON
catalogs the app reads from its own site:
  data/podcasts.json  kids' story podcasts (latest episodes, via each show's public RSS feed)
  data/jukebox.json   Library of Congress National Jukebox recordings for kids (public domain)
  data/lit2go.json    Lit2Go (University of South Florida) audiobooks with chapters

Uses only the Python standard library. Each source is independent: if one fails, the
others still update and the previous file for the failed source is kept.
"""
import html, json, os, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

OUT = os.path.join(os.path.dirname(__file__), "..", "data")
UA = {"User-Agent": "StoryShelf/1.0 (family Yoto helper; github.com/justington/Story_shelf)"}

# Show name -> estimated age range. Feed URLs are looked up on Apple Podcasts unless given.
PODCASTS = [
    {"name": "Circle Round", "age": [4, 10], "feed": "https://rss.wbur.org/circleround/podcast"},
    {"name": "Storynory", "age": [4, 10]},
    {"name": "Story Pirates", "age": [5, 12]},
    {"name": "Stories Podcast", "age": [4, 10]},
    {"name": "Peace Out", "age": [4, 9]},
    {"name": "But Why: A Podcast for Curious Kids", "age": [4, 10]},
    {"name": "Brains On!", "age": [6, 12]},
    {"name": "Wow in the World", "age": [6, 11]},
]
EPISODES_PER_SHOW = 150

JUKEBOX_TERMS = ["children", "nursery", "lullaby", "story", "fairy", "animal", "bedtime", "mother goose",
                 "christmas", "santa", "toy", "teddy bear", "circus", "whistling", "bird imitation"]
JUKEBOX_MAX = 400


def get(url, tries=3, timeout=40):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # network hiccups: back off and retry
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def get_json(url):
    return json.loads(get(url).decode("utf-8", "replace"))


def plain(s, n=600):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:s.rfind(" ", 0, n)] + "…"


def secs(v):
    v = (v or "").strip()
    if not v:
        return 0
    if re.fullmatch(r"\d+(\.\d+)?", v):
        return int(float(v))
    t = 0
    for p in v.split(":"):
        t = t * 60 + (int(p) if p.isdigit() else 0)
    return t


def save(name, items):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"updated": time.strftime("%Y-%m-%d"), "items": items}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{name}: {len(items)} items")


def load(name):
    try:
        with open(os.path.join(OUT, name + ".json"), encoding="utf-8") as f:
            return json.load(f).get("items", [])
    except Exception:
        return []


# ---------------- podcasts ----------------
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"


def find_feed(name):
    q = urllib.parse.urlencode({"term": name, "media": "podcast", "entity": "podcast", "limit": 5})
    res = get_json("https://itunes.apple.com/search?" + q).get("results", [])
    want = name.lower().split(":")[0]
    for r in res:
        if want in (r.get("collectionName") or "").lower() and r.get("feedUrl"):
            return r["feedUrl"], r.get("artworkUrl600") or r.get("artworkUrl100") or ""
    return (res[0].get("feedUrl"), res[0].get("artworkUrl600", "")) if res else (None, "")


def build_podcasts():
    items = []
    for show in PODCASTS:
        try:
            feed, art = (show.get("feed"), "") if show.get("feed") else find_feed(show["name"])
            if not feed:
                print("no feed for", show["name"]); continue
            root = ET.fromstring(get(feed))
            ch = root.find("channel")
            title = ch.findtext("title") or show["name"]
            img = art or (ch.find(ITUNES + "image").get("href") if ch.find(ITUNES + "image") is not None else "")
            n = 0
            for it in ch.findall("item"):
                enc = it.find("enclosure")
                if enc is None or "audio" not in (enc.get("type") or "audio") or not enc.get("url"):
                    continue
                url = enc.get("url")
                if not re.search(r"\.mp3(\?|$)", url, re.I) and "mpeg" not in (enc.get("type") or ""):
                    continue
                guid = it.findtext("guid") or url
                ep_img = it.find(ITUNES + "image")
                items.append({
                    "id": "pc:" + re.sub(r"[^a-z0-9]", "", title.lower())[:20] + ":" + str(abs(hash(guid)) % 10**10),
                    "t": plain(it.findtext("title"), 160), "c": title,
                    "d": plain(it.findtext(ITUNES + "summary") or it.findtext("description"), 500),
                    "s": secs(it.findtext(ITUNES + "duration")), "u": url,
                    "img": ep_img.get("href") if ep_img is not None else img,
                    "date": it.findtext("pubDate") or "", "age": show["age"], "tags": ["podcast"],
                })
                n += 1
                if n >= EPISODES_PER_SHOW:
                    break
            print(show["name"], "episodes:", n)
        except Exception as e:
            print("podcast failed:", show["name"], e)
    # stable ids (hash() is salted per run) -> derive from guid text instead
    return items


# ---------------- Library of Congress National Jukebox ----------------
def find_mp3(obj):
    if isinstance(obj, dict):
        u = obj.get("url") or ""
        if isinstance(u, str) and re.search(r"\.mp3(\?|$)", u, re.I):
            return u
        for v in obj.values():
            r = find_mp3(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_mp3(v)
            if r:
                return r
    return None


def build_jukebox():
    seen, items = {}, []
    for term in JUKEBOX_TERMS:
        try:
            q = urllib.parse.urlencode({"q": term, "fo": "json", "c": 100, "dates": "1900/1925"})
            res = get_json("https://www.loc.gov/collections/national-jukebox/?" + q).get("results", [])
        except Exception as e:
            print("jukebox search failed:", term, e); continue
        for r in res:
            iid = r.get("id") or r.get("url")
            if not iid or iid in seen:
                continue
            seen[iid] = True
            try:
                item = get_json(iid.rstrip("/") + "/?fo=json")
                mp3 = find_mp3(item.get("resources")) or find_mp3(item)
                if not mp3:
                    continue
                meta = item.get("item", {})
                title = plain(meta.get("title") or r.get("title"), 160)
                who = ", ".join((meta.get("contributor_names") or meta.get("contributors") or [])[:2]) if isinstance(meta.get("contributor_names") or meta.get("contributors"), list) else ""
                subj = [s if isinstance(s, str) else "" for s in (r.get("subject") or [])]
                items.append({
                    "id": "lc:" + re.sub(r"\W", "", iid.rstrip("/").split("/")[-1]),
                    "t": title, "c": plain(who, 120), "d": plain(" ".join(meta.get("notes") or r.get("description") or []), 400),
                    "s": 0, "u": mp3 if mp3.startswith("http") else "https:" + mp3,
                    "img": "", "date": r.get("date") or "", "subjects": subj + [term],
                    "landing": iid, "tags": ["old record"],
                })
                time.sleep(0.3)
            except Exception as e:
                print("jukebox item failed:", iid, e)
            if len(items) >= JUKEBOX_MAX:
                return items
    return items


# ---------------- Lit2Go ----------------
L2G = "https://etc.usf.edu/lit2go/"


def text(url):
    return get(url).decode("utf-8", "replace")


def lit2go_age(fk, genre):
    """Listening age from Flesch-Kincaid grade: kids follow stories read aloud ~2-3 grades above their reading level."""
    g = (genre or "").lower()
    if fk is None:
        return None
    center = fk + 3.5
    lo, hi = max(2, int(center - 2)), int(center + 2)
    if re.search(r"nursery|rhyme|fable|fairy", g):
        lo, hi = max(2, lo - 2), hi - 1
    return [lo, min(hi, 17)]


def build_lit2go():
    old = {b["id"]: b for b in load("lit2go")}
    idx = text(L2G + "books/")
    books = sorted(set(re.findall(r'href="(https://etc\.usf\.edu/lit2go/(\d+)/([a-z0-9-]+)/)"', idx)))
    items = []
    for url, bid, slug in books:
        key = "lg:" + bid
        if key in old and old[key].get("chapters"):
            items.append(old[key]); continue  # Lit2Go content is static; only crawl new books
        try:
            page = text(url)
            title = plain(re.search(r"<h2[^>]*>(.*?)</h2>", page, re.S).group(1), 160) if re.search(r"<h2[^>]*>(.*?)</h2>", page, re.S) else slug.replace("-", " ").title()
            author = plain((re.search(r'href="https://etc\.usf\.edu/lit2go/authors/[^"]+"[^>]*>(.*?)</a>', page, re.S) or [None, ""])[1], 120)
            genre = plain((re.search(r"Genre:\s*(?:<[^>]+>\s*)*([^<]+)", page) or [None, ""])[1], 60)
            fkm = re.search(r"Flesch[^:]*Level:\s*(?:<[^>]+>\s*)*([\d.]+)", page)
            wcm = re.search(r"Word Count:\s*(?:<[^>]+>\s*)*([\d,]+)", page)
            dm = (re.search(r'<meta name="description" content="([^"]+)"', page)
                  or re.search(r'<div[^>]*id="column_primary"[^>]*>.*?<p>(.*?)</p>', page, re.S)
                  or re.search(r"</h2>.*?<p>(.*?)</p>", page, re.S))
            desc = plain(dm.group(1) if dm else "", 600)
            chap_links = []
            for cu, ct in re.findall(r'href="(' + re.escape(url) + r'\d+/[^"]+/)"[^>]*>(.*?)</a>', page, re.S):
                if cu not in [c[0] for c in chap_links]:
                    chap_links.append((cu, plain(ct, 120)))
            if not chap_links:  # single-part works (poems, short stories) put the audio on the book page
                chap_links = [(url, title)]
            chapters = []
            for cu, ct in chap_links[:100]:
                cp = page if cu == url else text(cu)
                m = re.search(r'(https?://etc\.usf\.edu/lit2go/audio/[^"\']+\.mp3)', cp) or re.search(r'href="([^"]+\.mp3)"', cp)
                if m:
                    mu = urllib.parse.urljoin(cu, m.group(1))
                    chapters.append({"t": ct or title, "u": mu})
                time.sleep(0.15)
            if not chapters:
                continue
            wc = int(wcm.group(1).replace(",", "")) if wcm else 0
            fk = float(fkm.group(1)) if fkm else None
            items.append({"id": key, "t": title, "c": author, "d": desc, "s": int(wc / 150 * 60) if wc else 0,
                          "u": "", "chapters": chapters, "img": "", "subjects": [genre] if genre else [],
                          "age": lit2go_age(fk, genre), "fk": fk, "landing": url, "tags": ["lit2go"]})
            print("lit2go:", title, len(chapters), "chapters")
        except Exception as e:
            print("lit2go failed:", url, e)
    return items


def stable_ids(items):
    """Replace per-run salted hashes with a stable checksum of the audio URL."""
    import zlib
    for it in items:
        if it["id"].startswith("pc:"):
            it["id"] = it["id"].rsplit(":", 1)[0] + ":" + format(zlib.crc32(it["u"].encode()), "x")
    return items


if __name__ == "__main__":
    which = sys.argv[1:] or ["podcasts", "jukebox", "lit2go"]
    builders = {"podcasts": lambda: stable_ids(build_podcasts()), "jukebox": build_jukebox, "lit2go": build_lit2go}
    for name in which:
        try:
            items = builders[name]()
            if items:
                save(name, items)
            else:
                print(name, "returned nothing; keeping previous file")
        except Exception as e:
            print(name, "failed; keeping previous file:", e)
