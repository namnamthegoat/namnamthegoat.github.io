#!/usr/bin/env python3
"""Black-box acceptance tests for the built Jekyll _site/ output."""

from html.parser import HTMLParser
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from urllib.parse import unquote
import xml.etree.ElementTree as ET


REPO_ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = REPO_ROOT / "_site"

# Minimal valid 1x1 transparent PNG (67 bytes) for isolated Cool Pictures build test
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00\x00"
    b"\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
)


class SiteHTMLParser(HTMLParser):
    """Lightweight stdlib HTML parser capturing structure, headings, links, and images."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.has_html = False
        self.has_body = False
        self.h1_count = 0
        self.links = []  # list of (href, in_sidebar, text)
        self.main_imgs = []
        self.sidebar_group_headers = []
        self._in_sidebar = False
        self._sidebar_depth = 0
        self._in_main = False
        self._main_depth = 0
        self._in_nav_header = False
        self._nav_header_depth = 0
        self._current_nav_header_text = []
        self._in_a = False
        self._current_a_href = None
        self._current_a_in_sidebar = False
        self._current_a_text = []
        self.text_chunks = []
        self.main_text_chunks = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        classes = set((attr_map.get("class") or "").split())

        if tag == "html":
            self.has_html = True
        elif tag == "body":
            self.has_body = True
        elif tag == "h1":
            self.h1_count += 1

        if tag == "aside" and "site-sidebar" in classes:
            self._in_sidebar = True
            self._sidebar_depth = 1
        elif self._in_sidebar:
            self._sidebar_depth += 1

        if tag == "main" and "site-main" in classes:
            self._in_main = True
            self._main_depth = 1
        elif self._in_main:
            self._main_depth += 1

        if self._in_sidebar and tag == "div" and "nav-group-header" in classes:
            self._in_nav_header = True
            self._nav_header_depth = 1
            self._current_nav_header_text = []
        elif self._in_nav_header:
            self._nav_header_depth += 1

        if tag == "a" and "href" in attr_map:
            self._in_a = True
            self._current_a_href = attr_map["href"]
            self._current_a_in_sidebar = self._in_sidebar
            self._current_a_text = []

        if tag == "img" and self._in_main:
            self.main_imgs.append(attr_map)

    def handle_endtag(self, tag):
        if tag == "a" and self._in_a:
            self.links.append(
                (
                    self._current_a_href,
                    self._current_a_in_sidebar,
                    "".join(self._current_a_text).strip(),
                )
            )
            self._in_a = False
            self._current_a_href = None
            self._current_a_text = []

        if self._in_nav_header:
            self._nav_header_depth -= 1
            if self._nav_header_depth == 0:
                self.sidebar_group_headers.append(
                    "".join(self._current_nav_header_text).strip()
                )
                self._in_nav_header = False

        if self._in_sidebar:
            self._sidebar_depth -= 1
            if self._sidebar_depth == 0:
                self._in_sidebar = False

        if self._in_main:
            self._main_depth -= 1
            if self._main_depth == 0:
                self._in_main = False

    def handle_data(self, data):
        self.text_chunks.append(data)
        if self._in_main:
            self.main_text_chunks.append(data)
        if self._in_nav_header:
            self._current_nav_header_text.append(data)
        if self._in_a:
            self._current_a_text.append(data)

    @property
    def main_text(self):
        return "".join(self.main_text_chunks).strip()


def parse_html_file(path: Path) -> SiteHTMLParser:
    parser = SiteHTMLParser()
    parser.feed(path.read_text(encoding="utf-8"))
    parser.close()
    return parser


class TestSiteStructure(unittest.TestCase):
    """Acceptance tests verifying the built _site/ structure, migration, and assets."""

    def test_root_and_sections_and_subsections_exist_and_render(self):
        expected_urls = [
            "/",
            "/writings/",
            "/study/",
            "/about/",
            "/pictures/",
            "/writings/unfinished/",
            "/writings/blogs/",
            "/writings/notes/",
            "/study/projects/",
            "/study/math/",
            "/study/reading/",
        ]
        self.assertFalse((SITE_DIR / "personal").exists(), "Old /personal/ directory should be removed")
        for url in expected_urls:
            rel = url.strip("/")
            target = SITE_DIR / rel / "index.html" if rel else SITE_DIR / "index.html"
            self.assertTrue(target.is_file(), f"Missing built HTML for {url}: {target}")
            content = target.read_text(encoding="utf-8")
            self.assertGreater(len(content.strip()), 200, f"HTML unexpectedly empty for {url}")
            parsed = parse_html_file(target)
            self.assertTrue(parsed.has_html, f"Missing <html> tag on {url}")
            self.assertTrue(parsed.has_body, f"Missing <body> tag on {url}")
            self.assertGreater(len(parsed.main_text), 20, f"Empty main content on {url}")

    def test_top_nav_three_main_sections_all_eight_subsections_and_sidebar_layout(self):
        index_html = SITE_DIR / "index.html"
        index_text = index_html.read_text(encoding="utf-8")

        # Gwern left-rail nav must have 4 main sections (plus Home): writings, study, about, pictures
        rail_nav_match = re.search(
            r'<nav[^>]*class="[^"]*gw-nav[^"]*"[^>]*>(.*?)</nav>',
            index_text,
            re.DOTALL,
        )
        self.assertIsNotNone(rail_nav_match, "Missing gw-nav in sidebar")
        nav_hrefs = re.findall(r'href="([^"]+)"', rail_nav_match.group(1))
        main_section_hrefs = [h for h in nav_hrefs if h != "/"]
        self.assertEqual(
            main_section_hrefs,
            ["/writings/", "/study/", "/about/", "/pictures/"],
            f"Expected 4 main sections in gw-nav, got {main_section_hrefs}",
        )

        # /writings/ and /study/ section pages must link to their 6 subsections
        all_main_hrefs = set()
        for sec_url in ("/writings/", "/study/"):
            sec_parsed = parse_html_file(SITE_DIR / sec_url.strip("/") / "index.html")
            for href, in_sidebar, _ in sec_parsed.links:
                if not in_sidebar:
                    all_main_hrefs.add(href)
        expected_subsections = {
            "/writings/unfinished/",
            "/writings/blogs/",
            "/writings/notes/",
            "/study/projects/",
            "/study/math/",
            "/study/reading/",
        }
        for sub_url in expected_subsections:
            self.assertIn(
                sub_url,
                all_main_hrefs,
                f"Main section pages missing subsection link {sub_url}",
            )

        # Removed redundant modules must stay removed
        self.assertNotIn("// site directory", index_text.lower())
        self.assertNotIn("// navigation", index_text.lower())

        # Sidebar must hold currently reading and recent updates
        sidebar_match = re.search(
            r'<aside[^>]*class="[^"]*site-sidebar[^"]*"[^>]*>(.*?)</aside>',
            index_text,
            re.DOTALL,
        )
        self.assertIsNotNone(sidebar_match, "Missing site-sidebar")
        sidebar_text = sidebar_match.group(1).lower()
        self.assertIn("currently reading", sidebar_text)
        self.assertIn("recent updates", sidebar_text)

    def test_all_nine_migrated_technical_notes_render_cleanly(self):
        self.assertFalse(
            (REPO_ROOT / "technical").exists(),
            "Original technical/ directory should be removed after migration",
        )

        migrated_pages = [
            "/writings/unfinished/dravidian-linguistics/",
            "/writings/unfinished/piety/",
            "/writings/notes/some-native-terms-in-kundagannada/",
            "/writings/notes/npc/",
            "/writings/notes/ambition/",
            "/study/math/ye/",
            "/study/reading/books/",
            "/study/projects/programs/",
            "/study/projects/some-curricula-for-robotics-ml/",
        ]
        self.assertEqual(len(migrated_pages), 9)

        for url in migrated_pages:
            page_path = SITE_DIR / url.strip("/") / "index.html"
            self.assertTrue(page_path.is_file(), f"Missing migrated note output: {page_path}")
            raw_html = page_path.read_text(encoding="utf-8")
            parsed = parse_html_file(page_path)
            self.assertEqual(
                parsed.h1_count,
                1,
                f"Expected exactly 1 <h1> on {url}, found {parsed.h1_count}",
            )
            self.assertGreater(
                len(parsed.main_text),
                40,
                f"Migrated note {url} appears empty in main content",
            )
            self.assertNotIn(
                "![[",
                raw_html,
                f"Raw Obsidian embed syntax '![[' leaked into {url}",
            )

        ye_html = (SITE_DIR / "study/math/ye/index.html").read_text(encoding="utf-8")
        self.assertIn("[archived attachment reference:", ye_html)

        curricula_parsed = parse_html_file(
            SITE_DIR / "study/projects/some-curricula-for-robotics-ml/index.html"
        )
        self.assertIn("curriculum notes forthcoming", curricula_parsed.main_text.lower())

    def test_cool_pictures_empty_state_and_isolated_dummy_image_render(self):
        img_exts = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif"}
        actual_repo_images = sorted(
            p.name
            for p in (REPO_ROOT / "assets/pictures").iterdir()
            if p.is_file() and p.suffix.lower() in img_exts
        )

        pictures_html_path = SITE_DIR / "pictures/index.html"
        self.assertTrue(pictures_html_path.is_file())
        parsed = parse_html_file(pictures_html_path)
        self.assertEqual(
            len(parsed.main_imgs),
            len(actual_repo_images),
            f"Cool Pictures rendered {len(parsed.main_imgs)} <img> tags, expected {len(actual_repo_images)}",
        )
        has_yaml_captions = any(
            line.strip().startswith("caption:") or line.strip().startswith("date:")
            for line in (REPO_ROOT / "_data/pictures.yml").read_text(encoding="utf-8").splitlines()
            if not line.strip().startswith("#")
        )
        pictures_raw_html = pictures_html_path.read_text(encoding="utf-8")
        for img_name in actual_repo_images:
            self.assertIn(
                f"/assets/pictures/{img_name}",
                [img.get("src") for img in parsed.main_imgs],
            )
        if not has_yaml_captions:
            self.assertNotIn("picture-caption", pictures_raw_html)

        env = os.environ.copy()
        ruby_bin = "/opt/homebrew/opt/ruby@3.3/bin"
        if os.path.isdir(ruby_bin):
            env["PATH"] = f"{ruby_bin}:{env.get('PATH', '')}"

        # Verify empty state (0 images) AND populated state (1 dummy image) in an isolated copy
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_repo = Path(tmpdir) / "site_copy"
            shutil.copytree(
                REPO_ROOT,
                tmp_repo,
                ignore=shutil.ignore_patterns("_site", ".git", "vendor", "tests"),
                symlinks=True,
            )
            if (REPO_ROOT / "vendor").exists():
                os.symlink(REPO_ROOT / "vendor", tmp_repo / "vendor")

            pic_dir = tmp_repo / "assets" / "pictures"
            pic_dir.mkdir(parents=True, exist_ok=True)
            for existing in list(pic_dir.iterdir()):
                if existing.is_file() and existing.suffix.lower() in img_exts:
                    existing.unlink()

            proc_empty = subprocess.run(
                ["bundle", "exec", "jekyll", "build", "--strict_front_matter"],
                cwd=tmp_repo,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc_empty.returncode,
                0,
                f"Isolated empty-gallery Jekyll build failed:\nSTDOUT:\n{proc_empty.stdout}\nSTDERR:\n{proc_empty.stderr}",
            )
            empty_parsed = parse_html_file(tmp_repo / "_site/pictures/index.html")
            self.assertEqual(len(empty_parsed.main_imgs), 0)
            self.assertIn("0 images uploaded", empty_parsed.main_text)

            dummy_img = pic_dir / "test-sample.png"
            dummy_img.write_bytes(TINY_PNG)

            proc = subprocess.run(
                ["bundle", "exec", "jekyll", "build", "--strict_front_matter"],
                cwd=tmp_repo,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Isolated Jekyll build failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )

            built_pic_page = tmp_repo / "_site/pictures/index.html"
            self.assertTrue(built_pic_page.is_file())
            built_parsed = parse_html_file(built_pic_page)
            self.assertEqual(len(built_parsed.main_imgs), 1)
            self.assertEqual(
                built_parsed.main_imgs[0].get("src"),
                "/assets/pictures/test-sample.png",
            )
            self.assertTrue(
                (tmp_repo / "_site/assets/pictures/test-sample.png").is_file()
            )

    def test_all_internal_links_resolve_in_built_site(self):
        html_files = sorted(SITE_DIR.rglob("*.html"))
        self.assertGreater(len(html_files), 10)

        missing = []
        for html_file in html_files:
            parsed = parse_html_file(html_file)
            for href, _, _ in parsed.links:
                if not href or not href.startswith("/"):
                    continue
                if href.startswith("//"):
                    continue
                clean_path = unquote(href.split("#", 1)[0].split("?", 1)[0])
                rel = clean_path.lstrip("/")
                if not rel:
                    target = SITE_DIR / "index.html"
                elif clean_path.endswith("/"):
                    target = SITE_DIR / rel / "index.html"
                else:
                    candidate = SITE_DIR / rel
                    target = candidate if candidate.is_file() else (candidate / "index.html")
                if not target.is_file():
                    missing.append((str(html_file.relative_to(SITE_DIR)), href))

        self.assertEqual(
            missing,
            [],
            f"Broken internal links found in _site/: {missing}",
        )

    def test_css_palette_and_mobile_overflow_protection(self):
        css_path = SITE_DIR / "assets/css/main.css"
        self.assertTrue(css_path.is_file(), "Missing _site/assets/css/main.css")
        css_text = css_path.read_text(encoding="utf-8")
        css_upper = css_text.upper()

        for token in ("#F0F2F4", "#E6E9ED", "#006B93", "#111315", "SOURCE SERIF 4"):
            self.assertIn(token, css_upper, f"Missing Gwern palette/type token {token} in CSS")

        for old_token in ("#F9F6EE", "#EDE8DC", "#E3DDD0", "COURIER NEW", "VERDANA"):
            self.assertNotIn(old_token, css_upper, f"Old token {old_token} should be replaced in CSS")

        self.assertIn("overflow-x: auto", css_text.lower())
        self.assertTrue(
            re.search(r"@media\s*\(\s*max-width\s*:", css_text),
            "Missing mobile @media max-width responsive rule in CSS",
        )

    def test_no_rss_feed_or_footer_palette_label(self):
        feed_path = SITE_DIR / "feed.xml"
        self.assertFalse(feed_path.exists(), "RSS feed.xml should not be generated yet")

        for html_file in sorted(SITE_DIR.rglob("*.html")):
            text = html_file.read_text(encoding="utf-8")
            self.assertNotIn(
                "/feed.xml",
                text,
                f"Unexpected /feed.xml reference found in {html_file}",
            )
            self.assertNotIn(
                "cerulean / black / bone",
                text.lower(),
                f"Footer palette label should be removed from {html_file}",
            )

        index_html = (SITE_DIR / "index.html").read_text(encoding="utf-8")
        topbar_match = re.search(
            r'<div[^>]*class="[^"]*gw-topbar[^"]*"[^>]*>(.*?)</div>',
            index_html,
            re.DOTALL,
        )
        footer_match = re.search(
            r'<footer[^>]*class="[^"]*site-footer[^"]*"[^>]*>(.*?)</footer>',
            index_html,
            re.DOTALL,
        )
        self.assertIsNotNone(topbar_match, "Missing gw-topbar")
        self.assertIsNone(footer_match, "site-footer should be removed")
        self.assertIn('href="/sitemap/"', topbar_match.group(1))
        self.assertTrue((SITE_DIR / "sitemap.xml").is_file(), "XML sitemap.xml should still exist for search engines")
        self.assertNotIn("NAM // WEB", index_html)

    def test_html_sitemap_and_automatic_backlinks(self):
        sitemap_path = SITE_DIR / "sitemap/index.html"
        self.assertTrue(sitemap_path.is_file(), "Missing HTML sitemap /sitemap/")
        sm_html = sitemap_path.read_text(encoding="utf-8")

        for expected_href in (
            "/writings/blogs/i-have-failed-at-being-an-essayist/",
            "/writings/blogs/we-got-a-proof-for-the-generalised/",
            "/writings/blogs/the-new-politics/",
            "/writings/blogs/math-20-does-not-exist/",
            "/writings/blogs/nation-building-has-no-jugaad/",
            "/writings/blogs/doomscrolling-and-the-cinema/",
            "/writings/unfinished/piety/",
            "/writings/unfinished/dravidian-linguistics/",
            "/writings/notes/some-native-terms-in-kundagannada/",
            "/study/math/ye/",
            "/study/reading/books/",
            "/study/projects/programs/",
            "/about/",
            "/pictures/",
            "/sitemap.xml",
        ):
            self.assertIn(expected_href, sm_html, f"HTML sitemap missing link {expected_href}")

        self.assertIn('id="sitemap-filter"', sm_html)

        math2_html = (SITE_DIR / "writings/blogs/math-20-does-not-exist/index.html").read_text(encoding="utf-8")
        self.assertIn("gw-backlinks", math2_html, "Expected automatic Backlinks section on math-20-does-not-exist")
        self.assertIn("/writings/blogs/we-got-a-proof-for-the-generalised/", math2_html)

    def test_all_six_substack_blog_posts_and_images_render(self):
        blog_slugs = [
            "i-have-failed-at-being-an-essayist",
            "we-got-a-proof-for-the-generalised",
            "the-new-politics",
            "math-20-does-not-exist",
            "nation-building-has-no-jugaad",
            "doomscrolling-and-the-cinema",
        ]
        for slug in blog_slugs:
            page_path = SITE_DIR / "writings/blogs" / slug / "index.html"
            self.assertTrue(page_path.is_file(), f"Missing blog post output: {page_path}")
            raw_html = page_path.read_text(encoding="utf-8")
            parsed = parse_html_file(page_path)
            self.assertEqual(parsed.h1_count, 1, f"Expected 1 <h1> on {slug}, got {parsed.h1_count}")
            self.assertGreater(len(parsed.main_text), 500, f"Blog post {slug} unexpectedly short")
            self.assertNotIn("substackcdn", raw_html)
            self.assertNotIn("subscription-widget", raw_html)
            self.assertNotIn("[^", raw_html)
            self.assertIn("read this post on substack:", raw_html.lower())
            self.assertIn("https://teredu.substack.com/p/", raw_html)

        grh_html = (SITE_DIR / "writings/blogs/we-got-a-proof-for-the-generalised/index.html").read_text(encoding="utf-8")
        grh_parsed = parse_html_file(SITE_DIR / "writings/blogs/we-got-a-proof-for-the-generalised/index.html")
        self.assertEqual(len(grh_parsed.main_imgs), 3)
        for img in grh_parsed.main_imgs:
            src = img.get("src", "")
            self.assertTrue(src.startswith("/assets/blogs/"), f"Expected local blog image src, got {src}")
            self.assertTrue((SITE_DIR / src.lstrip("/")).is_file(), f"Missing built image {src}")
        self.assertIn("David Bessis", grh_html)


if __name__ == "__main__":
    unittest.main()
