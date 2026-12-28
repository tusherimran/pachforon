#!/usr/bin/env python3
"""পাঁচফোড়ন ওয়েবসাইটের আপলোড করা ছবি রিপোতে সিঙ্ক করে।

লাইভ মেনু API থেকে খাবার, লোগো ও হিরো ছবির Drive লিংক নেয়।
ম্যাপিংয়ে না থাকা নতুন ছবি নামিয়ে ছোট মাপে WebP করে public/assets
ফোল্ডারে রাখে, public/index.html এর ম্যাপিং হালনাগাদ করে, মেনু থেকে
সরে যাওয়া ছবির পুরনো ফাইল মোছে। Deploy এই স্ক্রিপ্ট করে না, GitHub
Actions workflow বদল দেখলে Firebase deploy করে তারপর commit করে।

বদল হলে GITHUB_OUTPUT এ changed=true লেখে, না হলে changed=false।
নতুন ছবি নামাতে না পারলে সেটি ম্যাপিংয়ে আসে না, ওয়েবসাইট আগের মতোই
Drive লিংক থেকে ছবি দেখায়, পরের রানে আবার চেষ্টা হয়।
"""

import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

API_URL = (
    "https://script.google.com/macros/s/"
    "AKfycbzTdSZKXCEbtzQgw83EDRSbBTGruhMiBd-bNO61qUIcadITZWMn_6x-bWpraAUmJ4zcww"
    "/exec?action=menu"
)

BASE = Path(__file__).resolve().parent            # রিপোর মূল ফোল্ডার
PUBLIC = BASE / "public"
PUBLIC_HTML = PUBLIC / "index.html"
PUBLIC_ASSETS = PUBLIC / "assets"

MAP_START = "/*UPLOADED_IMAGE_MAP_START*/"
MAP_END = "/*UPLOADED_IMAGE_MAP_END*/"

# ভূমিকা অনুযায়ী সর্বোচ্চ প্রস্থ: কার্ডে 800, লোগোতে 512, হিরোতে 1000 যথেষ্ট।
MAX_WIDTH = {"food": 800, "logo": 512, "hero": 1000}
WEBP_QUALITY = 78

DRIVE_ID_RE = re.compile(r"(?:[?&]id=|/file/d/|/d/)([A-Za-z0-9_-]{10,})")


def drive_id(url):
    if not isinstance(url, str):
        return None
    if "drive.google.com" not in url and "docs.google.com" not in url:
        return None
    m = DRIVE_ID_RE.search(url)
    return m.group(1) if m else None


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    last_err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            if len(data) < 100:
                raise ValueError("খুব ছোট উত্তর, %d বাইট" % len(data))
            return data
        except Exception as err:  # নেটওয়ার্কের সাময়িক সমস্যায় আবার চেষ্টা
            last_err = err
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise last_err


def optimize(data, role):
    """ছবি ছোট মাপে WebP করে বাইট ফেরত দেয়।"""
    from PIL import Image, ImageOps

    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)
    max_w = MAX_WIDTH.get(role, 800)
    if img.width > max_w:
        img = img.resize(
            (max_w, max(1, round(img.height * max_w / img.width))),
            Image.LANCZOS,
        )
    if img.mode in ("RGBA", "LA") or (
        img.mode == "P" and "transparency" in img.info
    ):
        img = img.convert("RGBA")
    else:
        img = img.convert("RGB")
    out = io.BytesIO()
    img.save(out, "WEBP", quality=WEBP_QUALITY, method=6)
    return out.getvalue(), img.size


def valid_image(path):
    try:
        from PIL import Image

        with Image.open(path) as img:
            img.verify()
        return path.stat().st_size > 100
    except Exception:
        return False


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_mapping(html_text):
    start = html_text.find(MAP_START)
    end = html_text.find(MAP_END)
    if start == -1 or end == -1 or end < start:
        raise SystemExit(
            "index.html এ ছবির ম্যাপিংয়ের জায়গা পাওয়া যায়নি, থামানো হলো।"
        )
    block = html_text[start + len(MAP_START):end].strip()
    mapping = json.loads(block) if block else {}
    if not isinstance(mapping, dict):
        raise SystemExit("index.html এর ছবির ম্যাপিং ঠিক নেই, থামানো হলো।")
    return mapping


def write_mapping(html_text, mapping):
    start = html_text.find(MAP_START)
    end = html_text.find(MAP_END)
    block = json.dumps(mapping, ensure_ascii=False, sort_keys=True)
    return html_text[:start + len(MAP_START)] + block + html_text[end:]


def collect_uploads(menu):
    """Drive আইডি অনুযায়ী আপলোড করা ছবির তালিকা: id -> (ভূমিকা, নামের ভিত্তি)"""
    uploads = {}
    other_links = 0

    def add(url, role, base_name):
        nonlocal other_links
        if not url or not isinstance(url, str):
            return
        did = drive_id(url)
        if not did:
            if url.startswith("http"):
                other_links += 1
            return
        # একই ছবি একাধিক জায়গায় থাকলে প্রথম ভূমিকাই থাকে।
        uploads.setdefault(did, (role, base_name))

    for item in menu.get("items") or []:
        if isinstance(item, dict):
            safe = re.sub(r"[^A-Za-z0-9_-]+", "", str(item.get("id") or "item"))
            add(item.get("imageUrl"), "food", "food-" + (safe or "item"))
    for pop in menu.get("popular") or []:
        if isinstance(pop, dict):
            safe = re.sub(r"[^A-Za-z0-9_-]+", "", str(pop.get("id") or "item"))
            add(pop.get("imageUrl"), "food", "food-" + (safe or "item"))
    settings = menu.get("settings") or {}
    add(settings.get("logoUrl"), "logo", "logo")
    for url in settings.get("heroImages") or []:
        add(url, "hero", "hero")
    return uploads, other_links


def target_name(did, base_name):
    # Drive আইডির ছোট হ্যাশ থাকায় ছবি বদলালে নতুন ফাইল হয়,
    # পুরনো ক্যাশের ছবি আটকে থাকে না।
    short = hashlib.sha256(did.encode()).hexdigest()[:6]
    return "%s-%s.webp" % (base_name, short)


def set_output(changed):
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("changed=%s\n" % ("true" if changed else "false"))


def main():
    menu = fetch_json(API_URL)
    if not menu.get("ok") or not menu.get("items"):
        print("::error::লাইভ মেনু ঠিকমতো পাওয়া যায়নি, কিছু বদলানো হয়নি।")
        set_output(False)
        return 1
    print("লাইভ মেনুতে খাবার: %dটি" % len(menu["items"]))

    uploads, other_links = collect_uploads(menu)
    print("আপলোড করা Drive ছবি: %dটি" % len(uploads))
    if other_links:
        print("Drive ছাড়া অন্য লিংকের ছবি: %dটি, সেগুলো আগের মতোই চলবে।" % other_links)

    html_text = PUBLIC_HTML.read_text(encoding="utf-8")
    old_mapping = read_mapping(html_text)
    PUBLIC_ASSETS.mkdir(parents=True, exist_ok=True)

    new_mapping = {}
    downloaded = []
    failed = []
    for did, (role, base_name) in sorted(uploads.items()):
        existing = old_mapping.get(did)
        if existing and valid_image(PUBLIC_ASSETS / Path(existing).name):
            new_mapping[did] = existing
            continue
        name = target_name(did, base_name)
        url = "https://drive.google.com/thumbnail?id=%s&sz=w1600" % did
        try:
            raw = download(url)
            data, size = optimize(raw, role)
        except Exception as err:
            failed.append((did, base_name, str(err)))
            print("::warning::নামানো যায়নি: %s (%s)" % (base_name, err))
            continue
        atomic_write(PUBLIC_ASSETS / name, data)
        new_mapping[did] = "assets/" + name
        downloaded.append(name)
        print(
            "নতুন ছবি: %s, %dx%d, %d KB"
            % (name, size[0], size[1], max(1, round(len(data) / 1024)))
        )

    # মেনু থেকে সরে যাওয়া ছবির পুরনো ফাইল মুছে ফেলা হয়।
    kept_files = {Path(p).name for p in new_mapping.values()}
    pruned = []
    for path in old_mapping.values():
        name = Path(path).name
        if name not in kept_files and (PUBLIC_ASSETS / name).exists():
            (PUBLIC_ASSETS / name).unlink()
            pruned.append(name)
            print("পুরনো ছবি মোছা: " + name)

    changed = bool(downloaded or pruned)
    if new_mapping != old_mapping:
        atomic_write(PUBLIC_HTML, write_mapping(html_text, new_mapping).encode())
        print("ম্যাপিং হালনাগাদ: %dটি ছবি" % len(new_mapping))
        changed = True

    set_output(changed)
    if failed:
        print(
            "::warning::%dটি ছবি নামানো যায়নি, সেগুলো Drive লিংক থেকেই চলবে, "
            "পরের রানে আবার চেষ্টা হবে।" % len(failed)
        )
    print(
        "শেষ: নতুন %dটি, মোট ম্যাপিং %dটি, মোছা %dটি, বদল %s।"
        % (len(downloaded), len(new_mapping), len(pruned), "আছে" if changed else "নেই")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
