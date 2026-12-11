#!/usr/bin/env python3
"""Turn a Google Meet celebration-call recording into testimonial files.

Two steps, both run by .github/workflows/celebration-testimonial.yml:

  python3 scripts/process_recording.py transcribe testimonials/<slug>/request.json
      Downloads the recording from Google Drive (service account), then writes
      testimonials/<slug>/transcript.json  timestamped lines (seconds)
      testimonials/<slug>/transcript.txt   the same, easy to read
      testimonials/<slug>/frames.jpg       contact sheet, one frame every 20s
      testimonials/<slug>/frames.json      the time of each tile in frames.jpg

  python3 scripts/process_recording.py render testimonials/<slug>/edit.json
      Cuts the kept segments into the site video and makes the images:
      root/assets/video/<slug>-testimonial-720p.mp4 and -poster.jpg
      {egor,mandy}/assets/stories/headshot_<slug>.webp and loomposter_<slug>.webp
      root/testimonials/assets/cropped/headshot_<slug>.png

The raw recording is never committed; it's downloaded to a temp folder.
Needs: ffmpeg, and pip packages google-auth requests faster-whisper opencv-python-headless pillow.
Env: GDRIVE_SA_JSON = the service account's JSON key.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MAX_VIDEO_BYTES = 90 * 1024 * 1024  # GitHub refuses files over 100 MB


def run(cmd):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True)


def download(file_id, dest):
    import google.auth.transport.requests
    from google.oauth2 import service_account

    info = json.loads(os.environ["GDRIVE_SA_JSON"])
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/drive.readonly"])
    session = google.auth.transport.requests.AuthorizedSession(creds)
    url = f"https://www.googleapis.com/drive/v3/files/{file_id}"
    r = session.get(url, params={"alt": "media", "supportsAllDrives": "true"}, stream=True, timeout=600)
    if r.status_code == 404:
        sys.exit(
            f"ERROR: the service account ({info.get('client_email')}) can't see Drive file {file_id}. "
            "Share the Meet Recordings folder it's in with that email (Viewer).")
    r.raise_for_status()
    with open(dest, "wb") as f:
        for chunk in r.iter_content(8 * 1024 * 1024):
            f.write(chunk)
    print(f"downloaded {Path(dest).stat().st_size / 1e6:.0f} MB", flush=True)


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return float(out)


def hms(t):
    t = int(t)
    return f"{t // 3600:d}:{t % 3600 // 60:02d}:{t % 60:02d}"


# ---------- transcribe ----------

def transcribe(req_path):
    req = json.loads(Path(req_path).read_text())
    out_dir = Path(req_path).parent
    with tempfile.TemporaryDirectory() as tmp:
        rec = Path(tmp) / "recording.mp4"
        download(req["recording_file_id"], rec)
        wav = Path(tmp) / "audio.wav"
        run(["ffmpeg", "-v", "error", "-y", "-i", rec, "-ac", "1", "-ar", "16000", wav])

        from faster_whisper import WhisperModel
        model = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(wav), language="en", vad_filter=True)
        lines = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments]
        (out_dir / "transcript.json").write_text(json.dumps(lines, indent=1, ensure_ascii=False))
        (out_dir / "transcript.txt").write_text(
            "".join(f"[{hms(l['start'])} {l['start']:.1f}-{l['end']:.1f}] {l['text']}\n" for l in lines))

        contact_sheet(rec, out_dir)
    print(f"transcribed {len(lines)} lines")


def contact_sheet(rec, out_dir, every=20, cols=6, tile_w=320):
    import cv2
    import numpy as np

    total = duration(rec)
    times = [t for t in range(5, int(total), every)][:120]
    cap = cv2.VideoCapture(str(rec))
    tiles = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        h, w = frame.shape[:2]
        tile = cv2.resize(frame, (tile_w, int(h * tile_w / w)), interpolation=cv2.INTER_AREA)
        cv2.putText(tile, hms(t), (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(tile, hms(t), (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append((t, tile))
    cap.release()
    th = tiles[0][1].shape[0]
    rows = math.ceil(len(tiles) / cols)
    sheet = np.zeros((rows * th, cols * tile_w, 3), np.uint8)
    for i, (_, tile) in enumerate(tiles):
        r, c = divmod(i, cols)
        sheet[r * th:(r + 1) * th, c * tile_w:(c + 1) * tile_w] = tile
    cv2.imwrite(str(out_dir / "frames.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 70])
    (out_dir / "frames.json").write_text(json.dumps({"every_seconds": every, "columns": cols, "times": [t for t, _ in tiles]}))


# ---------- render ----------

def grab(rec, t, path):
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", rec, "-frames:v", "1", "-q:v", "2", path])


def headshot(rec, spec, tmp):
    """Square crop of the client's face. spec['headshot'] = {t, box: [x, y, w, h] as 0-1 fractions} or just {t}."""
    import cv2

    hs = spec["headshot"]
    frame_path = Path(tmp) / "hs.jpg"
    grab(rec, hs["t"], frame_path)
    img = cv2.imread(str(frame_path))
    H, W = img.shape[:2]
    if hs.get("box"):
        x, y, w, h = hs["box"]
        cx, cy, side = (x + w / 2) * W, (y + h / 2) * H, max(w * W, h * H)
    else:
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if cascade.empty():
            sys.exit("ERROR: OpenCV face model didn't load; set headshot.box in edit.json")
        faces = cascade.detectMultiScale(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 1.1, 6, minSize=(60, 60))
        if len(faces) == 0:
            sys.exit(f"ERROR: no face found at {hs['t']}s; set headshot.box in edit.json")
        fx, fy, fw, fh = max(faces, key=lambda f: f[2] * f[3])
        cx, cy, side = fx + fw / 2, fy + fh / 2 - 0.1 * fh, fw * 2.2  # head and shoulders
    side = min(side, W, H)
    x0 = int(min(max(cx - side / 2, 0), W - side))
    y0 = int(min(max(cy - side / 2, 0), H - side))
    return img[y0:y0 + int(side), x0:x0 + int(side)]


def render(edit_path):
    import cv2
    from PIL import Image

    spec = json.loads(Path(edit_path).read_text())
    slug = spec["slug"]
    req = json.loads((Path(edit_path).parent / "request.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        rec = Path(tmp) / "recording.mp4"
        download(req["recording_file_id"], rec)

        # images (made even when there's no video: every page needs a headshot)
        face = headshot(rec, spec, tmp)
        face_rgb = Image.fromarray(cv2.cvtColor(face, cv2.COLOR_BGR2RGB))
        out_png = REPO / f"root/testimonials/assets/cropped/headshot_{slug}.png"
        face_rgb.resize((400, 400), Image.LANCZOS).save(out_png)
        for site in ("egor", "mandy"):
            face_rgb.resize((320, 320), Image.LANCZOS).save(REPO / f"{site}/assets/stories/headshot_{slug}.webp", quality=82)

        if not spec.get("video"):
            print("video: off (client didn't want one), images only")
            return

        segs = spec["segments"]
        if not segs:
            sys.exit("ERROR: video is on but segments is empty")
        total = sum(e - s for s, e in segs)
        print(f"keeping {len(segs)} segments, {total / 60:.1f} min", flush=True)

        # Encode each kept segment on its own (seeking straight to it, so memory
        # stays small however long the call is), with a short audio fade so the
        # cuts don't click, then join them without re-encoding.
        out_mp4 = REPO / f"root/assets/video/{slug}-testimonial-720p.mp4"
        for crf in (26, 30, 34):
            pieces = []
            for i, (s, e) in enumerate(segs):
                d = e - s
                piece = Path(tmp) / f"part{i:03d}.mp4"
                run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s:.2f}", "-i", rec, "-t", f"{d:.2f}",
                     "-vf", "scale=-2:720,fps=30",
                     "-af", f"afade=t=in:d=0.08,afade=t=out:st={max(d - 0.08, 0):.2f}:d=0.08",
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
                     "-c:a", "aac", "-b:a", "96k", "-ar", "48000", "-ac", "2", piece])
                pieces.append(piece)
            listing = Path(tmp) / "parts.txt"
            listing.write_text("".join(f"file '{p}'\n" for p in pieces))
            run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing,
                 "-c", "copy", "-movflags", "+faststart", out_mp4])
            if out_mp4.stat().st_size <= MAX_VIDEO_BYTES:
                break
        else:
            sys.exit("ERROR: video is still over 90 MB; keep fewer or shorter segments")
        print(f"video {out_mp4.stat().st_size / 1e6:.1f} MB")

        # poster: a frame from the finished video (time inside the cut)
        poster_jpg = REPO / f"root/assets/video/{slug}-testimonial-poster.jpg"
        grab(out_mp4, spec.get("poster_t", 3), poster_jpg)
        poster = Image.open(poster_jpg).convert("RGB")
        poster = poster.resize((1280, 720), Image.LANCZOS)
        poster.save(poster_jpg, quality=80)
        for site in ("egor", "mandy"):
            poster.save(REPO / f"{site}/assets/stories/loomposter_{slug}.webp", quality=78)


if __name__ == "__main__":
    step, path = sys.argv[1], sys.argv[2]
    {"transcribe": transcribe, "render": render}[step](path)
