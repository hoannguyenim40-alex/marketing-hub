"""Đổi thứ người dùng gõ (link, @kênh, #hashtag, từ khoá, 'đã lưu') thành địa chỉ trang để Chrome mở."""
from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qs, quote, urlsplit

HOSTS = {"facebook": "facebook.com", "instagram": "instagram.com", "threads": "threads.com", "tiktok": "tiktok.com",
         "x": "x.com", "linkedin": "linkedin.com", "youtube": "youtube.com"}
ALIAS = {"threads.net": "threads", "twitter.com": "x", "youtu.be": "youtube", "fb.com": "facebook",
         "fb.watch": "facebook"}
SEARCH = {
    "facebook": "https://www.facebook.com/search/posts?q={q}",
    "instagram": "https://www.instagram.com/explore/search/keyword/?q={q}",
    "threads": "https://www.threads.com/search?q={q}&serp_type=default",
    "tiktok": "https://www.tiktok.com/search?q={q}",
    "x": "https://x.com/search?q={q}&f=top",
    "linkedin": "https://www.linkedin.com/search/results/content/?keywords={q}",
    "youtube": "https://www.youtube.com/results?search_query={q}"}
TAG = {"facebook": "https://www.facebook.com/hashtag/{q}", "instagram": "https://www.instagram.com/explore/tags/{q}/",
       "tiktok": "https://www.tiktok.com/tag/{q}", "x": "https://x.com/hashtag/{q}",
       "youtube": "https://www.youtube.com/hashtag/{q}"}
HANDLE = {"facebook": "https://www.facebook.com/{q}", "instagram": "https://www.instagram.com/{q}/",
          "threads": "https://www.threads.com/@{q}", "tiktok": "https://www.tiktok.com/@{q}", "x": "https://x.com/{q}",
          "linkedin": "https://www.linkedin.com/in/{q}/recent-activity/all/",
          "youtube": "https://www.youtube.com/@{q}/videos"}
SAVED = {"facebook": "https://www.facebook.com/saved", "x": "https://x.com/i/bookmarks",
         "threads": "https://www.threads.com/saved", "youtube": "https://www.youtube.com/playlist?list=WL",
         "linkedin": "https://www.linkedin.com/my-items/saved-posts/",
         # Hai nơi này để mục Đã lưu dưới tên tài khoản: extension mở trang chủ, xem đang là nick nào rồi mới vào mục đó.
         "instagram": "https://www.instagram.com/", "tiktok": "https://www.tiktok.com/"}
SAVED_WORDS = {"saved", "đã lưu", "da luu", "bookmarks", "dấu trang", "xem sau", "watch later", "yêu thích", "favorites"}


def is_saved(source: str) -> bool:
    return str(source or "").strip().lower() in SAVED_WORDS


def platform_of(url: str) -> str:
    """Tên nền tảng của một link https, hoặc '' khi không thuộc 7 nền tảng."""
    try:
        u = urlsplit(url.strip())
        host = (u.hostname or "").lower()
    except ValueError:
        return ""
    if u.scheme != "https":
        return ""
    for dom, name in [(d, n) for n, d in HOSTS.items()] + list(ALIAS.items()):
        if host == dom or host.endswith("." + dom):
            return name
    return ""


def split_platform(platform, source):
    """'tiktok: #xe' thành ('tiktok', '#xe'), để một lượt trộn được nhiều nền tảng."""
    s = str(source or "").strip()
    m = re.match(r"(?i)(facebook|fb|instagram|ig|threads|tiktok|x|twitter|linkedin|youtube|yt)\s*:\s*(?!//)(.+)", s)
    return (m[1], m[2]) if m else (platform, s)


def resolve(platform: str, source: str):
    """(platform, url), hoặc ValueError với câu nói rõ phải nhập gì."""
    s = str(source or "").strip()
    p = str(platform or "").strip().lower()
    p = {"fb": "facebook", "ig": "instagram", "twitter": "x", "yt": "youtube"}.get(p, p)
    if not s:
        raise ValueError("nguồn đang trống")
    if re.match(r"(?i)^https?://", s):
        s = re.sub(r"(?i)^http://", "https://", s)
        found = platform_of(s)
        if not found:
            raise ValueError(f"link không thuộc 7 nền tảng hỗ trợ: {s[:80]}")
        return found, s
    if p not in HOSTS:
        raise ValueError(f"nguồn '{s[:40]}' không phải link nên cần platform: {', '.join(HOSTS)}")
    if is_saved(s):
        return p, SAVED[p]
    if s.startswith("#"):
        tag = re.sub(r"\s+", "", s[1:])
        return p, (TAG.get(p) or SEARCH[p]).format(q=quote(tag, safe=""))
    if s.startswith("@"):
        return p, HANDLE[p].format(q=quote(s[1:].strip(), safe=".-_"))
    return p, SEARCH[p].format(q=quote(s, safe=""))


_IDS = {"facebook": r"/(?:posts|permalink|videos|reel)/(?:[^/]+/)?([\w-]+)", "instagram": r"/(?:p|reel)/([\w-]+)",
        "threads": r"/post/([\w-]+)", "tiktok": r"/(?:video|photo)/(\d+)", "x": r"/status/(\d+)",
        "linkedin": r"urn:li:\w+:(\d+)", "youtube": r"/(?:shorts|live)/([\w-]{11})"}


def video_key(url: str):
    """(khoá ổn định của một bài, link gọn mà AVI đọc được hoặc ''). Cùng một video ở hai kiểu link cho cùng một khoá."""
    platform = platform_of(url)
    if not platform:
        return "", ""
    u = urlsplit(url)
    q, path = parse_qs(u.query), u.path.rstrip("/")
    m = re.search(_IDS[platform], path)
    vid = m[1] if m else (q.get("v") or q.get("story_fbid") or q.get("fbid") or [""])[0]
    if platform == "youtube" and (u.hostname or "").endswith("youtu.be"):
        vid = path[1:]
    if not vid:
        return f"{platform}:u{hashlib.sha256((u.netloc + path + u.query).encode()).hexdigest()[:20]}", ""
    clean = ""
    if platform == "youtube" and re.fullmatch(r"[\w-]{11}", vid):
        clean = f"https://www.youtube.com/watch?v={vid}"
    elif platform == "tiktok" and re.fullmatch(r"/@[A-Za-z0-9_.]{1,40}/video/\d{10,25}", path):
        clean = "https://www.tiktok.com" + path
    elif platform == "facebook" and re.fullmatch(r"/reel/\d{5,25}", path):
        clean = "https://www.facebook.com" + path
    return f"{platform}:{vid}", clean


_CHANNEL = {"youtube": r"/(@[^/]+|channel/[^/]+|c/[^/]+)(/(videos|shorts))?/?", "tiktok": r"/@[^/]+/?", "threads": r"/@[^/]+/?",
            "instagram": r"/(?!explore|p/|reel|accounts)[\w.]+/?", "x": r"/(?!search|hashtag|i/|home)\w+/?",
            "linkedin": r"/(in|company)/[^/]+/.*"}


def is_channel(url: str) -> bool:
    """Link là trang của đúng một kênh. Facebook thì không suy được từ link: nhóm và trang trông giống nhau."""
    rule = _CHANNEL.get(platform_of(url))
    return bool(rule and re.fullmatch(rule, urlsplit(url).path))
