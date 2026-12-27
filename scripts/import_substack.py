#!/usr/bin/env python3
"""Losslessly import all posts and embedded images from teredu.substack.com RSS feed into _blogs/."""

from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


REPO_ROOT = Path(__file__).resolve().parent.parent
BLOGS_DIR = REPO_ROOT / "_blogs"
ASSETS_BLOGS_DIR = REPO_ROOT / "assets" / "blogs"
FEED_URL = "https://teredu.substack.com/feed"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"

SKIP_DIV_CLASSES = {
    "subscription-widget-wrap-editor",
    "subscription-widget",
    "captioned-button-wrap",
    "image-link-expand",
    "fake-input-wrapper",
}
SKIP_TAGS = {"form", "input", "button", "svg", "path", "g", "line", "polyline", "source"}
VOID_TAGS = {"br", "hr", "img", "input", "meta", "link", "source"}


@dataclass
class Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)
    text: str = ""

    def classes(self) -> set:
        return set((self.attrs.get("class") or "").split())

    def find_all(self, tag: str) -> list:
        out = []
        if self.tag == tag:
            out.append(self)
        for ch in self.children:
            if isinstance(ch, Node) and ch.tag != "#text":
                out.extend(ch.find_all(tag))
        return out

    def find_first(self, tag: str):
        for ch in self.children:
            if ch.tag == tag:
                return ch
            res = ch.find_first(tag)
            if res is not None:
                return res
        return None


class DOMBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag.lower(), dict(attrs))
        self.stack[-1].children.append(node)
        if tag.lower() not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag.lower(), dict(attrs))
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        t = tag.lower()
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == t:
                del self.stack[idx:]
                break

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(Node("#text", text=data))


def parse_dom(markup: str) -> Node:
    builder = DOMBuilder()
    builder.feed(markup)
    builder.close()
    return builder.root


def should_skip_node(node: Node) -> bool:
    if node.tag in SKIP_TAGS:
        return True
    cls = node.classes()
    if node.tag == "div" and (cls & SKIP_DIV_CLASSES):
        return True
    if node.tag == "p" and "button-wrapper" in cls:
        return True
    return False


def rewrite_url(url: str, known_slugs: set) -> str:
    if not url:
        return url
    parsed = urllib.parse.urlparse(url)
    if parsed.netloc == "teredu.substack.com" and parsed.path.startswith("/p/"):
        slug = parsed.path[len("/p/"):].strip("/")
        if slug in known_slugs:
            return f"/writings/blogs/{slug}/"
    return url


def extract_original_image_url(cdn_url: str) -> tuple[str, str]:
    """Return (download_candidates_primary, filename) from a Substack CDN image URL."""
    marker = "/https%3A%2F%2F"
    if marker in cdn_url:
        encoded = "https%3A%2F%2F" + cdn_url.split(marker, 1)[1]
        original = urllib.parse.unquote(encoded)
    else:
        original = cdn_url
    fname = Path(urllib.parse.urlparse(original).path).name
    return original, fname


def download_image(cdn_url: str) -> str:
    ASSETS_BLOGS_DIR.mkdir(parents=True, exist_ok=True)
    orig_url, fname = extract_original_image_url(cdn_url)
    dest = ASSETS_BLOGS_DIR / fname
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  [img cached] {fname}")
        return fname

    last_err = None
    for candidate in (orig_url, cdn_url):
        try:
            req = urllib.request.Request(candidate, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
            if data:
                dest.write_bytes(data)
                print(f"  [img saved] {fname} ({len(data)} bytes) from {urllib.parse.urlparse(candidate).netloc}")
                return fname
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Failed to download image {fname}: {last_err}")


def wrap_delim(text: str, delim: str) -> str:
    """Wrap inline emphasis cleanly so leading/trailing spaces sit OUTSIDE markers."""
    if not text:
        return ""
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    core = text.strip()
    if not core:
        return text
    return f"{lead}{delim}{core}{delim}{trail}"


def render_inline_html(node: Node, known_slugs: set) -> str:
    """Render inline subtree as safe HTML (for figcaptions where Markdown won't parse)."""
    if node.tag == "#text":
        return html.escape(node.text, quote=False)
    if should_skip_node(node):
        return ""
    if node.tag == "a" and "footnote-anchor" in node.classes():
        num = "".join(render_inline_html(c, known_slugs) for c in node.children).strip()
        return f"<sup><a href=\"#fn:{num}\">{num}</a></sup>"
    inner = "".join(render_inline_html(c, known_slugs) for c in node.children)
    if node.tag in ("em", "i"):
        return f"<em>{inner}</em>" if inner else ""
    if node.tag in ("strong", "b"):
        return f"<strong>{inner}</strong>" if inner else ""
    if node.tag == "a":
        href = rewrite_url(node.attrs.get("href", ""), known_slugs)
        return f'<a href="{html.escape(href, quote=True)}">{inner}</a>'
    if node.tag == "br":
        return "<br>"
    return inner


def render_inline_md(node: Node, known_slugs: set) -> str:
    """Render inline subtree as clean Kramdown Markdown preserving every character and boundary space."""
    if node.tag == "#text":
        return node.text
    if should_skip_node(node):
        return ""
    if node.tag == "a" and "footnote-anchor" in node.classes():
        num = "".join(render_inline_md(c, known_slugs) for c in node.children).strip()
        return f"[^{num}]"
    if node.tag == "br":
        return "  \n"
    inner = "".join(render_inline_md(c, known_slugs) for c in node.children)
    if node.tag in ("em", "i"):
        return wrap_delim(inner, "*")
    if node.tag in ("strong", "b"):
        return wrap_delim(inner, "**")
    if node.tag == "a":
        href = rewrite_url(node.attrs.get("href", ""), known_slugs)
        if not href:
            return inner
        lead = inner[: len(inner) - len(inner.lstrip())]
        trail = inner[len(inner.rstrip()):]
        core = inner.strip()
        if not core:
            return inner
        # If link text is identical to bare URL, keep clean Markdown link
        return f"{lead}[{core}]({href}){trail}"
    return inner


def render_blocks(nodes: list, known_slugs: set, footnotes: list, download_imgs: bool = True) -> list:
    blocks = []
    for node in nodes:
        if node.tag == "#text":
            if node.text.strip():
                blocks.append(node.text.strip())
            continue
        if should_skip_node(node):
            continue

        cls = node.classes()
        if node.tag == "div" and "footnote" in cls:
            num_node = None
            content_node = None
            for ch in node.children:
                if ch.tag == "a" and "footnote-number" in ch.classes():
                    num_node = ch
                elif ch.tag == "div" and "footnote-content" in ch.classes():
                    content_node = ch
            if num_node is not None and content_node is not None:
                num = "".join(c.text for c in num_node.children if c.tag == "#text").strip()
                fn_paras = []
                for p in content_node.children:
                    if p.tag == "p":
                        txt = "".join(render_inline_md(c, known_slugs) for c in p.children).strip()
                        if txt:
                            fn_paras.append(txt)
                    else:
                        txt = render_inline_md(p, known_slugs).strip()
                        if txt:
                            fn_paras.append(txt)
                joined = "\n    ".join(fn_paras)
                footnotes.append((num, joined))
            continue

        if node.tag == "div" and "captioned-image-container" in cls:
            fig = node.find_first("figure")
            if fig is not None:
                blocks.extend(render_blocks([fig], known_slugs, footnotes, download_imgs))
            continue

        if node.tag == "figure":
            img = node.find_first("img")
            cap = node.find_first("figcaption")
            if img is not None:
                src = img.attrs.get("src", "")
                alt = img.attrs.get("alt") or ""
                if download_imgs and src:
                    fname = download_image(src)
                    local_src = f"/assets/blogs/{fname}"
                else:
                    local_src = src
                cap_html = ""
                if cap is not None:
                    cap_inner = "".join(render_inline_html(c, known_slugs) for c in cap.children).strip()
                    if cap_inner:
                        cap_html = f"\n  <figcaption>{cap_inner}</figcaption>"
                        if not alt:
                            alt = re.sub(r"<[^>]+>", "", html.unescape(cap_inner)).strip()
                blocks.append(
                    f'<figure class="blog-figure">\n'
                    f'  <img src="{local_src}" alt="{html.escape(alt, quote=True)}" loading="lazy">'
                    f'{cap_html}\n'
                    f'</figure>'
                )
            continue

        if node.tag in ("h1", "h2", "h3", "h4"):
            lvl = {"h1": "##", "h2": "##", "h3": "###", "h4": "####"}[node.tag]
            txt = "".join(render_inline_md(c, known_slugs) for c in node.children).strip()
            if txt:
                blocks.append(f"{lvl} {txt}")
            continue

        if node.tag == "p":
            txt = "".join(render_inline_md(c, known_slugs) for c in node.children).strip()
            if txt:
                blocks.append(txt)
            continue

        if node.tag == "blockquote":
            sub_fn = []
            inner_blocks = render_blocks(node.children, known_slugs, sub_fn, download_imgs)
            if inner_blocks:
                quoted_lines = []
                for bi, b in enumerate(inner_blocks):
                    if bi > 0:
                        quoted_lines.append(">")
                    for line in b.splitlines():
                        quoted_lines.append(f"> {line}")
                blocks.append("\n".join(quoted_lines))
            footnotes.extend(sub_fn)
            continue

        if node.tag == "ul":
            items = []
            for li in node.children:
                if li.tag == "li":
                    sub_blocks = render_blocks(li.children, known_slugs, footnotes, download_imgs)
                    if sub_blocks:
                        items.append(f"- {sub_blocks[0]}")
                        for extra in sub_blocks[1:]:
                            items.append(f"  {extra}")
            if items:
                blocks.append("\n".join(items))
            continue

        if node.tag == "ol":
            items = []
            idx = 1
            for li in node.children:
                if li.tag == "li":
                    sub_blocks = render_blocks(li.children, known_slugs, footnotes, download_imgs)
                    if sub_blocks:
                        items.append(f"{idx}. {sub_blocks[0]}")
                        for extra in sub_blocks[1:]:
                            items.append(f"   {extra}")
                        idx += 1
            if items:
                blocks.append("\n".join(items))
            continue

        # Fallback: descend into wrapper divs / unknown containers
        blocks.extend(render_blocks(node.children, known_slugs, footnotes, download_imgs))

    return blocks


def extract_plain_text_from_rss(content_html: str) -> str:
    """Extract normalized word sequence from cleaned Substack HTML for lossless verification."""
    root = parse_dom(content_html)
    chunks = []

    def walk(node: Node):
        if node.tag == "#text":
            chunks.append(node.text)
            return
        if should_skip_node(node):
            return
        if node.tag == "a" and "footnote-anchor" in node.classes():
            return
        if node.tag == "div" and "footnote" in node.classes():
            for ch in node.children:
                if ch.tag == "div" and "footnote-content" in ch.classes():
                    walk(ch)
            return
        for ch in node.children:
            walk(ch)
        if node.tag in ("p", "h1", "h2", "h3", "li", "figcaption", "blockquote", "div"):
            chunks.append(" ")

    walk(root)
    return " ".join("".join(chunks).split())


def yaml_quote(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def main():
    req = urllib.request.Request(FEED_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        xml_bytes = resp.read()

    root = ET.fromstring(xml_bytes)
    ns = {"content": "http://purl.org/rss/1.0/modules/content/"}
    items = root.findall("./channel/item")
    print(f"Fetched {len(items)} posts from {FEED_URL}")

    parsed_items = []
    known_slugs = set()
    for it in items:
        link = (it.findtext("link") or "").strip()
        slug = urllib.parse.urlparse(link).path.rstrip("/").split("/")[-1]
        known_slugs.add(slug)
        parsed_items.append({
            "slug": slug,
            "title": (it.findtext("title") or "").strip(),
            "subtitle": (it.findtext("description") or "").strip(),
            "link": link,
            "pub_date": parsedate_to_datetime((it.findtext("pubDate") or "").strip()),
            "html": it.findtext("content:encoded", default="", namespaces=ns),
        })

    BLOGS_DIR.mkdir(parents=True, exist_ok=True)
    for item in parsed_items:
        print(f"Importing: {item['slug']} ({item['title']})")
        dom = parse_dom(item["html"])
        footnotes = []
        blocks = render_blocks(dom.children, known_slugs, footnotes, download_imgs=True)

        body_parts = ["\n\n".join(blocks)]
        if footnotes:
            fn_lines = [f"[^{num}]: {text}" for num, text in footnotes]
            body_parts.append("\n\n".join(fn_lines))
        body = "\n\n".join(part for part in body_parts if part.strip()) + "\n"

        dt_str = item["pub_date"].strftime("%Y-%m-%d %H:%M:%S %z")
        fm = [
            "---",
            "layout: entry",
            f"title: {yaml_quote(item['title'])}",
            f"subtitle: {yaml_quote(item['subtitle'])}",
            f"description: {yaml_quote(item['subtitle'])}",
            f"date: {dt_str}",
            f"original_url: {yaml_quote(item['link'])}",
            "---",
        ]
        out_path = BLOGS_DIR / f"{item['slug']}.md"
        out_path.write_text("\n".join(fm) + "\n" + body, encoding="utf-8")
        print(f"  [wrote] {out_path.relative_to(REPO_ROOT)} ({len(footnotes)} footnotes)")

    gitkeep = BLOGS_DIR / ".gitkeep"
    if gitkeep.exists():
        gitkeep.unlink()
        print("Removed _blogs/.gitkeep")


if __name__ == "__main__":
    main()
