# Obsidian Vault Sync & Publish Guide

This site connects read-only to your local Obsidian vault at `/Users/namasyushetty/Documents/personale` via `scripts/sync_obsidian.rb` and `./publish.sh`.

- **Read-only guarantee**: The sync script never creates, edits, or deletes files inside your Obsidian vault.
- **Opt-in publishing**: Only Markdown notes with `publish: true` (or `site_publish: true`) in top-of-file YAML frontmatter are synced. Notes without frontmatter, with `publish: false`, or with only `published: YYYY-MM-DD` are always excluded.

---

## 1. Frontmatter Reference

Add YAML frontmatter at the top of any note you want to publish:

```yaml
---
publish: true
subsection: blogs
title: "My Essay Title"
date: 2026-12-27
description: "Optional short summary."
tags:
  - philosophy
  - notes
---
```

### Supported Frontmatter Fields

| Field | Required? | Behavior |
| :--- | :--- | :--- |
| `publish: true` | **Yes** | Accepts boolean `true` or `"true"` / `"yes"` (case-insensitive). `site_publish: true` is also accepted. |
| `subsection:` / `section:` | Optional | Routes the note to a specific subsection (see table below). Falls back to folder-based routing if omitted. |
| `pictures: true` | Optional | Same as `subsection: pictures`; copies embedded images to `assets/pictures/`. |
| `title:` | Optional | Defaults to the first `# Heading`, or the filename stem if none. A duplicate leading `# Heading` matching the title is stripped automatically. |
| `date:` | Optional | Resolved from `date:` → `published:` → `created:` → file modification time, formatted as `YYYY-MM-DD`. |
| `description:` | Optional | Preserved for SEO/meta tags. |
| `tags:` | Optional | Preserved as a list of tags. |

---

## 2. Subsection Routing & Aliases

### Explicit `subsection:` (or `section:`) Values

| Subsection Value | Accepted Aliases | Target Directory | Site URL |
| :--- | :--- | :--- | :--- |
| `blogs` | `blog`, `essays`, `writing` | `_blogs/` | `/writings/blogs/<slug>/` |
| `unfinished` | `unfinished writings`, `drafts`, `wip` | `_unfinished/` | `/writings/unfinished/<slug>/` |
| `notes` | `general comments`, `comments`, `general`, `logs`, `quotes` | `_notes/` | `/writings/notes/<slug>/` |
| `projects` | `project` | `_projects/` | `/study/projects/<slug>/` |
| `math` | `maths`, `math notes`, `math commentary` | `_math/` | `/study/math/<slug>/` |
| `reading` | `reading lists`, `books`, `book reviews`, `book garden`, `articles`, `clippings` | `_reading/` | `/study/reading/<slug>/` |
| `pictures` | `cool pictures` | `assets/pictures/` (+ `_notes/` if prose exists) | `/personal/pictures/` |

If an unrecognized `subsection:` value is provided, the script prints a warning to `stderr` and falls back to `notes` (`_notes/`).

### Default Folder Routing (when `subsection:` is omitted)

- `content/blog/...` → `blogs` (`_blogs/`)
- `maths/...` → `math` (`_math/`)
- `book reviews/...` or `Clippings/...` → `reading` (`_reading/`)
- `content/fiction/...` or `content/logs/...` → `unfinished` (`_unfinished/`)
- `model psychology/...`, `prediction markets/...`, `content/dataresearch/...`, `content/quote compendiums/...`, or vault root → `notes` (`_notes/`)

---

## 3. Wikilinks, Images, Callouts, and Math

- **Image embeds (`![[image.png]]`, `![[image.png|alt]]`, `![[image.png|300]]`, `![[image.png|alt|300]]`)**:
  - Searches the vault recursively (case-insensitive basename match) for `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, and `.svg` files.
  - Copies referenced images to `assets/obsidian/` (or `assets/pictures/` for `pictures` notes) and rewrites them to standard Markdown `![alt](/assets/...)`.
  - Missing or non-image attachments (such as PDFs) are rewritten cleanly to `[attachment: filename]`.
- **Internal wikilinks (`[[Note]]`, `[[Note|Label]]`, `[[Note#Heading]]`)**:
  - If the target note is also flagged `publish: true` in the same sync run, the link becomes `[Label](/<section>/<subsection>/<slug>/)`.
  - If the target note is private/unflagged, it becomes plain text `Label` (or `Note`) so unpublished note titles do not create dead links.
  - Markdown-style citation links such as `[[2]](https://example.com)` are preserved untouched.
- **LaTeX math**:
  - Inline `$expr$` and display `$$expr$$` math outside code blocks/spans are detected automatically (`math: true` is added to frontmatter) and single-dollar `$expr$` is normalized to Kramdown-safe `$$expr$$`, while currency amounts like `$50` are left alone.
- **Code protection**:
  - Fenced code blocks (```` ``` ```` / `~~~`) and inline code spans (`` `...` ``) are protected before wikilinks, embeds, or math rules run.

---

## 4. Safe Sync & Manifest Tracking

- Synced files are recorded in `.obsidian-sync-manifest.json` (gitignored).
- If you later remove `publish: true` or set `publish: false` on a note, the next sync removes only the previously synced file and its synced assets.
- **Manual repo files are never touched**: migrated notes, pages, and user-dropped files in `assets/pictures/` are never overwritten or deleted (if a synced note or image collides with a non-manifest file, it is automatically prefixed with `vault-`).

---

## 5. Running `./publish.sh`

```bash
# 1. Preview changes safely without writing anything
./publish.sh --dry-run

# 2. Sync notes and run Jekyll strict build check locally (no git commit/push)
./publish.sh --sync-only

# 3. Sync, build, and commit locally without pushing
./publish.sh --no-push -m "Publish new math note"

# 4. Sync, build, commit, and push to origin/main
./publish.sh

# Optional: point to a different vault path
./publish.sh --vault /path/to/vault --dry-run
```
