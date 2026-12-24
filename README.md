# Eye-Animation

**"I LOVE YOU" typographic particle reveal.** Thousands of tiny "I LOVE YOU" texts fly in from every side of the screen, swirl in a vortex, then spiral into a grid that plays the video of her eyes in real colour, synced to the song. At the end they whirl out and spell one large **I LOVE YOU**.

Pure HTML + WebGL, no build step, no dependencies. Fully responsive: Android, iPhone, iPad, laptops and 4K screens, in Chrome, Safari, Firefox, Edge and Samsung Internet. Phones in portrait show the full vertical video; wide screens show the eye band.

## Run online

Open the deployed site, wait for "preparing video" to finish, tap **Start**.

## Run locally

1. Double-click **`web.bat`** (needs Node.js), or run `node server.js`
2. Open **http://127.0.0.1:5180** and click **Start**

Keys: **H** settings panel · **F** fullscreen · **R** replay

## Settings panel (H)

| Control | What |
|---|---|
| Size / Density | size of each tiny "I LOVE YOU" and row spacing |
| Brightness / Speed | image brightness and timeline speed |
| Colours | Real colours · Rainbow · Single colour |
| Export MP4 | 1080p or 4K, 16:9 or 9:16, with the song (**local server only**) |

URL options: `?text=...` `&size=22` `&colors=video|rainbow|mono` `&color=ff3d7f` `&music=0` `&audio=video/song.m4a`

## Files

| File | What |
|---|---|
| `index.html` | the animation (WebGL) |
| `video/eye.mp4`, `video/song.m4a`, `video/song.mp3` | source clip and song (MP3 fallback for browsers without AAC) |
| `server.js`, `web.bat` | local server (video streaming + MP4 export via ffmpeg) |
| `dots.html` | earlier version: single-colour dots |
| `play.py`, `dotengine.py`, `render.py`, `run.bat`, `requirements.txt` | Python dot-matrix version (live window / MP4 renderer) |
