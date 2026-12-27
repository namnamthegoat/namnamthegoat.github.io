#!/usr/bin/env python3
"""Black-box acceptance tests for scripts/sync_obsidian.rb and publish.sh."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
SYNC_SCRIPT = REPO_ROOT / "scripts" / "sync_obsidian.rb"

TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00\x00"
    b"\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
)


def base_env(extra_path=None):
    env = os.environ.copy()
    parts = []
    if extra_path:
        parts.append(str(extra_path))
    ruby_bin = "/opt/homebrew/opt/ruby@3.3/bin"
    if os.path.isdir(ruby_bin):
        parts.append(ruby_bin)
    if env.get("PATH"):
        parts.append(env["PATH"])
    env["PATH"] = ":".join(parts)
    return env


def run_sync(vault_dir: Path, repo_dir: Path, *extra_args):
    cmd = [
        "ruby",
        str(repo_dir / "scripts" / "sync_obsidian.rb"),
        "--vault",
        str(vault_dir),
        "--repo",
        str(repo_dir),
        *extra_args,
    ]
    return subprocess.run(
        cmd,
        cwd=repo_dir,
        env=base_env(),
        capture_output=True,
        text=True,
        check=False,
    )


def create_isolated_repo(parent: Path) -> Path:
    repo_dir = parent / "repo"
    shutil.copytree(
        REPO_ROOT,
        repo_dir,
        ignore=shutil.ignore_patterns(
            "_site", ".git", "vendor", "tests", ".obsidian-sync-manifest.json"
        ),
        symlinks=True,
    )
    if (REPO_ROOT / "vendor").exists():
        os.symlink(REPO_ROOT / "vendor", repo_dir / "vendor")
    return repo_dir


def write_note(path: Path, content: str, crlf: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = content.replace("\n", "\r\n") if crlf else content
    path.write_bytes(raw.encode("utf-8"))


class TestObsidianSync(unittest.TestCase):
    """Isolated tests for Obsidian frontmatter sync and publish.sh modes."""

    def test_frontmatter_flags_sync_only_flagged_notes_and_vault_untouched(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            vault = root / "vault"
            vault.mkdir()
            repo = create_isolated_repo(root)

            write_note(
                vault / "flagged-bool.md",
                "---\npublish: true\ndate: 2026-12-01\n---\nBoolean flag.\n",
            )
            write_note(
                vault / "flagged-str-true.md",
                '---\npublish: "true"\ndate: 2026-12-02\n---\nString true flag.\n',
            )
            write_note(
                vault / "flagged-yes.md",
                '---\npublish: "yes"\ndate: 2026-12-03\n---\nYes flag.\n',
            )
            write_note(
                vault / "flagged-alias.md",
                "---\nsite_publish: true\ndate: 2026-12-04\n---\nSite publish alias.\n",
            )

            # Unflagged notes (must be excluded)
            write_note(vault / "no-frontmatter.md", "# Plain Note\nShould not sync.\n")
            write_note(
                vault / "explicit-false.md",
                "---\npublish: false\n---\nShould not sync.\n",
            )
            write_note(
                vault / "published-date-only.md",
                "---\npublished: 2026-12-08\n---\nExisting vault metadata date only.\n",
            )

            before_snapshot = {
                p.relative_to(vault): p.read_bytes() for p in vault.rglob("*") if p.is_file()
            }

            proc = run_sync(vault, repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)

            notes_dir = repo / "_notes"
            for slug in (
                "flagged-bool.md",
                "flagged-str-true.md",
                "flagged-yes.md",
                "flagged-alias.md",
            ):
                self.assertTrue((notes_dir / slug).is_file(), f"Expected {slug} synced")

            for excluded in (
                "no-frontmatter.md",
                "explicit-false.md",
                "published-date-only.md",
            ):
                self.assertFalse(
                    (notes_dir / excluded).exists(),
                    f"Unflagged note {excluded} must NOT be synced",
                )

            after_snapshot = {
                p.relative_to(vault): p.read_bytes() for p in vault.rglob("*") if p.is_file()
            }
            self.assertEqual(before_snapshot, after_snapshot, "Vault must remain read-only")

    def test_routing_aliases_unknown_fallback_and_folder_defaults(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            vault = root / "vault"
            vault.mkdir()
            repo = create_isolated_repo(root)

            # Explicit section/subsection aliases
            write_note(
                vault / "alias-blog.md",
                "---\npublish: true\nsection: essays\n---\nEssay body.\n",
            )
            write_note(
                vault / "alias-draft.md",
                "---\npublish: true\nsubsection: wip\n---\nWIP draft.\n",
            )
            write_note(
                vault / "alias-math.md",
                "---\npublish: true\nsubsection: maths\n---\nMath commentary.\n",
            )
            write_note(
                vault / "alias-reading.md",
                "---\npublish: true\nsubsection: book garden\n---\nReading note.\n",
            )
            write_note(
                vault / "alias-project.md",
                "---\npublish: true\nsection: project\n---\nProject note.\n",
            )
            write_note(
                vault / "unknown-sub.md",
                "---\npublish: true\nsubsection: cosmic-rays\n---\nFallback note.\n",
            )

            # Folder-based default routing
            write_note(
                vault / "content/blog/folder-blog.md",
                "---\npublish: true\n---\nFrom content/blog.\n",
            )
            write_note(
                vault / "maths/folder-math.md",
                "---\npublish: true\n---\nFrom maths.\n",
            )
            write_note(
                vault / "book reviews/folder-book.md",
                "---\npublish: true\n---\nFrom book reviews.\n",
            )
            write_note(
                vault / "Clippings/folder-clip.md",
                "---\npublish: true\n---\nFrom Clippings.\n",
            )
            write_note(
                vault / "content/fiction/folder-fiction.md",
                "---\npublish: true\n---\nFrom fiction.\n",
            )
            write_note(
                vault / "content/logs/folder-log.md",
                "---\npublish: true\n---\nFrom logs.\n",
            )
            write_note(
                vault / "model psychology/folder-mp.md",
                "---\npublish: true\n---\nFrom model psychology.\n",
            )

            proc = run_sync(vault, repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("cosmic-rays", proc.stderr)

            self.assertTrue((repo / "_blogs/alias-blog.md").is_file())
            self.assertTrue((repo / "_unfinished/alias-draft.md").is_file())
            self.assertTrue((repo / "_math/alias-math.md").is_file())
            self.assertTrue((repo / "_reading/alias-reading.md").is_file())
            self.assertTrue((repo / "_projects/alias-project.md").is_file())
            self.assertTrue((repo / "_notes/unknown-sub.md").is_file())

            self.assertTrue((repo / "_blogs/folder-blog.md").is_file())
            self.assertTrue((repo / "_math/folder-math.md").is_file())
            self.assertTrue((repo / "_reading/folder-book.md").is_file())
            self.assertTrue((repo / "_reading/folder-clip.md").is_file())
            self.assertTrue((repo / "_unfinished/folder-fiction.md").is_file())
            self.assertTrue((repo / "_unfinished/folder-log.md").is_file())
            self.assertTrue((repo / "_notes/folder-mp.md").is_file())

    def test_pictures_mode_collision_and_prose_handling(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            vault = root / "vault"
            vault.mkdir()
            repo = create_isolated_repo(root)

            # Pre-existing non-manifest user file in assets/pictures/
            existing_pic = repo / "assets/pictures/sunset.png"
            existing_pic.parent.mkdir(parents=True, exist_ok=True)
            existing_pic.write_bytes(b"USER_ORIGINAL_IMAGE")

            # Vault images
            (vault / "attachments").mkdir()
            (vault / "attachments/sunset.png").write_bytes(TINY_PNG)
            (vault / "attachments/mountain.png").write_bytes(TINY_PNG)

            # Pictures note with no prose -> copies image, skips .md emission
            write_note(
                vault / "only-pics.md",
                "---\npublish: true\nsubsection: pictures\n---\n# Only Pics\n![[sunset.png]]\n",
            )
            # Pictures note with prose -> copies image, emits .md to _notes/
            write_note(
                vault / "pic-with-prose.md",
                "---\npublish: true\npictures: true\n---\nA view from the ridge.\n\n![[mountain.png|ridge|400]]\n",
            )

            proc = run_sync(vault, repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)

            # Existing user file untouched; collision got vault- prefix
            self.assertEqual(existing_pic.read_bytes(), b"USER_ORIGINAL_IMAGE")
            self.assertTrue((repo / "assets/pictures/vault-sunset.png").is_file())
            self.assertTrue((repo / "assets/pictures/mountain.png").is_file())

            # Empty prose pictures note does NOT emit .md; prose pictures note emits to _notes/
            self.assertFalse((repo / "_notes/only-pics.md").exists())
            prose_md = repo / "_notes/pic-with-prose.md"
            self.assertTrue(prose_md.is_file())
            prose_text = prose_md.read_text(encoding="utf-8")
            self.assertIn("![ridge](/assets/pictures/mountain.png)", prose_text)

    def test_embeds_wikilinks_code_protection_math_currency_crlf_and_h1(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            vault = root / "vault"
            vault.mkdir()
            repo = create_isolated_repo(root)

            (vault / "media").mkdir()
            (vault / "media/diagram.png").write_bytes(TINY_PNG)

            write_note(
                vault / "target.md",
                "---\npublish: true\nsubsection: blogs\n---\n# Target Note\nTarget content.\n",
            )

            source_body = (
                "---\n"
                "publish: true\n"
                "subsection: math\n"
                "title: Rich Formatting Note\n"
                "---\n"
                "# Rich Formatting Note\n"
                "\n"
                "![[diagram.png]]\n"
                "![[diagram.png|300]]\n"
                "![[diagram.png|custom alt|300]]\n"
                "![[missing.pdf]]\n"
                "\n"
                "See [[target]] and [[target|Custom Label]] and [[Unflagged Note]].\n"
                "Keep citation [[2]](https://example.com) untouched.\n"
                "\n"
                "Inline code `[[target]] ![[diagram.png]] $x+1$` stays literal.\n"
                "\n"
                "```markdown\n"
                "[[target]]\n"
                "![[diagram.png]]\n"
                "$a^2 + b^2 = c^2$\n"
                "```\n"
                "\n"
                "Euler identity $e^{i\\pi} + 1 = 0$ costs $50 or $50 to $100.\n"
            )
            write_note(vault / "rich.md", source_body, crlf=True)

            write_note(
                vault / "currency-only.md",
                "---\npublish: true\nsubsection: notes\n---\nPrice is $50 or $75.\n",
            )

            proc = run_sync(vault, repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)

            rich_out = repo / "_math/rich.md"
            self.assertTrue(rich_out.is_file())
            raw_bytes = rich_out.read_bytes()
            self.assertNotIn(b"\r\n", raw_bytes, "CRLF should be normalized to LF")

            text = raw_bytes.decode("utf-8")
            self.assertIn("math: true", text)
            # Duplicate leading H1 stripped
            self.assertNotIn("\n# Rich Formatting Note\n", text)

            # Embeds
            self.assertTrue((repo / "assets/obsidian/diagram.png").is_file())
            self.assertIn("![diagram](/assets/obsidian/diagram.png)", text)
            self.assertIn("![custom alt](/assets/obsidian/diagram.png)", text)
            self.assertNotIn("![300]", text)
            self.assertIn("[attachment: missing.pdf]", text)

            # Wikilinks & citations
            self.assertIn("[target](/writings/blogs/target/)", text)
            self.assertIn("[Custom Label](/writings/blogs/target/)", text)
            self.assertIn("and Unflagged Note.", text)
            self.assertIn("[[2]](https://example.com)", text)

            # Code protection
            self.assertIn("`[[target]] ![[diagram.png]] $x+1$`", text)
            self.assertIn("```markdown\n[[target]]\n![[diagram.png]]\n$a^2 + b^2 = c^2$\n```", text)

            # Math normalized, currency untouched
            self.assertIn("$$e^{i\\pi} + 1 = 0$$", text)
            self.assertIn("costs $50 or $50 to $100.", text)

            currency_text = (repo / "_notes/currency-only.md").read_text(encoding="utf-8")
            self.assertNotIn("math: true", currency_text)
            self.assertIn("Price is $50 or $75.", currency_text)

    def test_resync_removal_preserves_non_manifest_and_migrated_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            vault = root / "vault"
            vault.mkdir()
            repo = create_isolated_repo(root)

            # Non-manifest files that must NEVER be deleted
            migrated_piety = repo / "_unfinished/piety.md"
            self.assertTrue(migrated_piety.is_file())
            piety_bytes = migrated_piety.read_bytes()

            user_keep = repo / "assets/pictures/keep.png"
            user_keep.parent.mkdir(parents=True, exist_ok=True)
            user_keep.write_bytes(TINY_PNG)

            (vault / "shot.png").write_bytes(TINY_PNG)
            # Also test slug collision with existing non-manifest piety.md
            write_note(
                vault / "piety.md",
                "---\npublish: true\nsubsection: unfinished\n---\nVault piety.\n",
            )
            write_note(
                vault / "ephemeral.md",
                "---\npublish: true\nsubsection: notes\n---\nTemporary note ![[shot.png]]\n",
            )

            proc1 = run_sync(vault, repo)
            self.assertEqual(proc1.returncode, 0, proc1.stderr)
            self.assertTrue((repo / "_unfinished/vault-piety.md").is_file())
            self.assertEqual(migrated_piety.read_bytes(), piety_bytes)
            self.assertTrue((repo / "_notes/ephemeral.md").is_file())
            self.assertTrue((repo / "assets/obsidian/shot.png").is_file())

            # Unflag ephemeral.md and re-sync
            write_note(
                vault / "ephemeral.md",
                "---\npublish: false\nsubsection: notes\n---\nNow unflagged.\n",
            )
            proc2 = run_sync(vault, repo)
            self.assertEqual(proc2.returncode, 0, proc2.stderr)

            self.assertFalse((repo / "_notes/ephemeral.md").exists())
            self.assertFalse((repo / "assets/obsidian/shot.png").exists())
            self.assertTrue(migrated_piety.is_file())
            self.assertEqual(migrated_piety.read_bytes(), piety_bytes)
            self.assertTrue(user_keep.is_file())

            manifest = json.loads(
                (repo / ".obsidian-sync-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["files"], ["_unfinished/vault-piety.md"])

    def test_publish_sh_dry_run_sync_only_and_no_push_never_invoke_git_push(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            vault = root / "vault"
            vault.mkdir()
            repo = create_isolated_repo(root)

            write_note(
                vault / "hello.md",
                "---\npublish: true\nsubsection: blogs\n---\nHello publish.sh!\n",
            )

            # Initialize a real local git repository in the isolated temp copy
            subprocess.run(
                ["git", "init", "-b", "main"],
                cwd=repo,
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "config", "user.name", "Test Runner"],
                cwd=repo,
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "config", "user.email", "test@example.com"],
                cwd=repo,
                check=True,
                capture_output=True,
            )
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "Initial isolated baseline"],
                cwd=repo,
                check=True,
                capture_output=True,
            )

            # Create a PATH git shim that logs every invocation and delegates to real git
            real_git = shutil.which("git")
            shim_dir = root / "bin"
            shim_dir.mkdir()
            git_log = root / "git_invocations.log"
            shim_git = shim_dir / "git"
            shim_git.write_text(
                f"#!/usr/bin/env bash\n"
                f"echo \"$*\" >> {str(git_log)!r}\n"
                f"if [ \"${{1:-}}\" = \"push\" ]; then\n"
                f"  echo \"ERROR: git push must never be called\" >&2\n"
                f"  exit 99\n"
                f"fi\n"
                f"exec {real_git!r} \"$@\"\n",
                encoding="utf-8",
            )
            shim_git.chmod(0o755)

            env = base_env(extra_path=shim_dir)

            # 1. --dry-run: writes nothing, invokes no git commands
            dry_proc = subprocess.run(
                ["./publish.sh", "--vault", str(vault), "--dry-run"],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(dry_proc.returncode, 0, dry_proc.stderr)
            self.assertFalse((repo / "_blogs/hello.md").exists())
            self.assertFalse((repo / ".obsidian-sync-manifest.json").exists())
            self.assertFalse(git_log.exists(), "--dry-run must not run git")

            # 2. --sync-only: syncs + builds _site, invokes no git commands
            sync_proc = subprocess.run(
                ["./publish.sh", "--vault", str(vault), "--sync-only"],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(sync_proc.returncode, 0, sync_proc.stderr)
            self.assertTrue((repo / "_blogs/hello.md").is_file())
            self.assertTrue((repo / "_site/writings/blogs/hello/index.html").is_file())
            self.assertFalse(git_log.exists(), "--sync-only must not run git")

            # 3. --no-push: syncs + builds + commits locally, NEVER calls git push
            write_note(
                vault / "second.md",
                "---\npublish: true\nsubsection: notes\n---\nSecond note.\n",
            )
            nopush_proc = subprocess.run(
                [
                    "./publish.sh",
                    "--vault",
                    str(vault),
                    "--no-push",
                    "-m",
                    "Test local commit",
                ],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(nopush_proc.returncode, 0, nopush_proc.stderr)
            self.assertTrue((repo / "_notes/second.md").is_file())

            invocations = git_log.read_text(encoding="utf-8").splitlines()
            self.assertTrue(any(line.startswith("add ") for line in invocations))
            self.assertTrue(any(line.startswith("commit ") for line in invocations))
            self.assertFalse(
                any(line.startswith("push") for line in invocations),
                f"git push was unexpectedly invoked: {invocations}",
            )

    def test_regression_math_pipes_in_prose_and_gfm_tables(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            vault = root / "vault"
            vault.mkdir()
            repo = create_isolated_repo(root)

            note_body = (
                "---\n"
                "publish: true\n"
                "subsection: math\n"
                "title: Math Pipes Regression\n"
                "---\n"
                "Prose equation:\n"
                "$$\\bar{p}_k = \\frac{1}{|B_k|} \\sum_{i \\in B_k} y_i$$\n"
                "\n"
                "| Claim | Bound |\n"
                "| --- | --- |\n"
                "| Sparse graph | $$|E| \\le \\frac{5}{4}(n-1)$$ |\n"
                "| Unit ball | $\\|x\\|_2 \\le 1$ |\n"
            )
            write_note(vault / "pipes-math.md", note_body)

            proc = run_sync(vault, repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)

            out_md = (repo / "_math/pipes-math.md").read_text(encoding="utf-8")
            self.assertIn("math: true", out_md)
            self.assertIn(
                "$$\\bar{p}_k = \\frac{1}{\\vert B_k\\vert} \\sum_{i \\in B_k} y_i$$",
                out_md,
            )
            self.assertIn("$$\\vert E\\vert \\le \\frac{5}{4}(n-1)$$", out_md)
            self.assertIn("$$\\Vert x\\Vert_2 \\le 1$$", out_md)

            build_proc = subprocess.run(
                ["bundle", "exec", "jekyll", "build", "--strict_front_matter"],
                cwd=repo,
                env=base_env(),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                build_proc.returncode,
                0,
                f"Jekyll build failed:\n{build_proc.stdout}\n{build_proc.stderr}",
            )

            html = (repo / "_site/study/math/pipes-math/index.html").read_text(
                encoding="utf-8"
            )
            # Only the single real GFM table should exist (prose line must NOT become a table)
            self.assertEqual(html.count("<table>"), 1)
            self.assertIn("Sparse graph", html)
            self.assertIn("Unit ball", html)
            self.assertIn(r"\vert B_k\vert", html)
            self.assertIn(r"\vert E\vert \le \frac{5}{4}(n-1)", html)
            self.assertIn(r"\Vert x\Vert_2 \le 1", html)
            self.assertIn(r"\(", html)

    def test_regression_digit_prefix_subtraction_and_tuple_inline_math(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            vault = root / "vault"
            vault.mkdir()
            repo = create_isolated_repo(root)

            write_note(
                vault / "digit-math.md",
                (
                    "---\n"
                    "publish: true\n"
                    "subsection: math\n"
                    "---\n"
                    "Failure probability is $1 - p$ for states $1, 2$ and $0, 1, T$.\n"
                    "Budget is $50 per user, or between $50 and $100.\n"
                ),
            )

            proc = run_sync(vault, repo)
            self.assertEqual(proc.returncode, 0, proc.stderr)

            out_md = (repo / "_math/digit-math.md").read_text(encoding="utf-8")
            self.assertIn("math: true", out_md)
            self.assertIn("$$1 - p$$", out_md)
            self.assertIn("$$1, 2$$", out_md)
            self.assertIn("$$0, 1, T$$", out_md)
            self.assertIn("Budget is $50 per user, or between $50 and $100.", out_md)

    def test_regression_utf8_non_ascii_idempotency(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            vault = root / "vault"
            vault.mkdir()
            repo = create_isolated_repo(root)

            write_note(
                vault / "unicode-note.md",
                (
                    "---\n"
                    "publish: true\n"
                    "subsection: notes\n"
                    "title: Erdős\u2019s Note\n"
                    "---\n"
                    "Paul Erdős\u00a0—\u00a0a short remark with ’smart quotes’.\n"
                ),
            )

            proc1 = run_sync(vault, repo)
            self.assertEqual(proc1.returncode, 0, proc1.stderr)
            self.assertIn("+1 ~0 -0", proc1.stdout)

            synced_path = repo / "_notes/unicode-note.md"
            self.assertTrue(synced_path.is_file())
            first_bytes = synced_path.read_bytes()
            first_stat = synced_path.stat()

            proc2 = run_sync(vault, repo)
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            self.assertIn("+0 ~0 -0 (=1 unchanged)", proc2.stdout)

            second_stat = synced_path.stat()
            self.assertEqual(synced_path.read_bytes(), first_bytes)
            self.assertEqual(second_stat.st_mtime_ns, first_stat.st_mtime_ns)


if __name__ == "__main__":
    unittest.main()
