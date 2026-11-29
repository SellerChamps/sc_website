# Agents working in `sc_website`

SellerChamp marketing site (Jekyll).

**Migration:** This repo **replaces** sellerchamp.com. Staging: **site.sellerchamp.com**. Cutover: repoint sellerchamp.com here when every legacy URL is covered (page or 301). Migrated content is **rewritten and re-skinned** to match this design system — no blind WordPress HTML paste. Charter: [`docs/SITE_MIGRATION.md`](docs/SITE_MIGRATION.md).

## SellerChamp skills (symlinks)

Project skills live under `.cursor/skills/`. They point at the canonical tree in:

`~/Documents/automations/sellerchamp/`

| Skill | Path |
| --- | --- |
| Head of Growth (entry + Google Ads + marketingskills) | `.cursor/skills/head-of-growth/` |
| Executive Assistant | `.cursor/skills/executive-assistant/` |

Org-wide skill index and ground rules: read `~/Documents/automations/sellerchamp/CLAUDE.md` when a task spans more than this repo.

Before marketing or landing work, read `.agents/product-marketing.md` (shared with the SellerChamp automations repo).

## Product updates section

When a new monthly product-update blog post is published (`_posts/*-product-updates.md` or similar), also update the homepage `#product-updates` section in `_includes/homepage-seo-pack-bottom.html`:

- Show the three newest product-update posts, newest first.
- Move the `Latest` badge to the newest card.
- Use 3 to 4 short bullets per card, taken from the post's spotlight and section headings.

The blog index at `/blog/product-updates/` updates on its own from `_data/blog_sections.yml`.

## Voice

Apply global **`simple-english`**: `~/.cursor/skills/simple-english/SKILL.md`. **The Reply** for chat; **The Document** for landing copy, docs, and long copy.

**No em dash (—)** in any marketing or user-facing copy. See `.cursor/rules/no-em-dash.mdc`.