# The blog: how to add a post

Round BLOG1, 22 December 2026. The blog at `/blog` is a folder of Markdown files:
`fabric_backend/page_templates/blog/<slug>.md`. A file in the folder is a post. Nothing else names it: the list, the
post's page, its Markdown twin (`/blog/<slug>.md`), the Atom feed (`/blog/feed.xml`), the sitemap, `llms.txt` and
`llms-full.txt` all read the folder (`pages.BLOG_POSTS`).

## 1. Write the file

The slug is the file name: lower case, words joined by `-`. The file starts with front matter between two `---` lines,
one `key: value` per line, then the article:

```markdown
---
title: Four Counts to Run Before You Trust a Relationship in a Lakehouse
date: 2026-12-22
description: One or two sentences under 160 characters; the meta description, the feed summary and the list's text.
image: /static/blog/my-picture.webp
image_alt: What the picture shows, in words, for someone who cannot see it.
tags: Microsoft Fabric, Lakehouse, SQL
---
# Four Counts to Run Before You Trust a Relationship in a Lakehouse

The article in the docs' Markdown: headings, paragraphs, lists, tables, code blocks, links.
```

- `title`, `date` (YYYY-MM-DD) and `description` are required. Put a value with a colon in quotes.
- The first line of the article is `# ` and the same title.
- `image` and `image_alt` go together. The image is a file of the site under `/static/` (new pictures go in
  `fabric_backend/static/blog/`). A WebP or PNG image is also the post's Open Graph and Twitter image; an SVG is shown on
  the page only, and social sites get the site's card.
- `tags`: a few words, separated by commas.
- More pictures in the article: a line that is only `![alt text](/static/blog/other.webp)` becomes a figure.
- A `## FAQ` section with `### question` headings adds FAQPage JSON-LD.

## 2. Pictures

Our own pictures only, no vendor logos: screenshots of the site or of the synthetic samples run locally, or a diagram
already in `fabric_backend/static/`. Take a screenshot at device scale 2 (Playwright, viewport 1200 × 630), then
compress it to WebP about 1600 pixels wide (Pillow, quality around 78). Keep the folder well under 3 MB.
The page policy (`img-src 'self'`) is not changed for the blog: nothing loads from another host.

## 3. The rules for the text

A post is public text and follows the same rules as the site (`tools/docs_lint.py`, `tests/test_blog1_blog.py`): no
time, speed or saving claims; no prices; none of the banned words (the list is in the test); no customer, person or
tenant names; synthetic data said as synthetic. A post that names Krusgraph ends with its status (public preview) and
"Krusgraph is independent and not a Microsoft product." Link to the docs for the details rather than repeating them.

## 4. Check

```bash
python3 tools/docs_lint.py
python -m pytest tests/test_blog1_blog.py tests/test_blog.py tests/test_d2_explainers.py -q
```

Merging to `main` publishes the post (the site deploys from `main`).
