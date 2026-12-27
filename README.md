# nam.github.io

Minimalist early-2000s personal website built with Jekyll and hosted on GitHub Pages (`https://namnamthegoat.github.io/`), paired with a read-only local Obsidian vault sync pipeline.

## Site Structure (3 Main Sections, 8 Subsections)

1. **Writings** (`/writings/`)
   - **Unfinished Writings** (`/writings/unfinished/`, collection `_unfinished/`)
   - **Blogs** (`/writings/blogs/`, collection `_blogs/`)
   - **General Comments / Notes** (`/writings/notes/`, collection `_notes/`)
2. **Archive & Study** (`/study/`)
   - **Projects** (`/study/projects/`, collection `_projects/`)
   - **Math Notes / Commentary** (`/study/math/`, collection `_math/`)
   - **Reading Lists / Articles / Book Garden** (`/study/reading/`, collection `_reading/`)
3. **Personal** (`/personal/`)
   - **About Me** (`/personal/about/`, page `personal/about.md`)
   - **Cool Pictures** (`/personal/pictures/`, page `personal/pictures.md` + `assets/pictures/`)

## Adding Images to Cool Pictures

There are two ways to publish images to `/personal/pictures/`:

1. **Direct drop into the repo**:
   - Place `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, or `.avif` files into `assets/pictures/`.
   - Optionally add captions and dates in `_data/pictures.yml`.
2. **From Obsidian**:
   - Add `publish: true` and `subsection: pictures` (or `pictures: true`) to a note's YAML frontmatter and embed images with `![[image.png]]`.
   - Image-only notes copy the images into `assets/pictures/` without generating an extra text entry; notes with prose commentary copy the images to `assets/pictures/` and publish the text entry under `_notes/`.

## Obsidian Vault Sync & Publish Trigger

The Obsidian vault (`/Users/namasyushetty/Documents/personale`) is **never modified** by the sync script—only notes explicitly flagged with `publish: true` in their YAML frontmatter are synced into the site.

```bash
# Preview what would be added, updated, or removed (zero writes, no git)
./publish.sh --dry-run

# Sync flagged notes and verify the Jekyll build locally (no git commit/push)
./publish.sh --sync-only

# Sync, build, and commit locally without pushing
./publish.sh --no-push -m "Add new notes"

# Full publish: sync flagged notes, verify Jekyll build, commit, and push to origin/main
./publish.sh
```

See [`OBSIDIAN_SETUP.md`](./OBSIDIAN_SETUP.md) for full frontmatter rules, subsection aliases, wikilinks, image embeds, and LaTeX math details.

## Local Development

```bash
export PATH="/opt/homebrew/opt/ruby@3.3/bin:$PATH"
bundle config set --local path vendor/bundle
bundle install
bundle exec jekyll serve
```
