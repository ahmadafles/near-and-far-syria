"""Collect videos and top-level comments for the Syria two-years project.

Stages (run in this order, each resumes where it stopped):
  playlist  - period B: page each channel's uploads playlist back to 8 Nov 2026 (1 unit / 50 videos)
  playlist_a - recall audit of period A (12 Dec 2026): page the uploads playlist of small channels back to 8 Dec 2024,
              keep period A videos that pass the same net rule (title, or strong term in description) as playlist_A / playlist_A_desc
  search    - period A (and the B recall audit): search.list per channel and time window (100 units / page)
  details   - videos.list for every title candidate (1 unit / 50 videos), then apply the title rule
  comments  - commentThreads.list for qualifying videos (1 unit / 100 comments)
  status    - print counts and units spent

Usage:  python -I -X utf8 scripts/01_collect.py <stage> [--period A|B] [--audit] [--channels AJ_ar,DW_ar] [--max-units N]

Rules applied here (NOTES.md, 9 Dec 2026):
- The API key is read from .env and sent in the X-goog-api-key header, never in a URL or a log.
- No author names are stored. The author channel id is replaced by a salted SHA-256 hash.
- Raw responses (sanitised) are kept as JSONL with the fetch time. Comment text must be deleted 30 days after collection.
- Everything is collected with its timestamps. Which comments enter the analysis is decided later (N-day window).
"""
import argparse
import datetime as dt
import hashlib
import json
import secrets
import sys
import time
from pathlib import Path

import duckdb
import requests
from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kw  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
DB = ROOT / "data" / "syria.duckdb"
RAW = ROOT / "data" / "raw"
API = "https://www.googleapis.com/youtube/v3/"
DAMASCUS = dt.timezone(dt.timedelta(hours=3))

# Periods are defined by video publication date, Damascus time, end exclusive.
PERIODS = {
    "A": (dt.datetime(2024, 12, 8, tzinfo=DAMASCUS), dt.datetime(2025, 1, 8, tzinfo=DAMASCUS)),
    "B": (dt.datetime(2026, 11, 8, tzinfo=DAMASCUS), dt.datetime(2026, 12, 9, tzinfo=DAMASCUS)),
}
# Recall audit: search re-run on part of period B, compared with the complete playlist list.
AUDIT = (dt.datetime(2026, 12, 2, tzinfo=DAMASCUS), dt.datetime(2026, 12, 9, tzinfo=DAMASCUS))
COST = {"search": 100, "playlistItems": 1, "videos": 1, "commentThreads": 1, "channels": 1}
MIN_TOTAL_COMMENTS = 20  # necessary condition for >= 20 top-level comments; saves units


class QuotaExceeded(Exception):
    pass


# ---------------------------------------------------------------- setup
def load_env():
    env = dotenv_values(ENV)
    key = (env.get("YOUTUBE_API_KEY") or "").strip()
    if not key:
        sys.exit("YOUTUBE_API_KEY missing in .env")
    salt = (env.get("AUTHOR_SALT") or "").strip()
    if not salt:  # created once, kept secret, so hashes cannot be reversed by hashing public channel ids
        salt = secrets.token_hex(16)
        with open(ENV, "a", encoding="utf-8") as f:
            f.write("\n# Random salt for hashing commenter channel ids. Never share. Do not change after collection starts.\nAUTHOR_SALT=" + salt + "\n")
    return key, salt


def channels():
    cfg = json.loads((ROOT / "config" / "channels.json").read_text(encoding="utf-8"))["pairs"]
    out = {}
    for pair, langs in cfg.items():
        for lang, c in langs.items():
            out[f"{pair}_{lang}"] = {"pair": pair, "lang": lang, "id": c["id"], "uploads": "UU" + c["id"][2:]}
    return out


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB))
    con.execute("""
    CREATE TABLE IF NOT EXISTS quota_log(ts TIMESTAMPTZ, endpoint VARCHAR, units INTEGER, note VARCHAR);
    CREATE TABLE IF NOT EXISTS candidates(video_id VARCHAR, channel VARCHAR, found_via VARCHAR,
        title VARCHAR, published_at TIMESTAMPTZ, found_at TIMESTAMPTZ, PRIMARY KEY(video_id, found_via));
    CREATE TABLE IF NOT EXISTS videos(video_id VARCHAR PRIMARY KEY, channel VARCHAR, pair VARCHAR, lang VARCHAR,
        period VARCHAR, published_at TIMESTAMPTZ, title VARCHAR, description VARCHAR, duration_s INTEGER,
        has_live_details BOOLEAN, live_actual_start TIMESTAMPTZ, live_actual_end TIMESTAMPTZ,
        view_count BIGINT, like_count BIGINT, comment_count BIGINT, comments_disabled BOOLEAN,
        qualifies BOOLEAN, match_reason VARCHAR, kw_version VARCHAR, fetched_at TIMESTAMPTZ);
    CREATE TABLE IF NOT EXISTS comments(comment_id VARCHAR PRIMARY KEY, video_id VARCHAR, text VARCHAR,
        published_at TIMESTAMPTZ, updated_at TIMESTAMPTZ, like_count BIGINT, reply_count BIGINT,
        author_hash VARCHAR, fetched_at TIMESTAMPTZ);
    CREATE TABLE IF NOT EXISTS jobs(job VARCHAR PRIMARY KEY, status VARCHAR, page_token VARCHAR,
        pages INTEGER, items INTEGER, note VARCHAR, updated_at TIMESTAMPTZ);
    """)
    return con


def now():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def raw_write(kind, params, resp):
    p = RAW / kind / f"{now():%Y-%m-%d}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps({"fetched_at": iso(now()), "params": params, "response": resp}, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- API
class Client:
    def __init__(self, key, con, max_units):
        self.h = {"X-goog-api-key": key}
        self.con, self.max_units, self.spent = con, max_units, 0

    def get(self, endpoint, params, note=""):
        cost = COST[endpoint]
        if self.max_units and self.spent + cost > self.max_units:
            raise QuotaExceeded(f"local budget of {self.max_units} units reached")
        for attempt in range(5):
            try:
                r = requests.get(API + endpoint, params=params, headers=self.h, timeout=60)
            except requests.RequestException as e:
                time.sleep(2 ** attempt)
                last = type(e).__name__
                continue
            self.spent += cost
            self.con.execute("INSERT INTO quota_log VALUES (?,?,?,?)", [now(), endpoint, cost, note])
            if r.ok:
                return r.json()
            err = r.json().get("error", {}) if r.headers.get("content-type", "").startswith("application/json") else {}
            reasons = [e.get("reason") for e in err.get("errors", [])]
            if "quotaExceeded" in reasons or "dailyLimitExceeded" in reasons:
                raise QuotaExceeded("YouTube daily quota exhausted (resets at midnight Pacific time)")
            if r.status_code in (403, 404) and reasons:
                return {"_error": reasons, "_status": r.status_code}
            if r.status_code >= 500 or r.status_code == 429:
                time.sleep(2 ** attempt)
                last = f"HTTP {r.status_code}"
                continue
            raise RuntimeError(f"{endpoint} HTTP {r.status_code} {reasons}")
        raise RuntimeError(f"{endpoint} failed after retries ({last})")


def job_get(con, job):
    row = con.execute("SELECT status, page_token, pages, items FROM jobs WHERE job=?", [job]).fetchone()
    return row or ("new", None, 0, 0)


def job_set(con, job, status, token, pages, items, note=""):
    con.execute("INSERT OR REPLACE INTO jobs VALUES (?,?,?,?,?,?,?)", [job, status, token, pages, items, note, now()])


NET_SQL = """EXISTS (SELECT 1 FROM candidates c WHERE c.video_id = v.video_id AND
    ((v.period = 'A' AND c.found_via IN ('search_A', 'playlist_A', 'playlist_A_desc')) OR (v.period = 'B' AND c.found_via IN ('playlist', 'playlist_desc'))))"""


def add_candidate(con, vid, ch, via, title, pub):
    con.execute("INSERT OR IGNORE INTO candidates VALUES (?,?,?,?,?,?)", [vid, ch, via, title, pub, now()])


# ---------------------------------------------------------------- stages
def stage_playlist(cl, con, chs):
    start, end = PERIODS["B"]
    for name, c in chs.items():
        job = f"playlist:{name}"
        status, token, pages, items = job_get(con, job)
        if status == "done":
            continue
        print(f"[playlist] {name} from page {pages + 1}")
        while True:
            params = {"part": "snippet,contentDetails", "playlistId": c["uploads"], "maxResults": 50}
            if token:
                params["pageToken"] = token
            resp = cl.get("playlistItems", params, job)
            raw_write("playlistItems", params, resp)
            if "_error" in resp:
                job_set(con, job, "error", token, pages, items, str(resp["_error"]))
                break
            pages += 1
            oldest = None
            for it in resp.get("items", []):
                pub = parse_ts(it["contentDetails"].get("videoPublishedAt"))
                if pub is None:
                    continue  # private or deleted
                oldest = pub if oldest is None or pub < oldest else oldest
                if start <= pub < end and kw.candidate(it["snippet"]["title"], c["lang"]):
                    add_candidate(con, it["contentDetails"]["videoId"], name, "playlist", it["snippet"]["title"], pub)
                    items += 1
            token = resp.get("nextPageToken")
            if not token or (oldest and oldest < start):
                job_set(con, job, "done", None, pages, items, f"oldest {oldest}")
                break
            job_set(con, job, "running", token, pages, items)
        print(f"   {name}: {pages} pages, {items} title candidates")


def stage_playlist_a(cl, con, chs):
    start, end = PERIODS["A"]
    for name, c in chs.items():
        job = f"playlist_A:{name}"
        status, token, pages, items = job_get(con, job)
        if status == "done":
            continue
        print(f"[playlist_A] {name} from page {pages + 1}")
        oldest = None
        while True:
            params = {"part": "snippet,contentDetails", "playlistId": c["uploads"], "maxResults": 50}
            if token:
                params["pageToken"] = token
            resp = cl.get("playlistItems", params, job)
            raw_write("playlistItems_A", params, resp)
            if "_error" in resp:
                job_set(con, job, "error", token, pages, items, str(resp["_error"]))
                break
            pages += 1
            for it in resp.get("items", []):
                pub = parse_ts(it["contentDetails"].get("videoPublishedAt"))
                if pub is None:
                    continue
                oldest = pub if oldest is None or pub < oldest else oldest
                if not (start <= pub < end):
                    continue
                sn, vid = it["snippet"], it["contentDetails"]["videoId"]
                if kw.candidate(sn["title"], c["lang"]):
                    add_candidate(con, vid, name, "playlist_A", sn["title"], pub); items += 1
                elif kw.hits(sn.get("description", ""), c["lang"])[0]:
                    add_candidate(con, vid, name, "playlist_A_desc", sn["title"], pub); items += 1
            token = resp.get("nextPageToken")
            if not token or (oldest and oldest < start):
                job_set(con, job, "done" if oldest and oldest < start else "incomplete", None, pages, items, f"oldest {oldest}")
                break
            job_set(con, job, "running", token, pages, items, f"oldest {oldest}")
        print(f"   {name}: {pages} pages, oldest {oldest}, {items} net candidates in period A")


def windows(period_start, period_end, days):
    t = period_start
    while t < period_end:
        u = min(t + dt.timedelta(days=days), period_end)
        yield t, u
        t = u


def window_days(name):
    # Initial window size by upload rate (9 Dec 2026 estimate). A window is split if it hits the 500-result cap.
    heavy = {"AJ_ar": 1, "ARB_ar": 1, "TRT_ar": 2, "EN_en": 2, "ARB_en": 3, "AJ_en": 3, "F24_en": 4, "F24_ar": 4, "TRT_en": 4}
    return heavy.get(name, 31)


def run_search_window(cl, con, name, c, a, b, via):
    job = f"{via}:{name}:{iso(a)}:{iso(b)}"
    status, token, pages, items = job_get(con, job)
    if status in ("done", "split"):
        return
    q = kw.CFG[c["lang"]]["search_q"]
    while True:
        params = {"part": "snippet", "channelId": c["id"], "q": q, "type": "video", "order": "date",
                  "publishedAfter": iso(a), "publishedBefore": iso(b), "maxResults": 50}
        if token:
            params["pageToken"] = token
        resp = cl.get("search", params, job)
        raw_write("search", params, resp)
        if "_error" in resp:
            job_set(con, job, "error", token, pages, items, str(resp["_error"]))
            return
        pages += 1
        for it in resp.get("items", []):
            vid = it["id"].get("videoId")
            if vid:
                add_candidate(con, vid, name, via, it["snippet"]["title"], parse_ts(it["snippet"]["publishedAt"]))
                items += 1
        token = resp.get("nextPageToken")
        if not token:
            job_set(con, job, "done", None, pages, items)
            return
        if pages >= 10 and (b - a) > dt.timedelta(hours=6):  # near the ~500 result cap: split the window
            job_set(con, job, "split", None, pages, items)
            mid = a + (b - a) / 2
            run_search_window(cl, con, name, c, a, mid, via)
            run_search_window(cl, con, name, c, mid, b, via)
            return
        job_set(con, job, "running", token, pages, items)


def stage_search(cl, con, chs, period, audit):
    start, end = AUDIT if audit else PERIODS[period]
    via = "search_audit" if audit else f"search_{period}"
    for name, c in chs.items():
        before = cl.spent
        for a, b in windows(start, end, window_days(name)):
            run_search_window(cl, con, name, c, a, b, via)
        n = con.execute("SELECT count(*) FROM candidates WHERE channel=? AND found_via=?", [name, via]).fetchone()[0]
        print(f"[{via}] {name}: {n} results, {cl.spent - before} units this run")


def iso_duration(s):
    import re
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return None
    d, h, mi, se = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def period_of(pub):
    for k, (a, b) in PERIODS.items():
        if a <= pub < b:
            return k
    return None


def stage_details(cl, con, chs):
    todo = con.execute("""SELECT DISTINCT c.video_id, c.channel FROM candidates c
                          LEFT JOIN videos v USING(video_id) WHERE v.video_id IS NULL""").fetchall()
    print(f"[details] {len(todo)} videos to fetch")
    ver = kw.CFG.get("_note", "")[:20]
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        chan = dict(batch)
        params = {"part": "snippet,contentDetails,statistics,liveStreamingDetails", "id": ",".join(chan), "maxResults": 50}
        resp = cl.get("videos", params, "details")
        raw_write("videos", params, resp)
        for it in resp.get("items", []):
            vid, sn, st = it["id"], it["snippet"], it.get("statistics", {})
            name = chan[vid]
            c = chs[name]
            pub = parse_ts(sn["publishedAt"])
            ok, why = kw.qualifies(sn["title"], sn.get("description", ""), c["lang"])
            lsd = it.get("liveStreamingDetails") or {}
            con.execute("INSERT OR REPLACE INTO videos VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
                vid, name, c["pair"], c["lang"], period_of(pub), pub, sn["title"], sn.get("description", ""),
                iso_duration(it.get("contentDetails", {}).get("duration")), bool(lsd),
                parse_ts(lsd.get("actualStartTime")), parse_ts(lsd.get("actualEndTime")),
                int(st.get("viewCount", 0)), int(st.get("likeCount", 0)), int(st.get("commentCount", 0)),
                "commentCount" not in st, ok, why, ver, now()])
    q = con.execute("SELECT period, count(*), sum(qualifies::INT) FROM videos GROUP BY 1 ORDER BY 1").fetchall()
    print("   period, fetched, qualify by title rule:", q)


def stage_comments(cl, con, salt, period, limit_videos):
    # wide net (10 Dec 2026): comments for every video in the period's net; the relevance judgement decides inclusion later
    vids = con.execute(f"""SELECT video_id, channel, comment_count FROM videos v
        WHERE period=? AND NOT comments_disabled AND comment_count>=? AND {NET_SQL}
        ORDER BY channel, published_at""", [period, MIN_TOTAL_COMMENTS]).fetchall()
    if limit_videos:
        vids = vids[:limit_videos]
    print(f"[comments] period {period}: {len(vids)} qualifying videos with >= {MIN_TOTAL_COMMENTS} comments")
    # 11 Dec 2026: parallel version. Worker threads only do HTTP. The main thread does every DB write,
    # in one bulk insert per video (row-by-row executemany was the bottleneck, about 3 s a page).
    # Same API calls and the same units as before. Resumes from the saved page token of any unfinished video.
    import threading
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import pandas as pd

    lock = threading.Lock()
    qlog = []
    stop = threading.Event()

    def http_get(params, job):
        cost = COST["commentThreads"]
        with lock:
            if cl.max_units and cl.spent + cost > cl.max_units:
                stop.set()
                raise QuotaExceeded(f"local budget of {cl.max_units} units reached")
            cl.spent += cost  # reserve before the call so threads never overshoot the budget
        last = ""
        for attempt in range(5):
            try:
                r = requests.get(API + "commentThreads", params=params, headers=cl.h, timeout=60)
            except requests.RequestException as e:
                time.sleep(2 ** attempt)
                last = type(e).__name__
                continue
            with lock:
                qlog.append([now(), "commentThreads", cost, job])
            if r.ok:
                return r.json()
            err = r.json().get("error", {}) if r.headers.get("content-type", "").startswith("application/json") else {}
            reasons = [e.get("reason") for e in err.get("errors", [])]
            if "quotaExceeded" in reasons or "dailyLimitExceeded" in reasons:
                stop.set()
                raise QuotaExceeded("YouTube daily quota exhausted (resets at midnight Pacific time)")
            if r.status_code in (403, 404) and reasons:
                return {"_error": reasons}
            if r.status_code >= 500 or r.status_code == 429:
                time.sleep(2 ** attempt)
                last = f"HTTP {r.status_code}"
                continue
            raise RuntimeError(f"commentThreads HTTP {r.status_code} {reasons}")
        raise RuntimeError(f"commentThreads failed after retries ({last})")

    def fetch(vid, token, pages, items):
        """All remaining pages of one video. Returns rows, raw pages and the final job state."""
        job = f"comments:{vid}"
        rows, raws, status, note = [], [], "running", ""
        try:
            while not stop.is_set():
                params = {"part": "snippet", "videoId": vid, "maxResults": 100, "order": "time", "textFormat": "plainText"}
                if token:
                    params["pageToken"] = token
                resp = http_get(params, job)
                if "_error" in resp:
                    status, note = "error", str(resp["_error"])
                    break
                clean = []
                for th in resp.get("items", []):
                    s = th["snippet"]["topLevelComment"]["snippet"]
                    aid = (s.get("authorChannelId") or {}).get("value", "")
                    h = hashlib.sha256((salt + aid).encode()).hexdigest()[:16] if aid else None
                    rows.append([th["id"], vid, s.get("textOriginal", ""), parse_ts(s["publishedAt"]),
                                 parse_ts(s.get("updatedAt")), int(s.get("likeCount", 0)),
                                 int(th["snippet"].get("totalReplyCount", 0)), h, now()])
                    clean.append({"id": th["id"], "videoId": vid, "textOriginal": s.get("textOriginal", ""),
                                  "publishedAt": s["publishedAt"], "updatedAt": s.get("updatedAt"),
                                  "likeCount": s.get("likeCount"), "totalReplyCount": th["snippet"].get("totalReplyCount"),
                                  "author_hash": h})
                raws.append((params, {"items": clean, "nextPageToken": resp.get("nextPageToken")}))
                pages += 1
                token = resp.get("nextPageToken")
                if not token:
                    status = "done"
                    break
        except QuotaExceeded:
            pass  # keep what was fetched, save the token, resume next run
        return vid, rows, raws, status, token, pages, items + len(rows), note

    cols = ["comment_id", "video_id", "text", "published_at", "updated_at", "like_count", "reply_count",
            "author_hash", "fetched_at"]
    todo = []
    for vid, name, cc in vids:
        status, token, pages, items = job_get(con, f"comments:{vid}")
        if status not in ("done", "error"):
            todo.append((vid, name, cc, token, pages, items))
    print(f"[comments] {len(todo)} videos left to fetch, 8 in parallel")
    names = {t[0]: (t[1], t[2]) for t in todo}
    done_n = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(fetch, vid, token, pages, items) for vid, _, _, token, pages, items in todo]
        for f in as_completed(futs):
            vid, rows, raws, status, token, pages, items, note = f.result()
            for params, resp in raws:
                raw_write("commentThreads", params, resp)
            if rows:
                df = pd.DataFrame(rows, columns=cols)
                cur = con.cursor()  # separate cursor: duckdb 2 refuses register() while another result is open
                cur.register("new_c", df)
                cur.execute("INSERT OR REPLACE INTO comments SELECT * FROM new_c")
                cur.unregister("new_c")
                cur.close()
            with lock:
                q, qlog[:] = list(qlog), []
            if q:
                con.executemany("INSERT INTO quota_log VALUES (?,?,?,?)", q)
            job_set(con, f"comments:{vid}", status, token, pages, items, note)
            done_n += 1
            name, cc = names[vid]
            print(f"   [{done_n}/{len(todo)}] {name} {vid}: {items} top-level comments ({cc} total incl. replies) {status}",
                  flush=True)
    if stop.is_set():
        raise QuotaExceeded("budget or daily quota reached")


def stage_refetch(cl, con, salt, days=4):
    """13 Dec 2026, robustness test 'N doubled' (4 days): re-fetch period B videos whose 4-day window had not
    closed at the first fetch. order=time gives newest first, so paging stops once a page reaches comments
    older than the first fetch. New comments are added (INSERT OR IGNORE), earlier rows are never changed."""
    vids = con.execute(f"""SELECT v.video_id, v.channel, f.first_fetch FROM videos v
        JOIN (SELECT video_id, min(fetched_at) first_fetch FROM comments GROUP BY 1) f USING (video_id)
        WHERE v.period='B' AND v.published_at + INTERVAL {days} DAY > f.first_fetch ORDER BY v.published_at""").fetchall()
    cols = ["comment_id", "video_id", "text", "published_at", "updated_at", "like_count", "reply_count",
            "author_hash", "fetched_at"]
    import pandas as pd
    print(f"[refetch] {len(vids)} period B videos with an open {days}-day window at the first fetch")
    added_all = 0
    for k, (vid, name, first) in enumerate(vids, 1):
        job = f"refetch{days}:{vid}"
        if job_get(con, job)[0] == "done":
            continue
        token, pages, rows, older = None, 0, [], False
        while True:
            params = {"part": "snippet", "videoId": vid, "maxResults": 100, "order": "time", "textFormat": "plainText"}
            if token:
                params["pageToken"] = token
            resp = cl.get("commentThreads", params, job)
            if "_error" in resp:
                print(f"   {name} {vid}: {resp['_error']}")
                break
            clean = []
            for th in resp.get("items", []):
                s = th["snippet"]["topLevelComment"]["snippet"]
                aid = (s.get("authorChannelId") or {}).get("value", "")
                h = hashlib.sha256((salt + aid).encode()).hexdigest()[:16] if aid else None
                pub = parse_ts(s["publishedAt"])
                older = older or pub < first
                rows.append([th["id"], vid, s.get("textOriginal", ""), pub, parse_ts(s.get("updatedAt")),
                             int(s.get("likeCount", 0)), int(th["snippet"].get("totalReplyCount", 0)), h, now()])
                clean.append({"id": th["id"], "videoId": vid, "textOriginal": s.get("textOriginal", ""),
                              "publishedAt": s["publishedAt"], "updatedAt": s.get("updatedAt"),
                              "likeCount": s.get("likeCount"), "totalReplyCount": th["snippet"].get("totalReplyCount"),
                              "author_hash": h})
            raw_write("commentThreads", params, {"items": clean, "nextPageToken": resp.get("nextPageToken")})
            pages += 1
            token = resp.get("nextPageToken")
            if older or not token:
                break
        before = con.execute("SELECT count(*) FROM comments WHERE video_id=?", [vid]).fetchone()[0]
        if rows:
            cur = con.cursor()
            cur.register("new_c", pd.DataFrame(rows, columns=cols))
            cur.execute("INSERT OR IGNORE INTO comments SELECT * FROM new_c")
            cur.unregister("new_c")
            cur.close()
        added = con.execute("SELECT count(*) FROM comments WHERE video_id=?", [vid]).fetchone()[0] - before
        added_all += added
        job_set(con, job, "done", None, pages, added)
        print(f"   [{k}/{len(vids)}] {name} {vid}: {pages} pages, {added} new comments", flush=True)
    print(f"[refetch] {added_all} new top-level comments added")


def stage_rescan(con, chs):
    """Re-read stored raw playlist pages with the current keywords (no units). New title candidates go to details."""
    start, end = PERIODS["B"]
    by_id = {c["id"]: (n, c) for n, c in chs.items()}
    before = con.execute("SELECT count(*) FROM candidates WHERE found_via LIKE 'playlist%'").fetchone()[0]
    for f in sorted((RAW / "playlistItems").glob("*.jsonl")):
        for line in open(f, encoding="utf-8"):
            for it in json.loads(line)["response"].get("items", []):
                pub = parse_ts(it["contentDetails"].get("videoPublishedAt"))
                sn = it["snippet"]
                if pub is None or sn["channelId"] not in by_id or not (start <= pub < end):
                    continue
                name, c = by_id[sn["channelId"]]
                vid = it["contentDetails"]["videoId"]
                if kw.candidate(sn["title"], c["lang"]):
                    add_candidate(con, vid, name, "playlist", sn["title"], pub)
                elif kw.hits(sn.get("description", ""), c["lang"])[0]:
                    # wide net (10 Dec 2026): a strong term in the description is enough to be a candidate
                    add_candidate(con, vid, name, "playlist_desc", sn["title"], pub)
    after = con.execute("SELECT count(*) FROM candidates WHERE found_via LIKE 'playlist%'").fetchone()[0]
    print(f"[rescan] playlist candidates {before} -> {after}")
    print("   by route:", con.execute("SELECT found_via, count(*) FROM candidates WHERE found_via LIKE 'playlist%' GROUP BY 1").fetchall())


def stage_requalify(con):
    """Re-apply the title rule to stored videos after a keyword change. Costs no units."""
    rows = con.execute("SELECT video_id, title, description, lang FROM videos").fetchall()
    ver = kw.CFG.get("_note", "")[:20]
    for vid, t, d, lang in rows:
        ok, why = kw.qualifies(t, d, lang)
        con.execute("UPDATE videos SET qualifies=?, match_reason=?, kw_version=? WHERE video_id=?", [ok, why, ver, vid])
    print("[requalify]", con.execute("SELECT period, count(*), sum(qualifies::INT) FROM videos GROUP BY 1").fetchall())


def stage_status(con):
    print("units by day (UTC):", con.execute("SELECT ts::DATE, sum(units) FROM quota_log GROUP BY 1 ORDER BY 1").fetchall())
    print("candidates by source:", con.execute("SELECT found_via, count(DISTINCT video_id) FROM candidates GROUP BY 1 ORDER BY 1").fetchall())
    print("videos by period (fetched, qualify, qualify with >=20 comments):")
    for r in con.execute(f"""SELECT period, channel, count(*), sum(qualifies::INT),
            sum((qualifies AND comment_count>={MIN_TOTAL_COMMENTS} AND NOT comments_disabled)::INT)
            FROM videos GROUP BY 1,2 ORDER BY 1,2""").fetchall():
        print("  ", r)
    print("comments collected:", con.execute("SELECT count(*), min(fetched_at), max(fetched_at) FROM comments").fetchone())
    print("jobs:", con.execute("SELECT split_part(job, ':', 1), status, count(*) FROM jobs GROUP BY 1,2 ORDER BY 1,2").fetchall())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["playlist", "playlist_a", "search", "details", "comments", "refetch", "rescan", "requalify", "status"])
    ap.add_argument("--period", choices=["A", "B"], default="A")
    ap.add_argument("--audit", action="store_true", help="search on the audit window of period B")
    ap.add_argument("--channels", default="", help="comma list, e.g. DW_ar,EN_ar")
    ap.add_argument("--max-units", type=int, default=0, help="stop after spending this many units in this run")
    ap.add_argument("--limit-videos", type=int, default=0)
    a = ap.parse_args()
    key, salt = load_env()
    con = connect()
    chs = channels()
    if a.channels:
        chs = {k: v for k, v in chs.items() if k in a.channels.split(",")}
    cl = Client(key, con, a.max_units)
    try:
        if a.stage == "playlist":
            stage_playlist(cl, con, chs)
        elif a.stage == "playlist_a":
            stage_playlist_a(cl, con, chs)
        elif a.stage == "search":
            stage_search(cl, con, chs, a.period, a.audit)
        elif a.stage == "details":
            stage_details(cl, con, chs)
        elif a.stage == "comments":
            stage_comments(cl, con, salt, a.period, a.limit_videos)
        elif a.stage == "refetch":
            stage_refetch(cl, con, salt)
        elif a.stage == "rescan":
            stage_rescan(con, chs)
        elif a.stage == "requalify":
            stage_requalify(con)
        else:
            stage_status(con)
    except QuotaExceeded as e:
        print("STOPPED:", e, "- run the same command again later, it resumes.")
    finally:
        print(f"units spent this run: {cl.spent}")
        con.close()
        try:  # keep the readable copy in 00_DATA_البيانات up to date after every run
            import export
            export.export()
        except Exception as e:  # the copy must never break collection
            print("[export] skipped:", type(e).__name__, e)


if __name__ == "__main__":
    main()
