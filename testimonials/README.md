# Celebration-call testimonials

How a celebration call turns into a testimonial on the sites. Mostly automatic. Nothing goes live until Egor or Mandy approves it in Slack.

1. **A scheduled Claude task** checks Egor's and Mandy's calendars for finished celebration calls that have a Meet recording. For each new one it:
   - adds the client to the Client Succeeded sheet and the Client Success Journeys doc (internal, always)
   - pushes a branch `testimonial/<slug>` with `testimonials/<slug>/request.json`
2. **GitHub Actions** (`.github/workflows/celebration-testimonial.yml`) downloads the recording with the Google service account, transcribes it and commits `transcript.txt`, `transcript.json`, `frames.jpg` and `frames.json`.
3. **The next task run** reads the transcript and contact sheet. It writes `edit.json`, which sets the parts of the call to keep (leaving out anything personal), the headshot and the story text. Then it opens a pull request.
4. **Actions** cuts the video and makes the images. It adds the story to the pages and commits `rendered.json`. Vercel builds preview links for the branch.
5. **The task posts the previews in Slack.** ✅ from Egor or Mandy merges the pull request, which publishes the testimonial. ❌ closes it.

If a step fails, Actions writes `failed.json` in the folder with a link to the run.

## Fixing something by hand

Edit `testimonials/<slug>/edit.json` on the branch, either on GitHub or locally, and push. The render step runs again from scratch: the pages are reset to `main` and the story is added again. To change a live testimonial, edit the HTML on `main` directly.

## request.json

```json
{
  "slug": "sarah",
  "name": "Sarah El Jamal",
  "host": "mandy",
  "calendar_event_id": "erdl6s4h30o6ovfcjfbpbi5ma8",
  "call_date": "2026-11-27",
  "recording_file_id": "1NMA-Yh7M7HJF62dVjvodPhGSo0-BCmVz"
}
```

## edit.json

```json
{
  "slug": "sarah",
  "name": "Sarah",
  "host": "mandy",
  "video": true,
  "segments": [[95.0, 142.5], [310.2, 388.0]],
  "headshot": {"t": 120, "box": [0.55, 0.20, 0.30, 0.45]},
  "poster_t": 4,
  "card": {"stat": "€75K role at Amnesty", "micro": "Sarah …", "badge": "experienced"},
  "story": {
    "kicker": "short line shown after her name",
    "title": "From … to …: How Sarah …",
    "challenges": ["…", "…", "…"],
    "focus": ["…", "…", "…"],
    "results": ["…", "…", "…"]
  },
  "pages": {"egor_landing": false},
  "notes_for_reviewer": "Mentions salary at 2:10 (kept). Employer named at 3:40 (kept)."
}
```

- `host` is whoever ran the call. Only that person's landing page gets the story. /testimonials and both thank-you pages always get it.
- `segments` are `[start, end]` in seconds of the original recording, in order. Aim for 2–5 minutes in total. Leave out emails, phone numbers, addresses, family, health, visa or immigration details, other people's names, money worries, and anything the client asks to keep private.
- `headshot.t` is a time in the recording where the client's face is clear. `box` is `[x, y, w, h]` as fractions of the frame. Leave out `box` to let face detection pick the largest face.
- `poster_t` is a time in the finished video, not the recording.
- `video: false` means the client didn't want a video. The written story and headshot still go up.
- `badge` is `entryLevel`, `experienced` or `transitions`.
- `pages` can switch off any of `testimonials`, `egor_thanks`, `mandy_thanks`, `egor_landing` or `mandy_landing`.

## One-time setup (service account)

1. In Google Cloud, create a service account (any project) and turn on the Google Drive API.
2. Create a JSON key for it.
3. Add the key to this repo as the Actions secret `GDRIVE_SA_JSON`.
4. Egor and Mandy each share their **Meet Recordings** folder in Drive with the service account's email, as Viewer.
