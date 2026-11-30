# Quick Invitations how-to video

Roman Urdu captions, Google AI Studio voice "Daro" (style Friendly), 1080x1920 for WhatsApp.

1. Narration: each line of `script_ur.txt` generated in AI Studio > Generate speech (single speaker, Daro, Friendly),
   saved as `voice/01.wav` ... `voice/13.wav`; `grabwav.py` saves one from the page's audio data.
   They are joined with 0.5 s pauses into `voice.wav`, with `times.json` = [start, end] of each line.
2. App: `npx expo export --platform web --output-dir /tmp/qi_dist` in `app/`, then `python3 server.py 8790`
   (stand-in server with sample data). It needs `catalog_live.json` (the live /api/catalog, not kept in the repo)
   and `media/` (design previews made with the worker's make_preview, `result.mp4` a finished sample order,
   `card_photo.jpg`, `qr.png`, `music.m4a`).
3. `node record.js times.json`: films the app on a phone-sized screen, each line's taps on the narration clock.
4. `python3 compose.py times.json voice.wav`: phone frame, Roman Urdu captions (`captions_roman.txt`), opening and
   closing cards, guitar under the voice -> `out/Quick_Invitations_How_To.mp4`.
