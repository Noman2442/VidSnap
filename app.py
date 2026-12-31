import os
import re
import json
import subprocess
import threading
import shutil
import time
import urllib.parse
import urllib.request
import glob
import concurrent.futures

from flask import Flask, render_template, request, jsonify, send_from_directory, Response

app = Flask(__name__)

# ---- Folders ----
DOWNLOADS_FOLDER = "downloads"
PLAYLISTS_FOLDER = "playlists"
ZIP_FOLDER       = "zip_downloads"
os.makedirs(DOWNLOADS_FOLDER, exist_ok=True)
os.makedirs(PLAYLISTS_FOLDER, exist_ok=True)
os.makedirs(ZIP_FOLDER, exist_ok=True)

progress_store = {}

def run_cmd(cmd):
    creationflags = 0
    if os.name == "nt":
        creationflags = subprocess.CREATE_NO_WINDOW
    result = subprocess.run(
        cmd, creationflags=creationflags,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    return result.returncode == 0, result.stderr.decode("utf-8", errors="ignore")

def make_task_id(prefix, value):
    clean = re.sub(r'[^a-zA-Z0-9_-]', '_', value)
    return f"{prefix}_{clean[-40:]}"

def is_tiktok_or_douyin(url):
    return bool(re.search(r'tiktok\.com|vm\.tiktok|vt\.tiktok|douyin\.com|iesdouyin\.com|v\.douyin\.com', url, re.I))

def normalize_douyin_url(url):
    url = url.strip()
    if 'v.douyin.com' in url or 'iesdouyin.com' in url:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            resp = urllib.request.urlopen(req, timeout=10)
            url = resp.url
        except:
            pass
    return url

def get_tikwm_direct_link(url, mode):
    try:
        api_url = f"https://tikwm.com/api/?url={urllib.parse.quote(url)}"
        req = urllib.request.Request(api_url, headers={'User-Agent': 'Mozilla/5.0'})
        resp = urllib.request.urlopen(req, timeout=10)
        data = json.loads(resp.read())
        if data.get("code") == 0 and "data" in data:
            direct_link = data["data"].get("music") if mode == "audio" else data["data"].get("play")
            if direct_link and direct_link.startswith("/"):
                direct_link = "https://tikwm.com" + direct_link
            return direct_link
    except:
        pass
    return None

def download_direct_file(url, out_path):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=20) as response, open(out_path, 'wb') as out_file:
            shutil.copyfileobj(response, out_file)
        return True
    except Exception:
        return False

@app.route("/api/info", methods=["POST"])
def api_info():
    data = request.json
    link = (data or {}).get("link", "").strip()
    if not link:
        return jsonify({"error": "Link required"}), 400

    url_match = re.search(r'https?://[a-zA-Z0-9./\-_%?=&]+', link)
    if url_match:
        link = url_match.group(0)

    if is_tiktok_or_douyin(link):
        link = normalize_douyin_url(link)
        try:
            api_url = f"https://tikwm.com/api/?url={urllib.parse.quote(link)}"
            req = urllib.request.Request(api_url, headers={'User-Agent': 'Mozilla/5.0'})
            resp = urllib.request.urlopen(req, timeout=10)
            t_data = json.loads(resp.read())
            
            if t_data.get("code") == 0 and "data" in t_data:
                d = t_data["data"]
                if "images" in d and isinstance(d["images"], list) and len(d["images"]) > 0:
                    music_link = d.get("music", "")
                    if music_link and music_link.startswith("/"):
                        music_link = "https://tikwm.com" + music_link
                    return jsonify({
                        "is_gallery": True,
                        "images": d["images"],
                        "title": d.get("title", "Slideshow"),
                        "author": d.get("author", {}).get("nickname", "User"),
                        "thumb": d.get("author", {}).get("avatar", ""),
                        "music": music_link
                    })
                return jsonify({
                    "title": d.get("title", "Video"),
                    "author": d.get("author", {}).get("nickname", "User"),
                    "thumb": d.get("cover", ""),
                    "duration": d.get("duration", 0),
                    "platform": "Douyin" if "douyin" in link.lower() else "TikTok"
                })
        except Exception:
            pass 

    creationflags = 0
    if os.name == "nt":
        creationflags = subprocess.CREATE_NO_WINDOW

    try:
        # 🔥 COOKIES FILE LOGIC
        cookie_args = ["--cookies", "cookies.txt"] if os.path.exists("cookies.txt") else []
        cmd = ["yt-dlp", "-i"] + cookie_args + ["--add-header", "User-Agent:Mozilla/5.0", "--dump-json", "--no-playlist", link]

        if is_tiktok_or_douyin(link):
            cmd = ["yt-dlp", "-i"] + cookie_args + [
                   "--add-header", "User-Agent:Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15",
                   "--add-header", "Referer:https://www.tiktok.com/",
                   "--dump-json", "--no-playlist", link]

        result = subprocess.run(cmd, creationflags=creationflags, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        info_text = result.stdout.decode("utf-8", errors="ignore").strip()
        
        if not info_text or result.returncode != 0:
            platform_name = "Douyin" if "douyin" in link.lower() else "Video"
            return jsonify({"title": "Social Video", "author": "User", "thumb": "", "duration": 0, "platform": platform_name})

        info = json.loads(info_text.split("\n")[0])
        platform = info.get("extractor_key", "")
        if "douyin" in link.lower() or "Douyin" in platform:
            platform = "Douyin"
        
        return jsonify({
            "title":     info.get("title", "Video"),
            "author":    info.get("uploader") or info.get("channel") or "Unknown",
            "thumb":     info.get("thumbnail", ""),
            "duration":  info.get("duration", 0),
            "platform":  platform,
        })
    except Exception as e:
        return jsonify({"title": "Social Video", "author": "User", "thumb": "", "duration": 0, "platform": "Video"})

@app.route("/download-external")
def download_external():
    url = request.args.get("url")
    if not url: return "Error", 400
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        resp = urllib.request.urlopen(req, timeout=10)
        headers = {
            "Content-Disposition": "attachment; filename=VidSnip_Image.jpg",
            "Content-Type": resp.headers.get('Content-Type', 'image/jpeg')
        }
        return Response(resp.read(), headers=headers)
    except Exception as e:
        return str(e), 500

def download_with_retry(link, out_path, mode, log_fn):
    strategies = []
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    
    # 🔥 COOKIES FILE LOGIC
    cookie_args = ["--cookies", "cookies.txt"] if os.path.exists("cookies.txt") else []

    if mode == "video":
        strategies.append(["yt-dlp", "-i"] + cookie_args + ["--add-header", f"User-Agent:{ua}", "-f", "bestvideo+bestaudio/best", "--merge-output-format", "mp4", "--retries", "2", "--no-abort-on-error", "-o", out_path, link])
        strategies.append(["yt-dlp", "-i"] + cookie_args + ["--add-header", f"User-Agent:{ua}", "-f", "best", "--retries", "1", "-o", out_path, link])
    else:
        strategies.append(["yt-dlp", "-i"] + cookie_args + ["--add-header", f"User-Agent:{ua}", "-x", "--audio-format", "mp3", "--audio-quality", "0", "--retries", "2", "--no-abort-on-error", "-o", out_path, link])

    for attempt, cmd in enumerate(strategies, start=1):
        success, err = run_cmd(cmd)
        if success: return True
        time.sleep(1)
    return False

def download_single_task(task_id, link, mode):
    progress_store[task_id] = {"percent": 0, "status": "running", "log": [], "zip_url": None}
    def log(msg): progress_store[task_id]["log"].append(msg)

    try:
        url_match = re.search(r'https?://[a-zA-Z0-9./\-_%?=&]+', link)
        if url_match: link = url_match.group(0)

        ext = "mp3" if mode == "audio" else "mp4"
        exact_filename = f"{task_id}.{ext}"
        final_out_path = os.path.join(DOWNLOADS_FOLDER, exact_filename)

        if is_tiktok_or_douyin(link):
            link = normalize_douyin_url(link)
            log("🇨🇳 Douyin/TikTok detected...")
            direct_url = get_tikwm_direct_link(link, mode)
            if direct_url:
                log("⚡ Direct VIP download started...")
                if download_direct_file(direct_url, final_out_path):
                    log("✅ Direct download successful!")
                    progress_store[task_id]["zip_url"] = f"/get-file/downloads/{exact_filename}"
                    progress_store[task_id]["status"]  = "done"
                    progress_store[task_id]["percent"] = 100
                    return

        log(f"⚡ Standard {ext.upper()} download starting...")
        yt_out_template = os.path.join(DOWNLOADS_FOLDER, f"{task_id}.%(ext)s")
        success = download_with_retry(link, yt_out_template, mode, log)

        if success:
            found_files = glob.glob(os.path.join(DOWNLOADS_FOLDER, f"{task_id}.*"))
            if found_files:
                actual_name = os.path.basename(found_files[0])
                log("✅ Done!")
                progress_store[task_id]["zip_url"] = f"/get-file/downloads/{urllib.parse.quote(actual_name)}"
            else:
                log("✅ Done! (File path generated)")
                progress_store[task_id]["zip_url"] = f"/get-file/downloads/{exact_filename}"
            
            progress_store[task_id]["status"]  = "done"
            progress_store[task_id]["percent"] = 100
        else:
            log("❌ Download failed. Video may be private.")
            progress_store[task_id]["status"] = "error"

    except Exception as e:
        log(f"❌ Error: {str(e)}")
        progress_store[task_id]["status"] = "error"

def download_playlist_task(task_id, username, platform, mode):
    if platform == "douyin":
        url = f"https://www.douyin.com/user/{username}"
    elif platform == "instagram":
        url = f"https://www.instagram.com/{username}/"
    elif platform == "facebook":
        url = f"https://www.facebook.com/{username}/videos"
    else: 
        url = f"https://www.tiktok.com/@{username}"

    folder = os.path.join(PLAYLISTS_FOLDER, f"{platform}_{username}")
    os.makedirs(folder, exist_ok=True)

    progress_store[task_id] = {"percent": 0, "status": "running", "log": [], "zip_url": None}
    
    log_lock = threading.Lock()
    def log(msg):
        with log_lock:
            progress_store[task_id]["log"].append(msg)

    try:
        log(f"Fetching videos for @{username} on {platform.capitalize()}...")
        
        # 🔥 COOKIES FILE LOGIC
        cookie_arg = '--cookies cookies.txt ' if os.path.exists('cookies.txt') else ''
        cmd_str = f'yt-dlp -i {cookie_arg}--add-header "User-Agent:Mozilla/5.0" --add-header "Referer:https://www.douyin.com/" --flat-playlist --print "%(url)s" "{url}"'
        
        raw_output = ""
        try:
            if os.name == "nt":
                raw_output = subprocess.check_output(cmd_str, shell=True, creationflags=subprocess.CREATE_NO_WINDOW, stderr=subprocess.STDOUT).decode("utf-8", errors="ignore")
            else:
                raw_output = subprocess.check_output(cmd_str, shell=True, stderr=subprocess.STDOUT).decode("utf-8", errors="ignore")
        except subprocess.CalledProcessError as e:
            raw_output = e.output.decode("utf-8", errors="ignore")

        links = [line.strip() for line in raw_output.split("\n") if line.strip().startswith("http")]
        links = list(dict.fromkeys(links)) 
        
        total = len(links)
        if total == 0:
            log("❌ No playlist found. Account may be private, require cookies.txt, or invalid UID.")
            progress_store[task_id]["status"] = "error"
            return

        log(f"Found {total} videos. Starting FAST download (3 at a time)...")
        
        failed_videos = []
        completed_count = 0

        def process_link(item):
            nonlocal completed_count
            i, link = item
            out_path = f"{folder}/video_{i:03d}.%(ext)s" if mode == "video" else f"{folder}/audio_{i:03d}.%(ext)s"
            
            success = download_with_retry(link, out_path, mode, lambda m: None)
            
            with log_lock:
                completed_count += 1
                progress_store[task_id]["percent"] = int((completed_count / total) * 80)
                if success:
                    log(f"✅ Done [{i}/{total}]")
                else:
                    failed_videos.append((i, link))
                    log(f"❌ Failed [{i}/{total}]")

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            items = list(enumerate(links, start=1))
            executor.map(process_link, items)

        if failed_videos:
            log(f"\nRetrying {len(failed_videos)} failed videos...")
            time.sleep(2)
            still_failed = []
            for idx, (i, link) in enumerate(failed_videos, start=1):
                out_path = f"{folder}/video_{i:03d}.%(ext)s" if mode == "video" else f"{folder}/audio_{i:03d}.%(ext)s"
                success = download_with_retry(link, out_path, mode, lambda m: None)
                with log_lock:
                    pct = 80 + int((idx / len(failed_videos)) * 10)
                    progress_store[task_id]["percent"] = pct
                    if success:
                        log(f"✅ Retry succeeded! [{i}/{total}]")
                    else:
                        still_failed.append(i)
                        log(f"❌ Permanently failed [{i}/{total}]")
        else:
            still_failed = []

        downloaded = total - len(still_failed)
        if downloaded == 0:
            log("No videos could be downloaded.")
            progress_store[task_id]["status"] = "error"
            return

        log(f"\n{downloaded}/{total} videos downloaded. Creating ZIP...")
        zip_filename = f"{platform}_{username}_{mode}_playlist"
        zip_filepath = os.path.join(ZIP_FOLDER, zip_filename)
        shutil.make_archive(zip_filepath, "zip", folder)
        shutil.rmtree(folder)

        log("✅ ZIP ready!")
        progress_store[task_id]["zip_url"] = f"/get-zip/{urllib.parse.quote(zip_filename+'.zip')}"
        progress_store[task_id]["status"]  = "done"
        progress_store[task_id]["percent"] = 100

        def file_destroyer(path):
            full = path + ".zip"
            if os.path.exists(full):
                os.remove(full)
                
        # 20 minutes timer (1200 seconds)
        threading.Timer(1200, file_destroyer, args=[zip_filepath]).start()

    except Exception as e:
        log(f"System Error: {str(e)}")
        progress_store[task_id]["status"] = "error"

@app.route("/")
def index(): return render_template("index.html")

@app.route("/playlist")
def playlist_page(): return render_template("playlist.html")

@app.route("/download/single", methods=["POST"])
def download_single():
    data = request.json
    link = data.get("link", "").strip()
    mode = data.get("mode", "video").strip()
    if mode not in ("video", "audio"): mode = "video"
    if not link: return jsonify({"error": "Link required"}), 400
    task_id = make_task_id("single", link + mode)
    t = threading.Thread(target=download_single_task, args=(task_id, link, mode), daemon=True)
    t.start()
    return jsonify({"task_id": task_id})

@app.route("/download/playlist", methods=["POST"])
def download_playlist():
    data = request.json
    username = data.get("username", "").strip().lstrip("@")
    platform = data.get("platform", "tiktok").strip().lower()
    mode = data.get("mode", "video")
    if platform not in ("tiktok", "instagram", "facebook", "douyin"): platform = "tiktok"
    if not username: return jsonify({"error": "Username required"}), 400
    task_id = make_task_id(f"{platform}_{username}", mode)
    t = threading.Thread(target=download_playlist_task, args=(task_id, username, platform, mode), daemon=True)
    t.start()
    return jsonify({"task_id": task_id})

@app.route("/progress/<task_id>")
def get_progress(task_id):
    return jsonify(progress_store.get(task_id, {"percent": 0, "status": "waiting", "log": [], "zip_url": None}))

@app.route("/files")
def list_files():
    result = {"playlists": {}}
    if os.path.exists(DOWNLOADS_FOLDER): result["downloads"] = os.listdir(DOWNLOADS_FOLDER)
    if os.path.exists(ZIP_FOLDER): result["zip_files"] = os.listdir(ZIP_FOLDER)
    return jsonify(result)

@app.route("/get-file/downloads/<filename>")
def serve_download(filename): return send_from_directory(DOWNLOADS_FOLDER, filename, as_attachment=True)

@app.route("/get-zip/<filename>")
def serve_zip(filename): return send_from_directory(ZIP_FOLDER, filename, as_attachment=True)

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=7860)