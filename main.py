import json
import os
import time
import uuid
from datetime import datetime
from pathlib import Path

from curl_cffi import requests
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
TOKENS_PATH = BASE_DIR / "tokens.json"
ANNOUNCEMENTS_PATH = BASE_DIR / "announcements.json"
COMMUNITY_POSTS_PATH = BASE_DIR / "community_posts.json"
BATCHES_PATH = BASE_DIR / "batches.json"
TOP_POSTS_PATH = BASE_DIR / "top_posts.json"
STUDY_CONTENT_PATH = BASE_DIR / "study_content.json"
DONATIONS_PATH = BASE_DIR / "donations.json"
UPLOAD_DIR = BASE_DIR / "uploads"
ALLOWED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

app = FastAPI()

PW_BASE = "https://api.penpencil.co"
PW_TOKEN = os.environ.get("PW_TOKEN", "").strip()
PROXY_URL = os.getenv("PROXY_URL")
PROXIES = {"http": PROXY_URL, "https": PROXY_URL} if PROXY_URL else None

DEFAULT_CONFIG = {
    "logo_url": "/logo.jpg",
    "developer_url": "",
    "telegram_url": "https://t.me/genius_hub_official_01",
    "whatsapp_url": "https://whatsapp.com/channel/0029Vb6US0KGzzKZNTxQBW1f",
    "announcement_text": "",
    "announcement_link": "",
    "announcement_enabled": False,
    "announcement_active": False,
    "banner_slides": [
        {"image_url": "/logo.jpg", "title": "Welcome to Genius Hub", "link_url": "/"},
        {"image_url": "/logo.jpg", "title": "Right to Education for All", "link_url": "/community"},
        {"image_url": "/logo.jpg", "title": "Explore All Platforms", "link_url": "/platform"},
    ],
    "site_announcements": [
        {"text": "", "enabled": False},
        {"text": "", "enabled": False},
        {"text": "", "enabled": False},
    ],
    "active_shortener_id": "",
    "session_ttl_seconds": 300,
    "min_wait_seconds": 5,
    "shorteners": [],
    "admin_secret_key": "",
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update(saved)
        except Exception:
            pass
    return cfg


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def admin_key_ok(x_admin_key: str | None):
    cfg = load_config()
    valid = {
        os.environ.get("ADMIN_SECRET_KEY", "").strip(),
        str(cfg.get("admin_secret_key", "")).strip(),
    } - {""}
    if not valid:
        return True
    return bool(x_admin_key) and x_admin_key.strip() in valid


def admin_password_ok(x_admin_password: str | None):
    env_pw = os.environ.get("ADMIN_PASSWORD", "").strip()
    cfg_pw = str(load_config().get("admin_password", "")).strip()
    valid = {env_pw, cfg_pw} - {""}
    if not valid:
        return True
    return bool(x_admin_password) and x_admin_password.strip() in valid


def require_admin(x_admin_key: str | None):
    if not admin_key_ok(x_admin_key):
        raise HTTPException(status_code=403, detail="Invalid or missing x-admin-key")


def require_admin_full(x_admin_key: str | None, x_admin_password: str | None):
    require_admin(x_admin_key)
    if not admin_password_ok(x_admin_password):
        raise HTTPException(status_code=403, detail="Invalid or missing x-admin-password")


PLATFORMS = [
    "pw",
    "nexttoppers",
]


def pw_headers(token_override: str | None = None):
    active_token = (token_override or os.environ.get("PW_TOKEN") or PW_TOKEN or "").strip()
    return {
        "Authorization": f"Bearer {active_token}",
        "Client-Id": "5eb393ee95fab7468a79d189",
        "Client-Type": "WEB",
        "Client-Version": "1.0.1",
        "Content-Type": "application/json",
        "Origin": "https://www.pw.live",
        "Referer": "https://www.pw.live/",
        "Randomid": "0a148aac-e21e-4d3d-91cc-a3a00a4111f6",
        "X-Sdk-Version": "0.0.28",
        "User-Agent": "Mozilla/5.0 (Linux; Android 16; Pixel 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36",
    }


def sync_announcement_flags(cfg):
    enabled = bool(cfg.get("announcement_enabled", cfg.get("announcement_active", False)))
    cfg["announcement_enabled"] = enabled
    cfg["announcement_active"] = enabled
    return cfg


@app.get("/api/config")
def get_public_config():
    cfg = sync_announcement_flags(load_config())
    cfg.pop("admin_secret_key", None)
    cfg.pop("admin_password", None)
    return cfg


@app.get("/api/admin/verify")
def verify_admin(x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)
    return {"ok": True}


@app.get("/api/admin/config")
def get_admin_config(x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)
    return sync_announcement_flags(load_config())


@app.put("/api/admin/config")
def put_admin_config(payload: dict, x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)
    cfg = load_config()

    str_fields = [
        "logo_url",
        "developer_url",
        "telegram_url",
        "whatsapp_url",
        "announcement_text",
        "announcement_link",
        "active_shortener_id",
    ]
    for field in str_fields:
        if field in payload:
            cfg[field] = str(payload.get(field) or "").strip()

    env_key = os.environ.get("ADMIN_SECRET_KEY", "").strip()
    current_key = str(cfg.get("admin_secret_key", "")).strip()
    if "admin_secret_key" in payload and not env_key and not current_key:
        cfg["admin_secret_key"] = str(payload.get("admin_secret_key") or "").strip()

    env_pw = os.environ.get("ADMIN_PASSWORD", "").strip()
    current_pw = str(cfg.get("admin_password", "")).strip()
    if "admin_password" in payload and not env_pw and not current_pw:
        cfg["admin_password"] = str(payload.get("admin_password") or "").strip()

    if "announcement_enabled" in payload or "announcement_active" in payload:
        cfg["announcement_enabled"] = bool(
            payload.get("announcement_enabled", payload.get("announcement_active"))
        )
        cfg["announcement_active"] = cfg["announcement_enabled"]

    if "banner_slides" in payload:
        items = payload.get("banner_slides")
        if not isinstance(items, list):
            raise HTTPException(status_code=400, detail="banner_slides must be a list")
        clean = []
        for s in items:
            if not isinstance(s, dict):
                continue
            clean.append({
                "image_url": str(s.get("image_url") or "").strip(),
                "title": str(s.get("title") or "").strip(),
                "link_url": str(s.get("link_url") or "").strip(),
            })
        cfg["banner_slides"] = clean

    if "site_announcements" in payload:
        items = payload.get("site_announcements")
        if not isinstance(items, list):
            raise HTTPException(status_code=400, detail="site_announcements must be a list")
        clean = []
        for s in items[:3]:
            if not isinstance(s, dict):
                continue
            clean.append({
                "text": str(s.get("text") or "").strip(),
                "enabled": bool(s.get("enabled")),
            })
        while len(clean) < 3:
            clean.append({"text": "", "enabled": False})
        cfg["site_announcements"] = clean

    for field in ("session_ttl_seconds", "min_wait_seconds"):
        if field in payload:
            try:
                cfg[field] = max(0, int(payload.get(field)))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"Invalid {field}")

    if "shorteners" in payload:
        items = payload.get("shorteners")
        if not isinstance(items, list):
            raise HTTPException(status_code=400, detail="shorteners must be a list")
        clean = []
        for s in items:
            if not isinstance(s, dict):
                continue
            clean.append({
                "id": str(s.get("id") or "").strip(),
                "name": str(s.get("name") or "").strip(),
                "base_redirect_url": str(s.get("base_redirect_url") or "").strip(),
            })
        cfg["shorteners"] = clean

    save_config(cfg)
    cfg = sync_announcement_flags(cfg)
    cfg.pop("admin_secret_key", None)
    return cfg


@app.get("/api/admin/tokens")
def get_admin_tokens(batch_name: str = "", x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)

    records = []
    if TOKENS_PATH.exists():
        try:
            data = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                records = data
        except Exception:
            records = []

    now = time.time()
    filt = batch_name.strip().lower()
    out = []
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            continue
        rec_batch = str(rec.get("batch_name", ""))
        if filt and filt not in rec_batch.lower():
            continue
        token = str(rec.get("token") or rec.get("token_preview") or "")
        expires_at = rec.get("expires_at")
        remaining = None
        if isinstance(expires_at, (int, float)):
            remaining = max(0, int(expires_at - now))
        out.append({
            "id": str(rec.get("id") or f"tok-{i + 1}"),
            "batch_name": rec_batch,
            "platform_slug": str(rec.get("platform_slug", "")),
            "token_preview": (token[:12] + "…") if len(token) > 12 else token,
            "status": str(rec.get("status", "active")),
            "remaining_sec": remaining,
        })
    return {"tokens": out}


def load_custom_batches():
    if BATCHES_PATH.exists():
        try:
            data = json.loads(BATCHES_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def save_custom_batches(items):
    BATCHES_PATH.write_text(json.dumps(items, indent=2), encoding="utf-8")


@app.post("/api/batches", status_code=201)
def add_custom_batch(payload: dict):
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Batch name is required")
    record = {
        "id": str(payload.get("id") or uuid.uuid4().hex[:12]),
        "name": name,
        "tag": str(payload.get("tag") or "Community Batch").strip(),
        "subjects": str(payload.get("subjects") or "General").strip(),
        "lecturesCount": str(payload.get("lecturesCount") or payload.get("lectures_count") or "Lectures").strip(),
        "platform": str(payload.get("platform") or payload.get("slug") or "all").strip().lower(),
        "link_url": str(payload.get("link_url") or "").strip(),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    items = load_custom_batches()
    items.append(record)
    save_custom_batches(items)
    return record


def fetch_subject_lectures(batch_id: str, subject_slug: str, token_override: str | None = None):
    """Fetch recent lectures for a subject using curl-cffi."""
    url = f"{PW_BASE}/v2/batches/{batch_id}/subject/{subject_slug}/contents?page=1&contentType=videos"
    try:
        resp = requests.get(
            url,
            headers=pw_headers(token_override),
            timeout=15,
            impersonate="chrome120",
            proxies=PROXIES,
        )
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    lectures = []
    for item in (payload.get("data") or [])[:15]:
        video_details = item.get("videoDetails") or {}
        stream_url = item.get("url") or video_details.get("videoUrl") or ""

        pdf_url = ""
        homework = item.get("homeworkIds") or []
        if homework and isinstance(homework, list):
            attachments = homework[0].get("attachmentIds") or []
            if attachments:
                base = attachments[0].get("baseUrl", "")
                key = attachments[0].get("key", "")
                pdf_url = f"{base}{key}"

        if stream_url:
            lectures.append({
                "id": item.get("_id", ""),
                "title": item.get("topic") or video_details.get("name") or "Untitled Lecture",
                "duration": video_details.get("duration", "Recorded"),
                "stream_url": stream_url,
                "pdf_url": pdf_url,
            })
    return lectures


def fetch_pw_live_batches(token_override: str | None = None):
    active_token = (token_override or os.environ.get("PW_TOKEN") or PW_TOKEN or "").strip()
    if not active_token:
        return []

    url = f"{PW_BASE}/v3/batches/my-batches?mode=1&limit=20&page=1"
    try:
        resp = requests.get(
            url,
            headers=pw_headers(active_token),
            timeout=15,
            impersonate="chrome120",
            proxies=PROXIES,
        )
        if resp.status_code != 200:
            return []
        raw_batches = resp.json().get("data") or []
    except Exception:
        return []

    formatted = []
    for b in raw_batches:
        batch_id = b.get("_id")
        if not batch_id:
            continue
        subjects_dict = {}
        total_lectures = 0

        sub_url = f"{PW_BASE}/v3/batches/{batch_id}/details"
        try:
            sub_resp = requests.get(
                sub_url,
                headers=pw_headers(active_token),
                timeout=15,
                impersonate="chrome120",
                proxies=PROXIES,
            )
            if sub_resp.status_code == 200:
                sub_data = sub_resp.json().get("data") or {}
                for s in sub_data.get("subjects") or []:
                    sub_name = s.get("subject") or s.get("name") or "General"
                    sub_slug = s.get("slug") or s.get("_id")
                    lec_list = fetch_subject_lectures(batch_id, sub_slug, active_token) if sub_slug else []
                    subjects_dict[sub_name] = lec_list
                    total_lectures += len(lec_list)
        except Exception:
            pass

        exams = b.get("exam")
        tag = exams[0] if isinstance(exams, list) and exams else "PW Batch"
        sub_names = ", ".join(subjects_dict.keys()) if subjects_dict else "General"

        formatted.append({
            "id": batch_id,
            "name": b.get("name", "Untitled Batch"),
            "title": b.get("name", "Untitled Batch"),
            "category": tag,
            "tag": tag,
            "subjects_list": sub_names,
            "lecturesCount": f"{total_lectures} Lectures" if total_lectures else "Live Sync",
            "subjects": subjects_dict or {"Info": []},
        })

    return formatted


@app.get("/api/batches")
def get_my_batches():
    """Fetch purchased PW batches if PW_TOKEN is configured, along with custom batches."""
    custom = load_custom_batches()
    live_batches = fetch_pw_live_batches()
    return {"batches": live_batches, "custom_batches": custom}


@app.get("/api/pw/live-batches")
def get_pw_live_batches_endpoint(token: str = ""):
    """Fetch PW batches on demand using env PW_TOKEN or optional token query."""
    clean_token = token.strip() or None
    batches = fetch_pw_live_batches(clean_token)
    if batches:
        return {"source": "pw_api", "batches": batches}

    fallback_batches = load_study_content().get("batches", [])
    return {
        "source": "fallback",
        "batches": fallback_batches,
        "note": "Set valid PW_TOKEN in environment to load live PW batches.",
    }


ANNOUNCEMENT_ICONS = {
    "announcement": "📢",
    "recorded": "▶️",
    "chapter": "📚",
    "test": "📝",
    "milestone": "🎉",
    "update": "🆕",
}


def load_announcements():
    if ANNOUNCEMENTS_PATH.exists():
        try:
            data = json.loads(ANNOUNCEMENTS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def save_announcements(items):
    ANNOUNCEMENTS_PATH.write_text(json.dumps(items, indent=2), encoding="utf-8")


def announcement_section(created_at):
    try:
        dt = datetime.fromisoformat(str(created_at))
        return "Today" if dt.date() == datetime.now().date() else "Older"
    except Exception:
        return "Today"


def serialize_announcement(rec):
    return {
        "id": rec.get("id", ""),
        "title": rec.get("title", ""),
        "message": rec.get("message", ""),
        "category": rec.get("category", "announcement"),
        "icon": rec.get("icon", "📢"),
        "created_at": rec.get("created_at", ""),
        "section": announcement_section(rec.get("created_at", "")),
    }


@app.get("/api/announcements")
def get_announcements():
    items = [serialize_announcement(r) for r in load_announcements() if isinstance(r, dict)]
    items.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
    return {"announcements": items}


@app.post("/api/announcements", status_code=201)
def post_announcement(payload: dict, x_admin_key: str | None = Header(default=None)):
    require_admin(x_admin_key)
    title = str(payload.get("title") or "").strip()
    message = str(payload.get("message") or "").strip()
    if not title or not message:
        raise HTTPException(status_code=400, detail="title and message are required")
    category = str(payload.get("category") or "announcement").strip().lower()
    icon = ANNOUNCEMENT_ICONS.get(category, ANNOUNCEMENT_ICONS["announcement"])
    record = {
        "id": uuid.uuid4().hex[:12],
        "title": title,
        "message": message,
        "category": category,
        "icon": icon,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    items = load_announcements()
    items.append(record)
    save_announcements(items)
    return serialize_announcement(record)


def load_community_posts():
    if COMMUNITY_POSTS_PATH.exists():
        try:
            data = json.loads(COMMUNITY_POSTS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    cfg_posts = load_config().get("community_posts")
    return cfg_posts if isinstance(cfg_posts, list) else []


def save_community_posts(items):
    COMMUNITY_POSTS_PATH.write_text(json.dumps(items, indent=2), encoding="utf-8")


@app.get("/api/community")
def get_community_posts():
    items = [p for p in load_community_posts() if isinstance(p, dict)]
    items.sort(key=lambda p: str(p.get("created_at", "")), reverse=True)
    return {"posts": items}


@app.post("/api/community", status_code=201)
def post_community(payload: dict, x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)
    label = str(payload.get("label") or payload.get("title") or "").strip()
    image_url = str(payload.get("image_url") or "").strip()
    link_url = str(payload.get("link_url") or "").strip()
    if not label and not image_url and not link_url:
        raise HTTPException(status_code=400, detail="Provide at least a label, image_url or link_url")
    record = {
        "id": uuid.uuid4().hex[:12],
        "label": label,
        "image_url": image_url,
        "link_url": link_url,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    items = load_community_posts()
    items.append(record)
    save_community_posts(items)
    return record


@app.delete("/api/community/{post_id}")
def delete_community_post(post_id: str, x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)
    items = load_community_posts()
    remaining = [p for p in items if not (isinstance(p, dict) and str(p.get("id")) == post_id)]
    if len(remaining) == len(items):
        raise HTTPException(status_code=404, detail="Post not found")
    save_community_posts(remaining)
    return {"deleted": post_id}


@app.get("/api/admin/token-collection")
def get_admin_token_collection(x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)

    now = time.time()
    rows = []

    records = []
    if TOKENS_PATH.exists():
        try:
            data = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                records = data
        except Exception:
            records = []

    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            continue
        expires_at = rec.get("expires_at")
        expiry_iso = ""
        status = str(rec.get("status", "active"))
        if isinstance(expires_at, (int, float)):
            expiry_iso = datetime.fromtimestamp(expires_at).isoformat(timespec="seconds")
            status = "active" if expires_at > now else "expired"
        token_val = str(rec.get("token") or rec.get("token_preview") or rec.get("id") or f"tok-{i + 1}")
        rows.append({
            "source": "token",
            "mobile_no": str(rec.get("phone") or rec.get("mobile") or rec.get("mobile_no") or ""),
            "token": token_val[:12] + "…" if len(token_val) > 12 else token_val,
            "expiry": expiry_iso,
            "expiry_status": status,
            "batch_name": str(rec.get("batch_name", "")),
            "created_at": str(rec.get("created_at") or ""),
        })

    rows.sort(key=lambda r: r["created_at"], reverse=True)
    return {"collection": rows, "count": len(rows)}


def load_top_posts():
    if TOP_POSTS_PATH.exists():
        try:
            data = json.loads(TOP_POSTS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def save_top_posts(items):
    TOP_POSTS_PATH.write_text(json.dumps(items, indent=2), encoding="utf-8")


@app.get("/api/top-posts")
def get_top_posts():
    items = [p for p in load_top_posts() if isinstance(p, dict)]
    items.sort(key=lambda p: str(p.get("created_at", "")), reverse=True)
    return {"posts": items}


@app.post("/api/top-posts", status_code=201)
def post_top_post(payload: dict, x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)
    title = str(payload.get("title") or "").strip()
    text = str(payload.get("text") or payload.get("message") or "").strip()
    if not title and not text:
        raise HTTPException(status_code=400, detail="title or text is required")
    record = {
        "id": uuid.uuid4().hex[:12],
        "title": title,
        "text": text,
        "link_url": str(payload.get("link_url") or "").strip(),
        "badge": str(payload.get("badge") or "").strip(),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    items = load_top_posts()
    items.append(record)
    save_top_posts(items)
    return record


@app.delete("/api/top-posts/{post_id}")
def delete_top_post(post_id: str, x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)
    items = load_top_posts()
    remaining = [p for p in items if not (isinstance(p, dict) and str(p.get("id")) == post_id)]
    if len(remaining) == len(items):
        raise HTTPException(status_code=404, detail="Post not found")
    save_top_posts(remaining)
    return {"deleted": post_id}


@app.post("/api/admin/upload-banner")
async def upload_banner(file: UploadFile = File(...), x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXT:
        raise HTTPException(status_code=400, detail="Unsupported image type. Use .jpg, .jpeg, .png, .webp or .gif")
    UPLOAD_DIR.mkdir(exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    (UPLOAD_DIR / filename).write_bytes(await file.read())
    return {"url": f"/uploads/{filename}"}


@app.get("/uploads/{filename}")
def serve_upload(filename: str):
    UPLOAD_DIR.mkdir(exist_ok=True)
    path = (UPLOAD_DIR / filename).resolve()
    if (
        not str(path).startswith(str(UPLOAD_DIR.resolve()))
        or not path.is_file()
        or path.suffix.lower() not in ALLOWED_IMAGE_EXT
    ):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path)


def load_study_content():
    if STUDY_CONTENT_PATH.exists():
        try:
            data = json.loads(STUDY_CONTENT_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_study_content(data):
    STUDY_CONTENT_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_donations():
    if DONATIONS_PATH.exists():
        try:
            data = json.loads(DONATIONS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def save_donations(items):
    DONATIONS_PATH.write_text(json.dumps(items, indent=2), encoding="utf-8")


@app.get("/api/study/batches")
def get_study_batches():
    content = load_study_content()
    return {"batches": content.get("batches", [])}


@app.get("/api/study/offerings")
def get_study_offerings(batch_id: str = ""):
    content = load_study_content()
    offerings = content.get("offerings", {})
    if batch_id:
        return {"offerings": offerings.get(batch_id, [])}
    return {"offerings": offerings}


@app.get("/api/study/weekly-schedule")
def get_weekly_schedule(batch_id: str = ""):
    content = load_study_content()
    schedules = content.get("weekly_schedules", {})
    if batch_id:
        return {"schedule": schedules.get(batch_id, [])}
    return {"schedules": schedules}


@app.get("/api/study/subjects")
def get_study_subjects(batch_id: str = ""):
    content = load_study_content()
    subjects = content.get("subjects", {})
    if batch_id:
        return {"subjects": subjects.get(batch_id, [])}
    return {"subjects": subjects}


@app.get("/api/study/chapters")
def get_study_chapters(subject_id: str = ""):
    content = load_study_content()
    chapters = content.get("chapters", {})
    if subject_id:
        return {"chapters": chapters.get(subject_id, [])}
    return {"chapters": chapters}


@app.get("/api/study/lectures")
def get_study_lectures(chapter_id: str = ""):
    content = load_study_content()
    lectures = content.get("lectures", {})
    if chapter_id:
        return {"lectures": lectures.get(chapter_id, [])}
    return {"lectures": lectures}


@app.post("/api/tokens/donate", status_code=201)
def donate_tokens(payload: dict):
    phone = str(payload.get("phone") or payload.get("mobile") or "").strip()
    token = str(payload.get("token") or "").strip()
    batch_name = str(payload.get("batch_name") or "").strip()

    if not phone or not token:
        raise HTTPException(status_code=400, detail="Phone number and token are required")

    record = {
        "id": uuid.uuid4().hex[:12],
        "phone": phone,
        "token": token,
        "batch_name": batch_name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }

    items = load_donations()
    items.append(record)
    save_donations(items)

    return {"success": True, "id": record["id"]}


@app.get("/api/admin/donations")
def get_admin_donations(x_admin_key: str | None = Header(default=None), x_admin_password: str | None = Header(default=None)):
    require_admin_full(x_admin_key, x_admin_password)
    items = load_donations()
    return {"donations": items, "count": len(items)}


@app.get("/")
def serve_index():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))


@app.get("/platform")
def serve_platform():
    return FileResponse(os.path.join(BASE_DIR, "platform.html"))


@app.get("/community")
def serve_community():
    return FileResponse(os.path.join(BASE_DIR, "community.html"))


@app.get("/admin")
def serve_admin():
    return FileResponse(os.path.join(BASE_DIR, "admin.html"))


@app.get("/logo.jpg")
def serve_logo():
    for name in ("logo.jpg", "logo.jpg.png"):
        logo_path = os.path.join(BASE_DIR, name)
        if os.path.exists(logo_path):
            return FileResponse(logo_path)
    raise HTTPException(status_code=404, detail="Logo not found")


@app.get("/{platform_slug}")
def serve_platform_slug(platform_slug: str):
    if platform_slug in PLATFORMS:
        return FileResponse(os.path.join(BASE_DIR, "platform.html"))
    return FileResponse(os.path.join(BASE_DIR, "index.html"))
@app.get("/api/pw/debug")
def pw_debug(token: str = ""):
    active_token = (token or os.environ.get("PW_TOKEN") or PW_TOKEN or "").strip()
    if not active_token:
        return {"has_token": False, "detail": "PW_TOKEN is empty in environment"}

    url = f"{PW_BASE}/v3/batches/my-batches?mode=1&limit=20&page=1"
    try:
        resp = requests.get(
            url,
            headers=pw_headers(active_token),
            timeout=15,
            impersonate="chrome120",
            proxies=PROXIES,
        )
        return {
            "has_token": True,
            "token_len": len(active_token),
            "status_code": resp.status_code,
            "body_preview": resp.text[:250],
        }
    except Exception as exc:
        return {
            "has_token": True,
            "error": str(exc),
        }
