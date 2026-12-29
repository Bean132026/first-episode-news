# The anime robot. It takes a free weekly list built from ten anime databases and writes catalog.json.
# Data: anime-offline-database (cedya77, continuing manami-project), Open Database License.
import json, re, urllib.request

URL = "https://github.com/cedya77/anime-offline-database/releases/download/latest/anime-offline-database.jsonl"
NEVER = {"hentai", "ecchi", "erotica", "borderline porn", "loli", "lolicon", "shota", "shotacon", "adult audience only"}
# A show with sexual content AND young characters is left out, even with 18+ on.
SEXUAL = {"nudity", "sex", "fanservice", "fan service", "pantsu", "incest", "sexual abuse", "psychosexual",
          "eroticism", "sexual fantasies", "sexual humour", "erotic game", "school swimsuit", "large breasts", "small breasts"}
YOUNG = {"primarily teen cast", "primarily child cast", "child protagonists", "high school", "middle school",
         "elementary school", "school", "school life", "trapped in the body of a child"}
MATURE = {"horror", "excessive violence", "splatter & gore", "nudity", "sex", "pornography"}
# Well-known shows the young-cast rule caught by mistake, checked by hand.
WELL_KNOWN = {'Code Geass: Hangyaku no Lelouch', 'Code Geass: Hangyaku no Lelouch R2', 'Hajime no Ippo', 'Jujutsu Kaisen: Shimetsu Kaiyuu - Zenpen', 'Summertime Render', '86', 'Kiseijuu: Sei no Kakuritsu', 'Horimiya', 'Dororo', 'Noragami', 'Noragami Aragoto', 'Durarara!!', 'Durarara!!x2 Shou', 'Durarara!!x2 Ten', 'Kanata no Astra', 'Touch', 'Dennou Coil', 'Yojouhan Shinwa Taikei', 'Ballroom e Youkoso', 'Blue Period', 'Hachimitsu to Clover II'}
GENRES = ["action", "adventure", "comedy", "drama", "fantasy", "horror", "mystery", "romance", "sports", "music"]
FOLLOW_UP = re.compile(r"season|\bpart \d|\d(nd|rd|th)\b|final|movie \d|specials?\b|\bova\b|recap", re.I)
ENGLISH = re.compile(r"\b(the|of|on|my|in|and|a|is|with|to)\b", re.I)
SITES = ["myanimelist.net", "anilist.co", "anime-planet.com", "kitsu.app"]

def studio(names):
    if not names:
        return ""
    name = re.sub(r"[,.]?\s*\b(co\.?|ltd\.?|inc\.?)(?=\W|$)", "", names[0], flags=re.I).strip(" ,.")
    return " ".join(w[:1].upper() + w[1:] for w in name.split()).replace(" And ", " & ")

def tags_for(t):
    out = [g.title() for g in GENRES if g in t]
    if "sci-fi" in t or "science fiction" in t: out.append("Sci-fi")
    if "found family" in t: out.append("Found family")
    if "rivalry" in t: out.append("Rivals to friends")
    if "tragedy" in t: out.append("Loss and healing")
    if t & {"unrequited love", "love triangle"}: out.append("Heartbreak")
    if "romance" in t and "coming of age" in t: out.append("Slow romance")
    return out

def convert(x):
    t = set(x.get("tags", []))
    title = x["title"]
    score = (x.get("score") or {}).get("median")
    if x["type"] not in ("TV", "MOVIE", "OVA", "ONA") or not score or len(x["sources"]) < 3:
        return None
    if t & NEVER or (t & SEXUAL and t & YOUNG and title not in WELL_KNOWN) or FOLLOW_UP.search(title):
        return None
    # Unreleased shows and near-perfect scores are not real ratings.
    if x.get("status") == "UPCOMING" or score > 9.3:
        score = 0
    links = {}
    for url in x["sources"]:
        for site in SITES:
            if site in url:
                links.setdefault(site, url)
    mal = links.get("myanimelist.net", "").rsplit("/", 1)[-1]
    # Other Latin-letter names, so a search for the English title finds it.
    alt = [s for s in x.get("synonyms", []) if re.fullmatch(r"[A-Za-z0-9 :!?'.,&-]{4,60}", s)]
    about = [w for w in GENRES + ["school life", "found family", "coming of age", "historical",
                                  "supernatural", "slice of life", "mecha", "psychological"] if w in t][:5]
    return {"n": title, "o": "|".join(sorted(alt, key=lambda a: not ENGLISH.search(a))[:10]), "s": studio(x.get("studios")),
            "y": x.get("animeSeason", {}).get("year") or 0, "r": round(score * 10), "p": len(x["sources"]),
            "m": int(mal) if mal.isdigit() else 0, "c": x.get("thumbnail", ""),
            "g": tags_for(t), "a": 1 if t & MATURE else 0, "w": ", ".join(about),
            "l": [links[s] for s in SITES if s in links]}

# Every season, film and extra that belongs to a show. Databases link related anime,
# and the name check stops crossovers from being pulled in.
def plain(text):
    return " ".join(re.findall(r"[^\W_]+", text.lower()))

def base_name(title):
    first = plain(re.split(r"[:(/!?]| - ", title)[0])
    name = first if len(first) >= 4 else plain(title)
    return re.sub(r" (\d+|season.*|\d+(st|nd|rd|th).*|movie.*|the movie.*)$", "", name)

def family(start, by_url):
    base = base_name(start["title"]) + " "
    seen, queue, out = {id(start)}, [start], [start]
    while queue and len(out) < 80:
        for url in queue.pop(0).get("relatedAnime", []):
            x = by_url.get(url)
            if x is None or id(x) in seen:
                continue
            seen.add(id(x))
            names = [x["title"]] + x.get("synonyms", [])
            if set(x.get("tags", [])) & NEVER or not any((plain(n) + " ").startswith(base) for n in names):
                continue
            queue.append(x)
            out.append(x)
    return sorted(out, key=when)

# Leave out adverts, trailers, recaps and entries with no date that are not on the way.
JUNK = re.compile(r"\bPV\b|manner|recap| x |×|trailer|commercial", re.I)
def real_entry(x):
    dated = x.get("animeSeason", {}).get("year") or x.get("status") == "UPCOMING"
    return bool(dated) and not JUNK.search(x["title"])

def entry(x):
    s = x.get("animeSeason", {})
    part = s.get("season", "")
    part = part.title() + " " if part != "UNDEFINED" else ""
    return [x["title"], part + str(s["year"]) if s.get("year") else "", x["type"],
            x.get("episodes") or 0, x.get("status", ""), mal_id(x)]

# What kind of lead or cast a show has, taken from the databases' labels.
PEOPLE = {"Female lead": {"female protagonist", "strong female lead"}, "Male lead": {"male protagonist", "strong male lead"},
          "Overpowered lead": {"nearly almighty protagonist", "overpowered main characters"},
          "Underdog lead": {"hero of weak character", "heroine of weak character", "weak to strong"},
          "Anti-hero": {"anti-hero", "antihero"}, "Genius": {"genius"}, "Stoic": {"stoic hero", "stoic heroine", "stoic"},
          "Kuudere (cool, hard to read)": {"kuudere"}, "Tsundere (prickly but soft)": {"tsundere"},
          "Delinquents": {"delinquents", "delinquent"}, "Non-human lead": {"non-human protagonists"},
          "Adult cast": {"adult cast", "primarily adult cast", "predominantly adult cast"}}
MOODS = {"Slice of life": "slice of life", "Isekai": "isekai", "Revenge": "revenge"}

# One box per story: join everything in the same family and keep one card for it.
def boxes(found):
    parent = {}
    def top(k):
        while parent.setdefault(k, k) != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    for x, item, group in found:
        for y in group:
            parent[top(id(y))] = top(id(x))
    together = {}
    for row in found:
        together.setdefault(top(id(row[0])), []).append(row)
    items, seasons = [], {}
    for rows in together.values():
        head = min(rows, key=lambda r: (r[0]["type"] != "TV", r[1]["y"] or 9999, -r[1]["p"], r[1]["n"]))
        item = head[1]
        members, names, ids = {}, [], []
        for x, other, group in rows:
            members.update({id(y): y for y in group})
            ids += [other["m"]] if other["m"] else []
            names += [other["n"], other["o"]] if other is not item else []
            item["p"] = max(item["p"], other["p"])
            for field in ("g", "ch"):
                item[field] += [t for t in other[field] if t not in item[field]]
        group = sorted(members.values(), key=when)
        item["ids"] = sorted(set(ids + [mal_id(y) for y in group if mal_id(y)]))
        item["k"] = "|".join(dict.fromkeys(names + [y["title"] for y in group if y is not head[0]]))
        if len(group) > 1 and item["m"]:
            seasons[item["m"]] = [entry(y) for y in group]
        items.append(item)
    return items, seasons

def mal_id(x):
    for url in x["sources"]:
        if "myanimelist.net" in url:
            last = url.rsplit("/", 1)[-1]
            return int(last) if last.isdigit() else 0
    return 0

def when(x):
    s = x.get("animeSeason", {})
    order = {"WINTER": 1, "SPRING": 2, "SUMMER": 3, "FALL": 4}
    return (s.get("year") or 9999, order.get(s.get("season"), 5), x["title"])

def main(lines=None):
    if lines is None:
        with urllib.request.urlopen(URL, timeout=300) as r:
            lines = r.read().decode("utf-8").split("\n")
    head = json.loads(lines[0])
    records = [json.loads(line) for line in lines[1:] if line.strip()]
    by_url = {url: x for x in records for url in x["sources"]}
    found = []
    for x in records:
        item = convert(x)
        if not item:
            continue
        t = set(x.get("tags", []))
        item["g"] += [mood for mood, tag in MOODS.items() if tag in t]
        item["ch"] = [name for name, tags in PEOPLE.items() if t & tags]
        group = [y for y in family(x, by_url) if y is x or real_entry(y)]
        found.append((x, item, group))
    items, seasons = boxes(found)
    if len(items) < 2000:
        raise SystemExit("Too few anime, keeping the old file.")
    with open("catalog.json", "w", encoding="utf-8") as f:
        json.dump({"updated": head.get("lastUpdate", ""), "items": items}, f, ensure_ascii=False, separators=(",", ":"))
    with open("seasons.json", "w", encoding="utf-8") as f:
        json.dump(seasons, f, ensure_ascii=False, separators=(",", ":"))
    print(len(items), "anime written,", len(seasons), "with season lists")

if __name__ == "__main__":
    main()
