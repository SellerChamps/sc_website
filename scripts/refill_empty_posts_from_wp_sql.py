#!/usr/bin/env python3
"""Refill empty/thin Jekyll blog posts from a WordPress mysql.sql dump.

Converts Avada Fusion Builder shortcodes into cleaned HTML suitable for
Kramdown posts. Remaps wp-content/uploads image URLs to /assets/images/blog/
and copies missing files from the backup uploads tree.

Usage:
  python3 scripts/refill_empty_posts_from_wp_sql.py \\
    --sql ~/Downloads/sc-wordpress-backup/wp-content/mysql.sql \\
    --uploads ~/Downloads/sc-wordpress-backup/wp-content/uploads

  python3 scripts/refill_empty_posts_from_wp_sql.py --dry-run
  python3 scripts/refill_empty_posts_from_wp_sql.py --slug what-is-multi-channel-retailing-a-beginners-guide
"""

from __future__ import annotations

import argparse
import html as html_lib
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POSTS = ROOT / "_posts"
BLOG_IMG = ROOT / "assets" / "images" / "blog"

DEFAULT_SQL = Path.home() / "Downloads/sc-wordpress-backup/wp-content/mysql.sql"
DEFAULT_UPLOADS = Path.home() / "Downloads/sc-wordpress-backup/wp-content/uploads"

WP_POST_COLS = [
    "ID",
    "post_author",
    "post_date",
    "post_date_gmt",
    "post_content",
    "post_title",
    "post_excerpt",
    "post_status",
    "comment_status",
    "ping_status",
    "post_password",
    "post_name",
    "to_ping",
    "pinged",
    "post_modified",
    "post_modified_gmt",
    "post_content_filtered",
    "post_parent",
    "guid",
    "menu_order",
    "post_type",
    "post_mime_type",
    "comment_count",
]

FM_RE = re.compile(r"^---\n(.*?)\n---\n?", re.S)
WORD_THRESHOLD = 80


def parse_mysql_values(line: str) -> list[list[str | None]]:
    """Parse one INSERT INTO `wp_posts` VALUES (...),(...); line into rows."""
    rows: list[list[str | None]] = []
    m = re.match(r"INSERT INTO `wp_posts` VALUES\s*", line)
    if not m:
        return rows
    i = m.end()
    n = len(line)
    while i < n:
        while i < n and line[i] in " \t\r\n,":
            i += 1
        if i >= n or line[i] == ";":
            break
        if line[i] != "(":
            raise ValueError(f"expected '(' at {i}")
        i += 1
        row: list[str | None] = []
        while True:
            while i < n and line[i] in " \t\r\n":
                i += 1
            if line[i] == "'":
                i += 1
                buf: list[str] = []
                while i < n:
                    c = line[i]
                    if c == "\\" and i + 1 < n:
                        nxt = line[i + 1]
                        mapping = {
                            "0": "\0",
                            "b": "\b",
                            "n": "\n",
                            "r": "\r",
                            "t": "\t",
                            "Z": "\x1a",
                        }
                        if nxt in mapping:
                            buf.append(mapping[nxt])
                        elif nxt in "\\'\"%_":
                            buf.append(nxt)
                        else:
                            buf.append(nxt)
                        i += 2
                    elif c == "'" and i + 1 < n and line[i + 1] == "'":
                        buf.append("'")
                        i += 2
                    elif c == "'":
                        i += 1
                        break
                    else:
                        buf.append(c)
                        i += 1
                row.append("".join(buf))
            elif line[i : i + 4] == "NULL" and (i + 4 >= n or line[i + 4] in ",)"):
                row.append(None)
                i += 4
            else:
                j = i
                while j < n and line[j] not in ",)":
                    j += 1
                row.append(line[i:j].strip())
                i = j
            while i < n and line[i] in " \t\r\n":
                i += 1
            if i < n and line[i] == ",":
                i += 1
                continue
            if i < n and line[i] == ")":
                i += 1
                break
            raise ValueError(f"bad field separator at {i}")
        rows.append(row)
    return rows


def load_published_posts(sql_path: Path) -> dict[str, dict[str, str | None]]:
    posts: dict[str, dict[str, str | None]] = {}
    with sql_path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.startswith("INSERT INTO `wp_posts`"):
                continue
            for row in parse_mysql_values(line):
                d = dict(zip(WP_POST_COLS, row))
                if d.get("post_type") != "post" or d.get("post_status") != "publish":
                    continue
                slug = d.get("post_name") or ""
                if not slug:
                    continue
                # Prefer longer content if duplicate slugs appear
                prev = posts.get(slug)
                if prev and len(prev.get("post_content") or "") >= len(
                    d.get("post_content") or ""
                ):
                    continue
                posts[slug] = d
    return posts


def strip_shortcode_attrs(tag: str) -> str:
    return tag.split()[0] if tag else tag


def fusion_to_html(content: str) -> str:
    """Convert Fusion Builder shortcodes into plain HTML fragments."""
    if not content:
        return ""

    text = content

    # Image frames: body is usually a bare URL (sometimes wrapped in <a>)
    def repl_image(m: re.Match[str]) -> str:
        inner = m.group(1).strip()
        url_m = re.search(r"https?://[^\s\"'<>\]]+", inner)
        if not url_m:
            url_m = re.search(r"/wp-content/uploads/[^\s\"'<>\]]+", inner)
        if not url_m:
            return ""
        url = url_m.group(0).rstrip(".,)")
        return f'\n<p><img src="{url}" alt="" /></p>\n'

    text = re.sub(
        r"\[fusion_imageframe[^\]]*\](.*?)\[/fusion_imageframe\]",
        repl_image,
        text,
        flags=re.I | re.S,
    )

    # Titles
    def repl_title(m: re.Match[str]) -> str:
        attrs = m.group(1) or ""
        inner = m.group(2).strip()
        level = 2
        size_m = re.search(r'size=["\'](\d+)["\']', attrs)
        if size_m:
            try:
                sz = int(size_m.group(1))
                if sz <= 1:
                    level = 1
                elif sz == 2:
                    level = 2
                elif sz == 3:
                    level = 3
                else:
                    level = 4
            except ValueError:
                level = 2
        # Prefer existing heading tags inside
        if re.search(r"<h[1-6]\b", inner, re.I):
            return f"\n{inner}\n"
        plain = re.sub(r"<[^>]+>", "", inner).strip()
        if not plain:
            return ""
        return f"\n<h{level}>{plain}</h{level}>\n"

    text = re.sub(
        r"\[fusion_title([^\]]*)\](.*?)\[/fusion_title\]",
        repl_title,
        text,
        flags=re.I | re.S,
    )

    # Text blocks: keep inner HTML
    text = re.sub(
        r"\[fusion_text[^\]]*\](.*?)\[/fusion_text\]",
        lambda m: f"\n{m.group(1).strip()}\n",
        text,
        flags=re.I | re.S,
    )

    # Drop remaining fusion shortcodes (containers, rows, columns, separators, etc.)
    text = re.sub(r"\[/?fusion_[^\]]+\]", "\n", text, flags=re.I)

    # Drop leftover empty shortcode-ish noise
    text = re.sub(r"\[/?[^\]]+\]", "", text)

    return text


KEEP_ATTRS = {"href", "src", "alt", "title", "target", "rel"}
VOID = {"img", "br", "hr", "meta", "link", "input", "source"}

# Slugs with a local /blog/{slug}/ permalink (lazy-loaded once).
_BLOG_SLUGS: set[str] | None = None


def _blog_slugs() -> set[str]:
    global _BLOG_SLUGS
    if _BLOG_SLUGS is None:
        slugs: set[str] = set()
        for path in POSTS.glob("*.md"):
            text = path.read_text(encoding="utf-8", errors="replace")
            m = re.search(r"^permalink:\s*(.+)$", text, re.M)
            if not m:
                continue
            perm = m.group(1).strip().strip("\"'").rstrip("/")
            if perm.startswith("/blog/"):
                slugs.add(perm.split("/")[-1].lower())
        _BLOG_SLUGS = slugs
    return _BLOG_SLUGS


def _maybe_blog_href(val: str) -> str:
    """Map legacy /slug/ post URLs to /blog/slug/ when the slug is a local post."""
    m = re.fullmatch(r"/([a-z0-9][a-z0-9\-]+)/?", val, flags=re.I)
    if not m:
        return val
    slug = m.group(1).lower()
    if slug in _blog_slugs():
        return f"/blog/{slug}/"
    return val
BLOCK = {
    "p",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "ul",
    "ol",
    "li",
    "table",
    "thead",
    "tbody",
    "tr",
    "td",
    "th",
    "blockquote",
    "pre",
    "div",
    "figure",
    "figcaption",
    "section",
    "aside",
    "hr",
}
INLINE = {"a", "strong", "b", "em", "i", "span", "br", "img", "code", "u", "sup", "sub"}
DROP_TAGS = {"script", "style", "svg", "iframe", "form", "button", "input"}


class _FusionHTMLCleaner(HTMLParser):
    """Rebuild Fusion HTML: keep useful tags, wrap top-level prose in <p>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str] = []
        self.drop_depth = 0
        self._pending: list[str] = []

    def _in_block(self) -> bool:
        return any(t in BLOCK for t in self.stack)

    def _flush_pending(self) -> None:
        if not self._pending:
            return
        text = "".join(self._pending).strip()
        self._pending = []
        if not text:
            return
        if self._in_block():
            self.out.append(text)
        else:
            # Split double-newline prose into paragraphs
            for para in re.split(r"\n\s*\n", text):
                para = re.sub(r"\s+", " ", para).strip()
                if para:
                    self.out.append(f"<p>{para}</p>\n")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in DROP_TAGS:
            self.drop_depth += 1
            return
        if self.drop_depth:
            return
        if tag == "span":
            # Keep span content, drop the wrapper
            self.stack.append("span")
            return
        if tag not in BLOCK and tag not in INLINE:
            return

        self._flush_pending()
        attr_map = {k.lower(): v for k, v in attrs if v is not None}
        # Remap URLs
        for key in ("href", "src"):
            if key not in attr_map:
                continue
            val = attr_map[key]
            val = re.sub(
                r"https?://(?:www\.)?sellerchamp\.com/wp-content/uploads/",
                "/assets/images/blog/",
                val,
                flags=re.I,
            )
            val = val.replace("/wp-content/uploads/", "/assets/images/blog/")
            val = re.sub(
                r"^https?://(?:www\.)?sellerchamp\.com(/.*)$",
                r"\1",
                val,
                flags=re.I,
            )
            if key == "href":
                val = _maybe_blog_href(val)
            attr_map[key] = val

        kept = []
        for k, v in attr_map.items():
            if k in KEEP_ATTRS:
                kept.append(f'{k}="{html_lib.escape(v, quote=True)}"')
        attr_s = (" " + " ".join(kept)) if kept else ""
        if tag in VOID:
            self.out.append(f"<{tag}{attr_s} />")
            return
        self.out.append(f"<{tag}{attr_s}>")
        self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in DROP_TAGS:
            if self.drop_depth:
                self.drop_depth -= 1
            return
        if self.drop_depth:
            return
        if tag == "span":
            if self.stack and self.stack[-1] == "span":
                self.stack.pop()
            return
        if tag not in BLOCK and tag not in INLINE:
            return
        self._flush_pending()
        # Close matching open tag if present
        if tag in self.stack:
            while self.stack:
                top = self.stack.pop()
                if top == "span":
                    continue
                self.out.append(f"</{top}>")
                if top in BLOCK:
                    self.out.append("\n")
                if top == tag:
                    break

    def handle_data(self, data: str) -> None:
        if self.drop_depth:
            return
        if not data:
            return
        # Inside any open tag (block or inline): emit text directly so we do
        # not wrap <b>foo</b> into <b><p>foo</p></b>.
        open_real = [t for t in self.stack if t != "span"]
        if open_real:
            if data.strip():
                self.out.append(data)
            elif data:
                self.out.append(" ")
            return
        self._pending.append(data)

    def close(self) -> None:  # type: ignore[override]
        self._flush_pending()
        while self.stack:
            top = self.stack.pop()
            if top == "span":
                continue
            self.out.append(f"</{top}>")
        super().close()

    def result(self) -> str:
        return "".join(self.out)


def clean_html(html: str, title: str = "") -> str:
    html = html_lib.unescape(html)
    html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.I | re.S)
    html = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.I | re.S)
    html = re.sub(r"<!--.*?-->", "", html, flags=re.S)

    # Always drop the first H1 (layout already renders the title)
    html = re.sub(r"<h1[^>]*>.*?</h1>", "", html, count=1, flags=re.I | re.S)

    parser = _FusionHTMLCleaner()
    parser.feed(html)
    parser.close()
    html = parser.result()

    # Repo rule: no em/en dash in user-facing copy
    html = html.replace("\u2014", " - ").replace("\u2013", "-")
    html = html.replace("&mdash;", " - ").replace("&ndash;", "-")

    # Soften common WP CTA footers that duplicate site chrome
    html = re.sub(
        r"<h5>\s*Try SellerChamp[^<]*</h5>\s*<p>\s*Schedule a demo today.*?</p>\s*"
        r'(?:<p>\s*)?<a[^>]*>\s*(?:<[^>]+>\s*)*Schedule Your Demo Today.*?</a>\s*(?:</p>)?',
        "",
        html,
        flags=re.I | re.S,
    )

    html = re.sub(r"<p>\s*</p>", "", html, flags=re.I)
    html = re.sub(r"<h([1-6])>\s*</h\1>\s*", "", html, flags=re.I)
    # Collapse whitespace-only heading leftovers like <h2>\n</h2>
    html = re.sub(r"<h([1-6])>\s+</h\1>\s*", "", html, flags=re.I)

    # Merge mid-sentence emphasis that got split across paragraphs:
    # <p>A</p><b>term</b><p>rest -> <p>A <b>term</b> rest
    inline_run = (
        r"(?:<(?:b|strong|em|i|a)(?:\s[^>]*)?>[\s\S]*?</(?:b|strong|em|i|a)>|"
        r"<(?:b|strong|em|i|br)(?:\s[^>]*)?/\s*>)\s*"
    )
    html = re.sub(
        rf"<p>([^<]*)</p>\s*((?:{inline_run})+)<p>",
        lambda m: f"<p>{m.group(1).rstrip()} {m.group(2).strip()} ",
        html,
        flags=re.I,
    )
    # Also: </p><b>x</b><p> mid-doc
    html = re.sub(
        rf"</p>\s*((?:{inline_run})+)<p>",
        lambda m: f" {m.group(1).strip()} ",
        html,
        flags=re.I,
    )

    # Top-level bare <b>/<i> lines -> paragraphs
    html = re.sub(
        r"(?m)^(<(?:b|strong|em|i)>[\s\S]*?</(?:b|strong|em|i)>)\s*$",
        r"<p>\1</p>",
        html,
    )

    html = re.sub(r"\n{3,}", "\n\n", html).strip() + "\n"
    # title unused after always-drop-first-h1; keep param for call-site stability
    _ = title
    return html


def ensure_images(html: str, uploads: Path, dry_run: bool) -> int:
    """Copy missing /assets/images/blog/... files from WP uploads backup."""
    copied = 0
    for m in re.finditer(r'/assets/images/blog/([^"\'\s>]+)', html):
        rel = m.group(1).split("?")[0]
        dest = BLOG_IMG / rel
        if dest.exists():
            continue
        src = uploads / rel
        # Prefer non-sized original if sized variant missing
        if not src.exists():
            wider = re.sub(r"-\d+x\d+(?=\.\w+$)", "", rel)
            if wider != rel and (uploads / wider).exists():
                src = uploads / wider
                # keep dest as sized name requested, or remap later via format script
        if not src.exists():
            continue
        if dry_run:
            copied += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied += 1
    return copied


def slug_from_post_path(path: Path, fm: str) -> str:
    perm = re.search(r"^permalink:\s*(.+)$", fm, re.M)
    if perm:
        u = perm.group(1).strip().strip("\"'").rstrip("/")
        return u.split("/")[-1]
    return re.sub(r"^\d{4}-\d{2}-\d{2}-", "", path.stem)


def body_word_count(body: str) -> int:
    no_imgs = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", body)
    no_imgs = re.sub(r"<img\b[^>]*>", "", no_imgs, flags=re.I)
    no_imgs = re.sub(r"<[^>]+>", " ", no_imgs)
    return len(re.findall(r"\w+", no_imgs))


def thin_posts(threshold: int = WORD_THRESHOLD) -> list[Path]:
    out: list[Path] = []
    for path in sorted(POSTS.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        m = FM_RE.match(text)
        body = text[m.end() :] if m else text
        if body_word_count(body) < threshold:
            out.append(path)
    return out


def refill_one(
    path: Path,
    wp: dict[str, str | None],
    uploads: Path,
    dry_run: bool,
) -> tuple[bool, str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    m = FM_RE.match(text)
    if not m:
        return False, "no front matter"
    fm = m.group(1)
    slug = slug_from_post_path(path, fm)
    content = wp.get("post_content") or ""
    title = wp.get("post_title") or ""
    if len(content) < 200:
        return False, f"WP content too short ({len(content)} chars)"

    html = fusion_to_html(content)
    html = clean_html(html, title=title)
    if body_word_count(html) < 40:
        return False, f"converted body still thin ({body_word_count(html)} words)"

    imgs = ensure_images(html, uploads, dry_run=dry_run)
    if dry_run:
        return True, f"would refill ({body_word_count(html)} words, ~{imgs} images to copy)"

    # Ensure reskin flag stays if present; otherwise leave fm alone
    out = f"---\n{fm.rstrip()}\n---\n\n{html}"
    path.write_text(out, encoding="utf-8")
    return True, f"refilled ({body_word_count(html)} words, {imgs} images copied)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql", type=Path, default=DEFAULT_SQL)
    parser.add_argument("--uploads", type=Path, default=DEFAULT_UPLOADS)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--slug", type=str, action="append", help="Only refill this permalink slug (repeatable)")
    parser.add_argument(
        "--threshold",
        type=int,
        default=WORD_THRESHOLD,
        help="Refill posts with fewer than N non-image words (default 80)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="With --slug, refill even if the local post is not thin",
    )
    args = parser.parse_args()

    if not args.sql.exists():
        print(f"SQL dump not found: {args.sql}", file=sys.stderr)
        return 1
    if not args.uploads.exists():
        print(f"Uploads dir not found: {args.uploads}", file=sys.stderr)
        return 1

    print(f"Loading posts from {args.sql} ...")
    posts = load_published_posts(args.sql)
    print(f"Published WP posts: {len(posts)}")

    if args.slug:
        wanted = set(args.slug)
        targets = []
        found: set[str] = set()
        for path in sorted(POSTS.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="replace")
            m = FM_RE.match(text)
            fm = m.group(1) if m else ""
            slug = slug_from_post_path(path, fm)
            if slug in wanted:
                targets.append(path)
                found.add(slug)
        missing = wanted - found
        if missing:
            print(f"No local post for slug(s): {', '.join(sorted(missing))}", file=sys.stderr)
            if not targets:
                return 1
        if not args.force:
            # Still allow explicit slug refill of non-thin posts when --force omitted:
            # slug mode always refills the named posts.
            pass
    else:
        targets = thin_posts(args.threshold)

    print(f"Candidates: {len(targets)}")
    ok = 0
    for path in targets:
        text = path.read_text(encoding="utf-8", errors="replace")
        m = FM_RE.match(text)
        fm = m.group(1) if m else ""
        slug = slug_from_post_path(path, fm)
        wp = posts.get(slug)
        if not wp:
            print(f"MISS {path.name}: no WP post for slug={slug}")
            continue
        success, msg = refill_one(path, wp, args.uploads, args.dry_run)
        print(f"{'OK' if success else 'SKIP'} {path.name}: {msg}")
        if success:
            ok += 1

    print(f"Done: {ok}/{len(targets)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
