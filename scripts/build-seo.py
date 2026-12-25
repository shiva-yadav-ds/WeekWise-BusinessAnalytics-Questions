#!/usr/bin/env python3
"""Build crawlable study pages and metadata without a runtime/build dependency."""
import argparse
import datetime
import html
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'seo-config.json').read_text())
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--site-url', default='https://shiva-yadav-ds.github.io/WeekWise-BusinessAnalytics-Questions/', help='Published HTTPS URL, including the project path')
parser.add_argument('--lastmod', default=datetime.date.today().isoformat(), help='Sitemap <lastmod> date (YYYY-MM-DD); defaults to today')
args = parser.parse_args()
BASE = args.site_url.rstrip('/') + '/'
url = urlsplit(BASE)
if url.scheme != 'https' or not url.netloc or url.query or url.fragment:
    parser.error('--site-url must be an absolute HTTPS URL without a query or fragment')
WEEKS = CONFIG['weeks']
esc = html.escape
HUB = {'@type': 'Organization', 'name': 'IITM Scholar Hub', 'url': 'https://iitm-scholar-hub.pages.dev/'}
SUBJECT_LINKS = ['https://shiva-yadav-ds.github.io/MAD-2-WeekWise-Pyq/', 'https://shiva-yadav-ds.github.io/MLT_weekwise_questions/', 'https://shiva-yadav-ds.github.io/MLP-WeekWise-Pyqs/', 'https://shiva-yadav-ds.github.io/intro-dl-and-genai-WeekWise-Pyq/', 'https://shiva-yadav-ds.github.io/Mad-1-WeekWise-Pyqs/', 'https://shiva-yadav-ds.github.io/Java-WeekWise-Pyqs/', 'https://shiva-yadav-ds.github.io/System-Commands-WeekWise-Pyqs/', 'https://shiva-yadav-ds.github.io/BDM-WeekWise-Pyqs/', 'https://23f3004032.github.io/MLF/', 'https://drive.google.com/drive/folders/16rXtil7VPZmqKIHI9Njrr5WKjwjy8Cyd']
PDF = 'output/pdf/Business_Analytics_week_{i}_QP.pdf?v=' + re.search(r'const PDF_VERSION = "([0-9a-f]+)";', (ROOT / 'app.js').read_text())[1]
FONTS = 'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&amp;family=Plus+Jakarta+Sans:wght@700;800&amp;display=swap'


def schema_script(graph, extra=None):
    value = json.dumps({'@context': 'https://schema.org', '@graph': graph}, ensure_ascii=False, indent=2)
    # one-line properties placed right after the node's "@id" line, e.g. the Scholar Hub publisher
    for node_id, props in (extra or {}).items():
        anchor = f'      "@id": {json.dumps(node_id)},\n'
        assert value.count(anchor) == 1, node_id
        lines = ''.join(f'      {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},\n' for k, v in props.items())
        value = value.replace(anchor, anchor + lines)
    return '<script type="application/ld+json">\n' + value.replace('<', '\\u003c') + '\n</script>'


def head(title, description, path, graph, kind='website', extra=None):
    canonical = BASE + path
    image = BASE + 'assets/ba-social.png'
    home = kind == 'website'                     # the reader opens on the homepage: it needs PDF.js and the newest styles
    cdn = '  <link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>\n' if home else ''
    style = 'scholar-light-5' if home else 'scholar-light-4'
    return f'''  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description, quote=True)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <meta name="author" content="Shiva Yadav">
  <meta name="theme-color" content="#f9f9f6">
  <meta name="color-scheme" content="light">
  <link rel="canonical" href="{esc(canonical, quote=True)}">
  <link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
  <meta property="og:type" content="{kind}">
  <meta property="og:locale" content="en_IN">
  <meta property="og:url" content="{esc(canonical, quote=True)}">
  <meta property="og:site_name" content="IITM Scholar Hub">
  <meta property="og:title" content="{esc(title, quote=True)}">
  <meta property="og:description" content="{esc(description, quote=True)}">
  <meta property="og:image" content="{esc(image, quote=True)}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="IITM BA Week Wise Questions — Business Analytics, Weeks 1–12">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(title, quote=True)}">
  <meta name="twitter:description" content="{esc(description, quote=True)}">
  <meta name="twitter:image" content="{esc(image, quote=True)}">
  <meta name="twitter:image:alt" content="IITM BA Week Wise Questions — Business Analytics, Weeks 1–12">
{cdn}  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="{FONTS}" media="print" onload="this.media='all'">
  <noscript><link rel="stylesheet" href="{FONTS}"></noscript>
  <link rel="stylesheet" href="styles.css?v={style}">
  {schema_script(graph, extra)}'''


def replace_block(document, name, value):
    pattern = rf'(<!-- SEO:{name}:START -->).*?(<!-- SEO:{name}:END -->)'
    updated, n = re.subn(pattern, lambda m: m[1] + '\n' + value + '\n        ' + m[2], document, flags=re.S)
    if n != 1:
        raise ValueError(f'Expected one {name} block, found {n}')
    return updated


def week_link(w):
    return f'<a href="week-{w["id"]}.html">Week {w["id"]}: {esc(w["topic"])}</a>'


items = []
for w in WEEKS:
    i = w['id']
    if not w['count'] or not (ROOT / 'output' / 'pdf' / f'Business_Analytics_week_{i}_QP.pdf').is_file():
        raise ValueError(f'Missing Week {i} question count or PDF')
    items.append({'@type': 'ListItem', 'position': i, 'name': f'IITM BA Week {i}: {w["topic"]}', 'url': BASE + f'week-{i}.html'})

home_title = 'IITM BA Week Wise Questions & PYQs | IITM Scholar Hub'
home_desc = 'Practice IITM Business Analytics (BA) with week wise questions and PYQ PDFs for Weeks 1–12. Includes answer keys for IIT Madras BS Data Science revision.'
home_graph = [
    {'@type': 'WebSite', '@id': BASE + '#website', 'url': BASE, 'name': 'IITM BA Week Wise Questions', 'alternateName': 'Business Analytics Question Portal', 'inLanguage': 'en'},
    {'@type': 'CollectionPage', '@id': BASE + '#collection', 'url': BASE, 'name': home_title, 'description': home_desc, 'isPartOf': {'@id': BASE + '#website'}, 'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(items), 'itemListElement': items}}
]

cards = []
for w in WEEKS:
    i = w['id']
    cards.append(f'''            <a class="week-card" data-week-id="{i}" href="week-{i}.html" aria-label="IITM BA Week {i} questions: {esc(w['topic'], quote=True)}">
              <span class="week-card-left"><span class="week-index">{i:02}</span><span class="week-label">Week-{i}</span></span>
              <span class="week-card-right"><span class="card-format-tag">PDF</span><span class="week-open-arrow" aria-hidden="true">→</span></span>
            </a>''')

home = (ROOT / 'index.html').read_text()
home_extra = {BASE + '#collection': {'significantLink': SUBJECT_LINKS, 'publisher': HUB}}
for name, value in [('HEAD', head(home_title, home_desc, '', home_graph, extra=home_extra)), ('CARDS', '\n'.join(cards))]:
    home = replace_block(home, name, value)
(ROOT / 'index.html').write_text(home)

for w in WEEKS:
    i = w['id']
    path = f'week-{i}.html'
    title = f'IITM BA Week {i} Questions | {w["topic"]}'
    desc = f'Practice IITM BA Week {i}: {w["topic"]}. Browse {w["count"]} numbered questions with answer keys, topic guidance and a downloadable Business Analytics PDF.'
    graph = [
        {'@type': 'LearningResource', '@id': BASE + path + '#resource', 'url': BASE + path, 'name': title, 'description': desc, 'inLanguage': 'en', 'learningResourceType': 'Question bank', 'educationalUse': 'Practice and revision', 'isAccessibleForFree': True, 'about': [{'@type': 'Thing', 'name': t} for t in w['topics']], 'author': {'@type': 'Person', 'name': 'Shiva Yadav'}, 'audience': {'@type': 'EducationalAudience', 'educationalRole': 'student'}, 'encoding': {'@type': 'MediaObject', 'contentUrl': BASE + f'output/pdf/Business_Analytics_week_{i}_QP.pdf', 'encodingFormat': 'application/pdf'}},
        {'@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': 1, 'name': 'IITM BA Week Wise Questions', 'item': BASE}, {'@type': 'ListItem', 'position': 2, 'name': f'Week {i}: {w["topic"]}', 'item': BASE + path}]}
    ]
    topics = ''.join(f'<li>{esc(t)}</li>' for t in w['topics'])
    guide = ''.join(f'<li>{esc(t)}</li>' for t in w['guide'])
    navigation = ' · '.join(week_link(v) for v in WEEKS)
    prev = f'<a href="week-{i-1}.html">← Week {i-1}</a>' if i > 1 else '<a href="index.html">← All weeks</a>'
    next_ = f'<a href="week-{i+1}.html">Week {i+1} →</a>' if i < 12 else '<a href="index.html">All weeks →</a>'
    document = f'''<!DOCTYPE html>
<html lang="en">
<head>
{head(title, desc, path, graph, 'article', {BASE + path + '#resource': {'publisher': HUB}})}
</head>
<body>
  <a class="skip-link" href="#week-content">Skip to week questions</a>
  <header class="top-header">
    <div class="brand-section"><a class="brand-badge" href="https://iitm-scholar-hub.pages.dev/" target="_blank" rel="noopener" title="Part of IITM Scholar Hub">IITM Scholar Hub</a><div class="brand-title">BA <span>Question Portal</span></div></div>
    <a class="btn-minimal" href="index.html">All Weeks</a>
  </header>
  <main id="week-content" class="week-page">
    <nav class="breadcrumbs" aria-label="Breadcrumb"><a href="index.html">IITM BA questions</a> / Week {i}</nav>
    <div class="gallery-header">
      <div class="gallery-eyebrow">Business Analytics · IIT Madras BS</div>
      <h1 class="gallery-title">IITM BA Week {i} Questions</h1>
      <p class="gallery-subtitle">{esc(w['topic'])}</p>
      <p class="resource-meta">{w['count']} questions · PDF with answer keys · Free to read and download</p>
    </div>
    <section class="study-section" aria-labelledby="question-heading">
      <h2 id="question-heading">Week {i} question PDF</h2>
      <p>{esc(w['summary'])}</p>
      <div class="resource-actions">
        <a class="btn-primary" href="index.html?week={i}">Read Week {i} questions</a>
        <a class="btn-minimal" href="{PDF.format(i=i)}" download>Download Week {i} PDF</a>
        <a class="btn-minimal" href="{PDF.format(i=i)}" target="_blank" rel="noopener">Open PDF in new tab</a>
      </div>
      <p>The complete question statements, options, numerical data and any supporting graphs or tables are in the PDF. Shared comprehension data is included with the relevant questions. Answer keys are included for checking your attempt; these are not full worked solutions.</p>
    </section>
    <section class="study-section" aria-labelledby="topics-heading">
      <h2 id="topics-heading">Topics covered in this collection</h2>
      <ul class="revision-list">{topics}</ul>
    </section>
    <section class="study-section" aria-labelledby="revision-heading">
      <h2 id="revision-heading">How to approach these questions</h2>
      <ul class="revision-list">{guide}</ul>
      <p>Attempt the questions using the assumptions and notation stated in each problem. For short-answer questions, round only at the final step to the requested precision. Check the provided key after solving and revisit the relevant concept when an answer differs.</p>
    </section>
    <nav class="week-pagination" aria-label="Adjacent weeks">{prev}<a href="index.html">All 12 weeks</a>{next_}</nav>
    <nav class="study-section" aria-label="All week topic guides"><h2>More BA week wise questions</h2><p>{navigation}</p></nav>
    <footer class="gallery-footer">
      <p class="footer-disclaimer-text">Curated by <a href="https://shiva-yadav-ds.vercel.app/" rel="noopener">Shiva (25f1000035)</a>. Unofficial student-created resource for study and revision. Not affiliated with IIT Madras.</p>
    </footer>
  </main>
</body>
</html>
'''
    (ROOT / path).write_text(document)

entries = [('', '1.0')] + [(f'week-{w["id"]}.html', '0.8') for w in WEEKS]
sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
for path, priority in entries:
    sitemap += ['  <url>', f'    <loc>{esc(BASE + path)}</loc>', f'    <lastmod>{args.lastmod}</lastmod>', '    <changefreq>monthly</changefreq>', f'    <priority>{priority}</priority>', '  </url>']
(ROOT / 'sitemap.xml').write_text('\n'.join(sitemap + ['</urlset>']) + '\n')
(ROOT / 'robots.txt').write_text(f'# Crawlers read robots.txt at the host root; for GitHub project Pages,\n# also submit this sitemap directly in Google Search Console.\nUser-agent: *\nAllow: /\n\nSitemap: {BASE}sitemap.xml\n')
print(f'Generated homepage metadata, 12 week pages and {len(entries)} sitemap entries for {BASE}')
