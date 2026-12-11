#!/usr/bin/env python3
"""Add one client testimonial to every Hired in Data page that shows stories.

Usage:
    python3 scripts/add_testimonial.py testimonials/<slug>/edit.json [--repo .] [--check]

The edit.json (written by the celebration-call automation, or by hand) says
what the story says and where it goes. See testimonials/README.md for the
format. Images and the video must already exist (scripts/process_recording.py
makes them); this script only edits HTML.

Pages, newest story first:
  root/testimonials/index.html  card + story section          (always)
  egor/thanks/index.html        card + story                  (always)
  mandy/thanks/index.html       card + story                  (always)
  egor/index.html               revolving card + story dialog (host == egor)
  mandy/index.html              revolving card + story dialog (host == mandy)

Running it twice does nothing the second time: a page that already has
the story (same id) is skipped. "pages" in edit.json can turn any page off.
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

BADGES = {
    "entryLevel": "Entry Level",
    "experienced": "Experienced",
    "transitions": "Transition",
}


def esc(s):
    """Escape plain text for HTML, using the curly apostrophe the pages use."""
    return html.escape(str(s), quote=False).replace("'", "&rsquo;")


def ul(items):
    return "<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"


def insert_before_first(text, marker, block, what, path):
    i = text.find(marker)
    if i < 0:
        sys.exit(f"ERROR: couldn't find {what} in {path} (looked for {marker!r})")
    # keep the marker's indentation
    line_start = text.rfind("\n", 0, i) + 1
    return text[:line_start] + block + text[line_start:]


def bump_clients_count(text):
    return re.sub(r"(\d+)( Hired in Data clients)", lambda m: f"{int(m.group(1)) + 1}{m.group(2)}", text, count=1)


# ---------- blocks ----------

def testimonials_card(t):
    c = t["card"]
    return (
        f'      <button class="story-card" style="--i:0" data-target="story-{t["slug"]}" onclick="jumpTo(\'story-{t["slug"]}\')">\n'
        f'        <img src="assets/cropped/headshot_{t["slug"]}.png" alt="{esc(t["name"])}" loading="lazy">\n'
        f'        <div class="card-stat">{esc(c["stat"])}</div>\n'
        f'        <div class="card-name">{esc(t["name"])}</div>\n'
        f'        <div class="card-micro">{esc(c["micro"])}</div>\n'
        f'        <div class="card-badge badge-{c["badge"]}">{BADGES[c["badge"]]}</div>\n'
        f"      </button>\n\n"
    )


def testimonials_story(t):
    s, slug, name = t["story"], t["slug"], esc(t["name"])
    video = ""
    if t.get("video"):
        video = (
            f'\n      <div class="proof-row reveal"><div class="video-embed"><video controls playsinline preload="none" '
            f'poster="/assets/video/{slug}-testimonial-poster.jpg"><source src="/assets/video/{slug}-testimonial-720p.mp4" '
            f'type="video/mp4"></video></div></div>'
        )
    return (
        f'    <section class="story" id="story-{slug}">\n'
        f'      <div class="story-hero reveal">\n'
        f'        <img class="hero-photo" src="assets/cropped/headshot_{slug}.png" alt="{name}">\n'
        f'        <div class="hero-text">\n'
        f'          <div class="kicker">Client Story: {name}</div>\n'
        f'          <h2>{esc(s["title"])}</h2>\n'
        f"        </div>\n"
        f"      </div>\n\n"
        f'      <div class="three-col reveal">\n'
        f'        <div class="card card-challenges">\n'
        f"          <h3>{name}&rsquo;s challenges</h3>\n"
        f'          {ul(s["challenges"])}\n'
        f"        </div>\n"
        f'        <div class="card card-focus">\n'
        f"          <h3>What we focused on</h3>\n"
        f'          {ul(s["focus"])}\n'
        f"        </div>\n"
        f'        <div class="card card-results">\n'
        f"          <h3>Results</h3>\n"
        f'          {ul(s["results"])}\n'
        f"        </div>\n"
        f"      </div>\n"
        f"{video}\n"
        f"    </section>\n"
    )


def thanks_card(t):
    c = t["card"]
    return (
        f'          <a class="scard" href="#story-{t["slug"]}">\n'
        f'          <img src="/assets/stories/headshot_{t["slug"]}.webp" alt="{esc(t["name"])}" loading="lazy" decoding="async">\n'
        f'          <span class="scard-stat">{esc(c["stat"])}</span>\n'
        f'          <span class="scard-name">{esc(t["name"])}</span>\n'
        f'          <span class="scard-micro">{esc(c["micro"])}</span>\n'
        f'            <span class="card-badge badge-{c["badge"]}">{BADGES[c["badge"]]}</span>\n'
        f"          </a>\n"
    )


def story_inner(t, img_prefix):
    s, slug, name = t["story"], t["slug"], esc(t["name"])
    kicker = f"Client story: {name}"
    if s.get("kicker"):
        kicker += f" &middot; {esc(s['kicker'])}"
    return (
        f"          \n"
        f'            <div class="story-hero">\n'
        f'              <img class="hero-photo" src="{img_prefix}assets/stories/headshot_{slug}.webp" alt="{name}" width="320" height="320" loading="lazy">\n'
        f'              <div class="hero-text">\n'
        f'                <p class="kicker">{kicker}</p>\n'
        f'                <h3>{esc(s["title"])}</h3>\n'
        f"              </div>\n"
        f"            </div>\n"
        f'          <div class="three-col">\n'
        f'            <div class="card"><h4>{name}&rsquo;s challenges</h4>{ul(s["challenges"])}</div>\n'
        f'            <div class="card"><h4>What we focused on</h4>{ul(s["focus"])}</div>\n'
        f'            <div class="card"><h4>Results</h4>{ul(s["results"])}</div>\n'
        f"          </div>\n"
    )


def thanks_story(t):
    slug = t["slug"]
    video = ""
    if t.get("video"):
        video = (
            f'          <div class="proof-row"><div class="video-embed"><video controls playsinline preload="none" '
            f'poster="/assets/stories/loomposter_{slug}.webp"><source src="https://hiredindata.com/assets/video/{slug}-testimonial-720p.mp4" '
            f'type="video/mp4"></video></div></div>\n'
        )
    return f'        <article class="story" id="story-{slug}">\n' + story_inner(t, "/") + video + "        </article>\n"


def landing_card(t, hidden):
    c = t["card"]
    extra = ' aria-hidden="true" tabindex="-1"' if hidden else ""
    return (
        f'        <button type="button" class="scard" data-story="{t["slug"]}" aria-haspopup="dialog"{extra}>\n'
        f'          <img src="assets/stories/headshot_{t["slug"]}.webp" alt="" width="320" height="320" loading="lazy" decoding="async">\n'
        f'          <span class="scard-stat">{esc(c["stat"])}</span>\n'
        f'          <span class="scard-name">{esc(t["name"])}</span>\n'
        f'          <span class="scard-micro">{esc(c["micro"])}</span>\n'
        f"        </button>\n"
    )


def landing_dialog(t):
    slug, name = t["slug"], esc(t["name"])
    data = ""
    if t.get("video"):
        data = (
            f' data-video="https://hiredindata.com/assets/video/{slug}-testimonial-720p.mp4"'
            f' data-poster="assets/stories/loomposter_{slug}.webp"'
        )
    slot = '          <div class="proof-row" data-video-slot></div>\n' if t.get("video") else ""
    return (
        f'    <dialog class="story-dialog" id="dlg-{slug}" aria-label="Client story: {name}"{data}>\n'
        f'      <button type="button" class="dialog-close" aria-label="Close">&times;</button>\n'
        f'      <div class="dialog-body">\n'
        f'        <article class="story">\n'
        + story_inner(t, "")
        + slot
        + "        </article></div>\n"
        "    </dialog>\n"
    )


# ---------- page editors ----------

def renumber_cards(text):
    n = iter(range(10_000))
    return re.sub(r'(<button class="story-card" style="--i:)\d+(")', lambda m: f"{m.group(1)}{next(n)}{m.group(2)}", text)


def edit_testimonials(text, t, path):
    text = insert_before_first(text, '<button class="story-card"', testimonials_card(t), "the first story card", path)
    text = renumber_cards(text)
    text = insert_before_first(text, '<section class="story" id="story-', testimonials_story(t), "the first story", path)
    return bump_clients_count(text)


def edit_thanks(text, t, path):
    text = insert_before_first(text, '<a class="scard" href="#story-', thanks_card(t), "the first story card", path)
    text = insert_before_first(text, '<article class="story" id="story-', thanks_story(t), "the first story", path)
    return bump_clients_count(text)


def edit_landing(text, t, path):
    text = insert_before_first(text, '<button type="button" class="scard" data-story=', landing_card(t, False), "the first revolving card", path)
    hidden_marker = 'aria-haspopup="dialog" aria-hidden="true" tabindex="-1">'
    i = text.find(hidden_marker)
    if i >= 0:  # the marquee repeats every card once, hidden, so it loops seamlessly
        start = text.rfind('<button type="button" class="scard"', 0, i)
        line_start = text.rfind("\n", 0, start) + 1
        text = text[:line_start] + landing_card(t, True) + text[line_start:]
    text = insert_before_first(text, '<dialog class="story-dialog"', landing_dialog(t), "the first story dialog", path)
    # keep the marquee speed per card about the same (~10s a card)
    text = re.sub(r'(class="marquee-track" style="--speed:)(\d+)(s")', lambda m: f"{m.group(1)}{int(m.group(2)) + 10}{m.group(3)}", text, count=1)
    return text


PAGES = [
    ("testimonials", "root/testimonials/index.html", edit_testimonials),
    ("egor_thanks", "egor/thanks/index.html", edit_thanks),
    ("mandy_thanks", "mandy/thanks/index.html", edit_thanks),
    ("egor_landing", "egor/index.html", edit_landing),
    ("mandy_landing", "mandy/index.html", edit_landing),
]


def needed_assets(t, page):
    s = t["slug"]
    out = []
    if page == "testimonials":
        out.append(f"root/testimonials/assets/cropped/headshot_{s}.png")
    else:
        site = page.split("_")[0]
        out.append(f"{site}/assets/stories/headshot_{s}.webp")
        if t.get("video"):
            out.append(f"{site}/assets/stories/loomposter_{s}.webp")
    if t.get("video"):
        out += [f"root/assets/video/{s}-testimonial-720p.mp4", f"root/assets/video/{s}-testimonial-poster.jpg"]
    return out


def validate(t):
    for k in ("slug", "name", "host", "card", "story"):
        if k not in t:
            sys.exit(f"ERROR: edit.json is missing {k!r}")
    if not re.fullmatch(r"[a-z0-9-]+", t["slug"]):
        sys.exit("ERROR: slug must be lowercase letters, digits and dashes")
    if t["host"] not in ("egor", "mandy"):
        sys.exit("ERROR: host must be egor or mandy")
    if t["card"].get("badge") not in BADGES:
        sys.exit(f"ERROR: card.badge must be one of {sorted(BADGES)}")
    for k in ("title", "challenges", "focus", "results"):
        if not t["story"].get(k):
            sys.exit(f"ERROR: story.{k} is empty")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--check", action="store_true", help="don't write, just say what would change")
    a = ap.parse_args()
    repo = Path(a.repo)
    t = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    validate(t)

    wanted = {"testimonials": True, "egor_thanks": True, "mandy_thanks": True,
              "egor_landing": t["host"] == "egor", "mandy_landing": t["host"] == "mandy"}
    wanted.update(t.get("pages", {}))

    missing = [p for key, _, _ in PAGES if wanted.get(key) for p in needed_assets(t, key) if not (repo / p).exists()]
    if missing:
        sys.exit("ERROR: missing files:\n  " + "\n  ".join(sorted(set(missing))))

    for key, rel, fn in PAGES:
        if not wanted.get(key):
            print(f"skip (off)        {rel}")
            continue
        path = repo / rel
        text = path.read_text(encoding="utf-8")
        if f'id="story-{t["slug"]}"' in text or f'id="dlg-{t["slug"]}"' in text:
            print(f"skip (already in) {rel}")
            continue
        new = fn(text, t, rel)
        if not a.check:
            path.write_text(new, encoding="utf-8")
        print(f"added             {rel}")


if __name__ == "__main__":
    main()
