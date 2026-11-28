# Story Shelf

Browse free, openly licensed audio on the Internet Archive (LibriVox audiobooks, kids' songs, classical, old radio), preview it, and put it on one reusable "magic" Yoto Make Your Own card. Tracks stream from archive.org, so nothing is uploaded and there's no 500 MB limit.

## One-time setup (about 10 minutes)

1. **Host it on GitHub Pages**
   - Create a new repo, for example `Story_shelf`, and add these files: `index.html`, `manifest.webmanifest`, `icon-192.png`, `icon-512.png`.
   - In the repo, go to Settings → Pages → Deploy from branch → `main` / root.
   - Your app URL will be `https://<your-github-name>.github.io/Story_shelf/`.

2. **Register a free Yoto developer app**
   - Go to https://dashboard.yoto.dev and sign in with your Yoto account.
   - Create an app (a browser/public app) and add your exact app URL from step 1, including the trailing `/`, as an allowed callback/redirect URL.
   - Copy the **Client ID**. You don't need the secret.

3. **Open the app on your phone**
   - Open your app URL. Settings opens automatically. Paste the Client ID and tap **Connect Yoto**.
   - Add it to your home screen: Share → Add to Home Screen on iPhone, or ⋮ → Add to Home screen on Android.

4. **Make the magic card**
   - Pick anything and tap **Put on the magic card**. That creates a "Magic card: …" playlist.
   - Once only: in the Yoto app, go to Library → Make Your Own, open that playlist, choose **Link to a card**, and insert a blank MYO card.

After that, every pick replaces what the magic card plays. Just pop it in the player.

## Notes
- The player needs Wi-Fi to play streamed tracks.
- Search covers LibriVox, openly licensed kids/lullaby/classical audio on the Internet Archive, and Creative Commons music via Openverse (Jamendo, Wikimedia Commons, Freesound). Only MP3s are shown, since Yoto streams need MP3.
- Kid score blends Open Library book ratings and Internet Archive listener ratings. Age ranges are estimates from subject tags and length; filter by age range with the chips under the shelves.
- To add or change shelves, edit the `SHELVES` list near the top of the script in `index.html`. Each shelf is an Internet Archive search query.
- Planned: a queue mode (picks add up instead of replacing) and several themed magic cards.

## Extra sources (built nightly)
A GitHub Action (`.github/workflows/build-sources.yml`) runs `scripts/build_sources.py` every night and on changes to it. It writes:
- `data/podcasts.json`: latest episodes of kids' story podcasts (Circle Round, Storynory, Story Pirates and others; edit `PODCASTS` in the script). These are free to listen to but not openly licensed, so keep them to your family's use.
- `data/lit2go.json`: Lit2Go audiobooks (University of South Florida). Age ranges come from each book's Flesch–Kincaid level.
- `data/jukebox.json`: public-domain kids' recordings from the Library of Congress National Jukebox (1900–1925).

You can run it by hand under Actions → Build audio catalogs → Run workflow.
