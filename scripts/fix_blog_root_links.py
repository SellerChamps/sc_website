#!/usr/bin/env python3
"""Fix legacy root blog links and ensure /{slug}/ redirects to /blog/{slug}/.

WordPress served many posts at /slug/. This site uses /blog/slug/. Content
imported from WP sometimes still links to /slug/. This script:

1. Rewrites href="/slug/" (and markdown equivalents) to /blog/slug/ when slug
   is a published blog post and not a real marketing page.
2. Adds redirect_from: /{slug}/ on posts that lack it (jekyll-redirect-from),
   unless that path is already claimed by a page/landing.
3. Applies a small map of known dead marketing URLs to current ones.

Usage:
  python3 scripts/fix_blog_root_links.py
  python3 scripts/fix_blog_root_links.py --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POSTS = ROOT / "_posts"
FM_RE = re.compile(r"^---\n(.*?)\n---\n?", re.S)

KNOWN_ALIASES = {
    "/pricing-fullsuite-v2/": "/pricing/",
    "/pricing-fullsuite-v2": "/pricing/",
    "/Ebay-fee-calculator": "/ebay-fee-calculator/",
    "/Ebay-fee-calculator/": "/ebay-fee-calculator/",
}


def load_site_paths() -> set[str]:
    """Paths owned by pages/landings (normalized with trailing slash)."""
    owned: set[str] = set()
    for pattern in ("pages/**/*.html", "landing/**/*.html", "*.html"):
        for path in ROOT.glob(pattern):
            if "_site" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if not text.startswith("---"):
                continue
            fm = text.split("---", 2)[1]
            m = re.search(r"^permalink:\s*(.+)$", fm, re.M)
            if m:
                perm = m.group(1).strip().strip("\"'").rstrip("/") + "/"
                owned.add(perm)
            for rm in re.findall(r"^\s*-\s*['\"]?(/[^'\"\n]+)", fm, re.M):
                owned.add(rm.strip().rstrip("/") + "/")
    # blog index also owns some tool redirects
    blog_index = ROOT / "blog" / "index.html"
    if blog_index.exists():
        text = blog_index.read_text(encoding="utf-8", errors="replace")
        if text.startswith("---"):
            fm = text.split("---", 2)[1]
            for rm in re.findall(r"^\s*-\s*['\"]?(/[^'\"\n]+)", fm, re.M):
                owned.add(rm.strip().rstrip("/") + "/")
    return owned


def load_blog_posts() -> list[tuple[str, Path, str, str]]:
    """List of (slug, path, permalink, front_matter). Includes duplicate slugs."""
    out: list[tuple[str, Path, str, str]] = []
    for path in sorted(POSTS.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        m = FM_RE.match(text)
        if not m:
            continue
        fm = m.group(1)
        pm = re.search(r"^permalink:\s*(.+)$", fm, re.M)
        if not pm:
            continue
        perm = pm.group(1).strip().strip("\"'").rstrip("/") + "/"
        slug = perm.rstrip("/").split("/")[-1]
        out.append((slug, path, perm, fm))
    return out


def rewrite_content_links(
    text: str, blog_slugs: dict[str, str], site_paths: set[str]
) -> tuple[str, int]:
    """blog_slugs maps slug -> canonical /blog/slug/ permalink."""
    count = 0

    def repl_href(m: re.Match[str]) -> str:
        nonlocal count
        quote = m.group(1)
        slug = m.group(2)
        trail = m.group(3) or ""
        key = f"/{slug}/"
        if slug not in blog_slugs:
            return m.group(0)
        if key in site_paths:
            return m.group(0)
        count += 1
        return f"href={quote}{blog_slugs[slug].rstrip('/')}{trail or '/'}{quote}"

    text = re.sub(
        r"""href=(["'])/(?!blog/|assets/)([a-zA-Z0-9][a-zA-Z0-9\-]*?)(/?)(\1)""",
        repl_href,
        text,
    )

    def repl_md(m: re.Match[str]) -> str:
        nonlocal count
        slug = m.group(1)
        trail = m.group(2) or ""
        key = f"/{slug}/"
        if slug not in blog_slugs:
            return m.group(0)
        if key in site_paths:
            return m.group(0)
        count += 1
        return f"]({blog_slugs[slug].rstrip('/')}{trail or '/'})"

    text = re.sub(
        r"""\]\(/(?!blog/|assets/)([a-zA-Z0-9][a-zA-Z0-9\-]*?)(/?)\)""",
        repl_md,
        text,
    )

    for old, new in KNOWN_ALIASES.items():
        dest = new.rstrip("/") + "/"
        # Keep #fragments when rewriting aliases
        simple = re.compile(
            rf'(href=["\']){re.escape(old.rstrip("/"))}/?(?P<frag>#[^"\']*)?(["\'])'
        )
        text, n = simple.subn(
            lambda m: f"{m.group(1)}{dest}{m.group('frag') or ''}{m.group(3)}",
            text,
        )
        count += n
        md = re.compile(rf"\]\({re.escape(old.rstrip('/'))}/?(?P<frag>#[^)]*)?\)")
        text, n2 = md.subn(
            lambda m: f"]({dest}{m.group('frag') or ''})",
            text,
        )
        count += n2

    return text, count


def ensure_root_redirect(fm: str, slug: str, site_paths: set[str]) -> tuple[str, bool]:
    root = f"/{slug}/"
    if root in site_paths:
        return fm, False
    # already present?
    existing = {
        r.strip().rstrip("/") + "/"
        for r in re.findall(r"^\s*-\s*['\"]?(/[^'\"\n]+)", fm, re.M)
    }
    if root in existing:
        return fm, False

    if re.search(r"^redirect_from:\s*\n(?:[ \t]*-[ \t]*.+\n?)+", fm, re.M):
        fm = re.sub(
            r"^(redirect_from:\s*\n(?:[ \t]*-[ \t]*.+\n?)+)",
            rf"\1  - {root}\n",
            fm,
            count=1,
            flags=re.M,
        )
    elif re.search(r"^redirect_from:\s*$", fm, re.M):
        fm = re.sub(
            r"^(redirect_from:\s*)$",
            rf"\1\n  - {root}",
            fm,
            count=1,
            flags=re.M,
        )
    else:
        # insert after permalink
        if re.search(r"^permalink:\s*.+$", fm, re.M):
            fm = re.sub(
                r"^(permalink:\s*.+)$",
                rf"\1\nredirect_from:\n  - {root}",
                fm,
                count=1,
                flags=re.M,
            )
        else:
            fm = f"redirect_from:\n  - {root}\n" + fm
    return fm, True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    site_paths = load_site_paths()
    blog_posts = load_blog_posts()
    blog_slugs = {slug: perm for slug, _path, perm, _fm in blog_posts}
    print(f"Blog post files: {len(blog_posts)}; unique slugs: {len(blog_slugs)}; site-owned paths: {len(site_paths)}")

    content_fixes = 0
    redirect_fixes = 0
    files_touched = 0

    # 1) Rewrite links in content files
    scan_globs = (
        "_posts/*.md",
        "pages/**/*.html",
        "landing/**/*.html",
        "_includes/**/*.html",
        "*.html",
    )
    for pattern in scan_globs:
        for path in ROOT.glob(pattern):
            if "_site" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            new_text, n = rewrite_content_links(text, blog_slugs, site_paths)
            if n == 0:
                continue
            content_fixes += n
            files_touched += 1
            print(f"LINKS {path.relative_to(ROOT)}: {n}")
            if not args.dry_run:
                path.write_text(new_text, encoding="utf-8")

    # 2) Ensure root redirects on every post file
    for slug, path, _perm, _fm in blog_posts:
        text = path.read_text(encoding="utf-8", errors="replace")
        m = FM_RE.match(text)
        if not m:
            continue
        fm = m.group(1)
        body = text[m.end() :]
        new_fm, changed = ensure_root_redirect(fm, slug, site_paths)
        if not changed:
            continue
        redirect_fixes += 1
        if redirect_fixes <= 5 or redirect_fixes % 50 == 0:
            print(f"REDIR {path.name}: add /{slug}/")
        if not args.dry_run:
            path.write_text(f"---\n{new_fm.rstrip()}\n---\n{body}", encoding="utf-8")

    print(
        f"Done: {content_fixes} link rewrites in {files_touched} files; "
        f"{redirect_fixes} root redirects added"
        + (" (dry-run)" if args.dry_run else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
