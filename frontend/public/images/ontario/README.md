# Placeholder photography

The `.jpg` files in this folder are downloaded by `npm run photos` (it also runs before
`npm run dev` and `npm run build`). They are Ontario landscapes from Wikimedia Commons under
CC BY / CC BY-SA 4.0 licences and from Unsplash under the Unsplash License; credits are listed
on the site at `/credits` and in `src/content/photos.json`.

When adding a placeholder, prefer CC0, Unsplash or Pexels landscapes, or Commons files under
4.0 licences. Avoid CC 2.0 / 3.0 files: those licences end automatically on any attribution
slip, without the 30-day cure period of 4.0. For an Unsplash photo, set `"download"` to its
image URL (`https://images.unsplash.com/photo-…?w=2560&q=82&fm=jpg`) and `"commons"` to null.

To replace one with a COAN activity photo:

1. Put your photo in `public/images/` (landscape, at least 2400 px wide for the hero).
2. In `src/content/photos.json`, set that entry's `"src"` to the public path
   (e.g. `"/images/coan/town-hall-2026.jpg"`), set `"commons"` and `"download"` to null, and update
   `author`, `license`, `caption` and `position` (the CSS object-position that keeps
   faces in frame, e.g. `"50% 30%"`).
3. Photos of identifiable people need their consent before publishing.
