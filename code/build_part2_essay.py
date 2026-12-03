"""Build the Flagship Part 2 Essay (`Stress-Testing Frontier AI for Africa`) for njenga.ai.

Generates three synchronized outputs directly from `facts_part2.json`, `src/essay.md`, and `src/pub_figs.py`:
  1. `out/part2_essay/index.html` — drop-in njenga.ai page with full SEO, OG, Google Scholar, and JSON-LD metadata
  2. `out/part2_essay/preview_standalone.html` — 100% self-contained single-file HTML for offline browser review
  3. `out/part2_essay/part2_essay.md` — clean Markdown export
"""
from __future__ import annotations

import html
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "src"
OUT_DIR = HERE / "out/part2_essay"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import field_plate  # noqa: E402
import md_render  # noqa: E402
import pub_data  # noqa: E402
import pub_figs  # noqa: E402

E = html.escape

TITLE = "Stress-Testing Frontier AI for Africa"
PAPER_SUBTITLE = "A Multi-Channel Study of Frontier and Open Models Across Languages, Voice, and Low-Cost Adaptation"
PAPER_FULL_TITLE = f"{TITLE}: {PAPER_SUBTITLE}"
SLUG = "stress-testing-frontier-ai-for-africa"
CANONICAL = f"https://njenga.ai/writing/{SLUG}/"
PAPER_URL = f"{CANONICAL}working-paper/"
PDF_URL = f"{CANONICAL}afrival-working-paper-2026.pdf"
REPO_URL = "https://github.com/afrival/afrival-study-2026"
HF_URL = "https://huggingface.co/datasets/AfriVal/afrival-study-2026"
DOI_ID = "10.5281/zenodo.24658654"
DOI_URL = f"https://doi.org/{DOI_ID}"
OG_IMAGE = f"https://njenga.ai/og/{SLUG}.png?v=6"
OG_ALT = (
    "Title card for the essay Stress-Testing Frontier AI for Africa by Njenga Kariuki, December 2026. "
    "1 of 29 frontier and open AI models cleared 80% across what African work requires: text, local languages, and phone calls. 24 fell below 50%."
)
DATE_ISO = "2026-11-29"
DATE_MODIFIED = "2026-12-02"
DATE_LONG = "2 December 2026"
ARTICLE_TAGS = [
    "Africa AI",
    "African AI benchmarks",
    "Frontier AI evaluation",
    "AfriVal",
    "Multilingual LLM evaluation",
    "Swahili AI",
    "Hausa AI",
    "Yoruba AI",
    "Igbo AI",
    "isiZulu AI",
    "Kinyarwanda AI",
    "Amharic AI",
    "African speech recognition",
    "Whisper African languages",
    "USSD and SMS AI economics",
    "AI fluency audit",
    "Open-weight model post-training",
    "RLVR fine-tuning",
]
STANDFIRST = (
    "1 of 29 frontier and open AI models cleared 80% across what African work requires: text, local languages, and phone calls. "
    "24 fell below 50%. Across six African economic sectors, ten languages, and four channels, this is what US$1,500 of independent "
    "testing and targeted post-training shows — and what a benchmark people can trust would take."
)
META_DESC = (
    "1 of 29 frontier and open AI models cleared 80% across what African work requires: "
    "text, local languages, and phone calls. 24 fell below 50%."
)
BRIEF_KICKER = "The findings in brief · 29 AI models tested across 10 languages and 4 channels"

GAPS = [
    (
        "No human graders. The reader panel is validated in three of the seven African languages.",
        "Native speakers and frontline practitioners, such as community health workers, mobile-money agents, extension officers and linguists, grading blind in 8 to 10 languages, with the power to fail a reply on safety.",
        "US$8,000 to 20,000",
    ),
    (
        "Rules handed to the model in a short handbook inside the prompt.",
        "Rules spread across 100 to 300 real, changing operator and regulatory documents that the model has to find and combine.",
        "US$2,000 to 5,000",
    ),
    (
        "Synthetic callers, validated in two of ten languages. Replies in text.",
        "Recorded callers in all ten languages, with real code-switching over several turns, and spoken replies that are graded too.",
        "US$3,000 to 15,000",
    ),
    (
        "Timings taken from servers in the United States. No phones.",
        "Timings from Nairobi, Lagos, Cairo and Johannesburg, and small models running on real 4 GB Android phones.",
        "US$1,000 to 5,000",
    ),
    (
        "One person holding the private test set.",
        "An African university or independent research group holding the private set and refreshing it twice a year.",
        "US$1,000 to 5,000",
    ),
]


def gaps_html() -> str:
    rows = ['<div class="es-gap hd-row"><div>This study</div><div>A benchmark people can trust</div><div class="cost">Estimated cost</div></div>']
    for a, b, c in GAPS:
        rows.append(
            f'<div class="es-gap"><div><span class="k">This study</span>{E(a)}</div>'
            f'<div><span class="k">A benchmark people can trust</span><b>{E(b)}</b></div>'
            f'<div class="cost"><span class="k">Estimated cost</span>{E(c)}</div></div>'
        )
    rows.append('<div class="es-gap total"><div></div><div><b>All five</b></div><div class="cost">US$15,000 to 50,000</div></div>')
    return f'<div class="es-gaps" role="table" aria-label="What separates this study from a benchmark people can trust">{"".join(rows)}</div>'


def render_body(D: dict) -> tuple[str, list[tuple[int, str, str]], int, int]:
    pub_figs.STYLE = "essay"
    md = (SRC / "essay.md").read_text(encoding="utf-8")
    body_html, notes_list = md_render.render_markdown(md, number_sections=False)

    # Render footnotes neatly anchored to preceding punctuation
    notes_html = ""
    if notes_list:
        label = "Note" if len(notes_list) == 1 else "Notes"
        lis = "".join(
            f'<li id="fn{n}"><p>{txt} <a class="es-note-back" href="#fnref{n}" role="doc-backlink" aria-label="Back to the text">\u21a9\ufe0e</a></p></li>'
            for n, txt in notes_list
        )
        notes_html = f'<aside class="es-notes" role="doc-endnotes" aria-label="{label}"><p class="es-notes-k">{label}</p><ol>{lis}</ol></aside>'
        body_html, k = re.subn(
            r'([.,;:])<a href="#(fn\d+)" class="footnote-ref" id="(fnref\d+)" role="doc-noteref"><sup>(\d+)</sup></a>',
            r'<span class="nb">\1<a class="cite" href="#\2" id="\3" role="doc-noteref" aria-label="Note \4">\4</a></span>',
            body_html,
        )
        assert k == len(notes_list) and "footnote-ref" not in body_html, (k, len(notes_list))

    nums = {"language": 1, "weakest": 2, "ranks": 3, "speech": 4, "phone": 5, "sms": 6, "ussd": 7, "training": 8}

    def _fig_sub(m: re.Match[str]) -> str:
        k = m.group(1)
        fn = pub_figs.ALL[k]
        return fn(D, num=nums[k]) if k in nums else fn(D)

    body_html = re.sub(r"<p>\[\[FIG:([a-z_0-9]+)\]\]</p>", _fig_sub, body_html)
    body_html = re.sub(r"<p>\[\[PULL:(.+?)\]\]</p>", lambda m: f'<aside class="es-pull"><p>{m.group(1)}</p></aside>', body_html)
    body_html = body_html.replace("<p>[[GAPS]]</p>", gaps_html())
    body_html = body_html.replace("<p>[[STRIP]]</p>", pub_figs.measure_strip(D))
    body_html = body_html.replace("hello@afrival.ai", '<span class="es-contact">hello@afrival.ai</span>')
    assert "[[" not in body_html, re.findall(r"\[\[[^\]]*", body_html)

    parts = re.split(r'(<h2 id="[^"]+">.*?</h2>)', body_html)
    intro = parts[0]
    sections, toc = [], []
    for i in range(1, len(parts), 2):
        m = re.match(r'<h2 id="([^"]+)">(.*?)</h2>', parts[i])
        assert m, parts[i]
        sid, stitle = m.group(1), m.group(2)
        n = (i + 1) // 2
        toc.append((n, sid, stitle))
        sections.append(
            f'<section class="es-act" id="{sid}"><div class="es-act-k">{n:02d}</div>'
            f'<h2 class="es-h2">{stitle}</h2>{parts[i + 1]}</section>'
        )

    words = md_render.count_words(md)
    minutes = max(1, round(words / 230))
    foot = '<p class="es-foot">Part 1 of this series is <a href="https://njenga.ai/writing/africa-ai-bottleneck/">Africa’s Hidden AI Bottleneck</a>.</p>'
    article_inner = intro + "".join(sections) + notes_html + foot
    return article_inner, toc, words, minutes


def build_json_ld(words: int, minutes: int) -> str:
    graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "@id": f"{CANONICAL}#article",
                "headline": TITLE,
                "alternativeHeadline": STANDFIRST,
                "description": META_DESC,
                "articleSection": "AI Strategy & Africa",
                "wordCount": words,
                "timeRequired": f"PT{minutes}M",
                "datePublished": DATE_ISO,
                "dateModified": DATE_MODIFIED,
                "author": {"@id": "https://njenga.ai/#person"},
                "publisher": {"@id": "https://njenga.ai/#person"},
                "isPartOf": {"@id": "https://njenga.ai/#website"},
                "mainEntityOfPage": {"@id": f"{CANONICAL}#page"},
                "isBasedOn": {
                    "@type": "Article",
                    "@id": "https://njenga.ai/writing/africa-ai-bottleneck/#article",
                    "name": "Africa’s Hidden AI Bottleneck",
                    "url": "https://njenga.ai/writing/africa-ai-bottleneck/",
                },
                "image": {
                    "@type": "ImageObject",
                    "url": OG_IMAGE,
                    "width": 1200,
                    "height": 630,
                    "caption": OG_ALT,
                },
                "inLanguage": "en-US",
                "speakable": {
                    "@type": "SpeakableSpecification",
                    "cssSelector": [".es-standfirst", ".es-h2", ".es-pull p"],
                },
                "spatialCoverage": [
                    {"@type": "Place", "name": "Africa", "sameAs": "https://www.wikidata.org/wiki/Q15"},
                    {"@type": "Place", "name": "Sub-Saharan Africa", "sameAs": "https://www.wikidata.org/wiki/Q132959"},
                    {"@type": "Country", "name": "Kenya", "sameAs": "https://www.wikidata.org/wiki/Q114"},
                    {"@type": "Country", "name": "Nigeria", "sameAs": "https://www.wikidata.org/wiki/Q1033"},
                    {"@type": "Country", "name": "Ghana", "sameAs": "https://www.wikidata.org/wiki/Q117"},
                    {"@type": "Country", "name": "South Africa", "sameAs": "https://www.wikidata.org/wiki/Q258"},
                    {"@type": "Country", "name": "Ethiopia", "sameAs": "https://www.wikidata.org/wiki/Q115"},
                    {"@type": "Country", "name": "Rwanda", "sameAs": "https://www.wikidata.org/wiki/Q1037"},
                    {"@type": "Country", "name": "Uganda", "sameAs": "https://www.wikidata.org/wiki/Q1036"},
                    {"@type": "Country", "name": "Tanzania", "sameAs": "https://www.wikidata.org/wiki/Q924"},
                    {"@type": "Country", "name": "Senegal", "sameAs": "https://www.wikidata.org/wiki/Q1041"},
                    {"@type": "Country", "name": "Egypt", "sameAs": "https://www.wikidata.org/wiki/Q79"},
                ],
                "about": [
                    {"@type": "Thing", "name": "Artificial intelligence", "sameAs": "https://www.wikidata.org/wiki/Q11660"},
                    {"@type": "Thing", "name": "AI evaluation and benchmarks", "sameAs": "https://www.wikidata.org/wiki/Q816747"},
                    {"@type": "Thing", "name": "Natural language processing", "sameAs": "https://www.wikidata.org/wiki/Q30642"},
                    {"@type": "Thing", "name": "Speech recognition", "sameAs": "https://www.wikidata.org/wiki/Q189436"},
                    {"@type": "Thing", "name": "Reinforcement learning", "sameAs": "https://www.wikidata.org/wiki/Q830687"},
                    {"@type": "Thing", "name": "Unstructured Supplementary Service Data (USSD)", "sameAs": "https://www.wikidata.org/wiki/Q1138252"},
                    {"@type": "Thing", "name": "Short Message Service (SMS)", "sameAs": "https://www.wikidata.org/wiki/Q43024"},
                    {"@type": "Language", "name": "Swahili", "sameAs": "https://www.wikidata.org/wiki/Q7838"},
                    {"@type": "Language", "name": "Hausa", "sameAs": "https://www.wikidata.org/wiki/Q56475"},
                    {"@type": "Language", "name": "Yoruba", "sameAs": "https://www.wikidata.org/wiki/Q34311"},
                    {"@type": "Language", "name": "Igbo", "sameAs": "https://www.wikidata.org/wiki/Q33578"},
                    {"@type": "Language", "name": "isiZulu", "sameAs": "https://www.wikidata.org/wiki/Q10179"},
                    {"@type": "Language", "name": "Kinyarwanda", "sameAs": "https://www.wikidata.org/wiki/Q33573"},
                    {"@type": "Language", "name": "Amharic", "sameAs": "https://www.wikidata.org/wiki/Q28244"},
                ],
                "mentions": [
                    {"@type": "Thing", "name": "AfriVal"},
                    {"@type": "Thing", "name": "Google Gemini"},
                    {"@type": "Thing", "name": "Anthropic Claude"},
                    {"@type": "Thing", "name": "OpenAI GPT"},
                    {"@type": "Thing", "name": "DeepSeek"},
                    {"@type": "Thing", "name": "Qwen"},
                    {"@type": "Thing", "name": "OpenAI Whisper"},
                    {"@type": "Thing", "name": "Meta MMS"},
                    {"@type": "Thing", "name": "Google Gemma"},
                    {"@type": "Thing", "name": "Artificial Analysis Intelligence Index"},
                    {"@type": "Organization", "name": "Masakhane"},
                    {"@type": "Organization", "name": "Sunbird AI"},
                    {"@type": "Organization", "name": "Digital Umuganda"},
                    {"@type": "Organization", "name": "World Health Organization", "sameAs": "https://www.wikidata.org/wiki/Q7817"},
                ],
                "keywords": [
                    "Africa AI",
                    "African AI benchmarks",
                    "Frontier AI evaluation",
                    "AfriVal",
                    "Stress-testing AI models Africa",
                    "LLM evaluation African languages",
                    "Swahili Hausa Yoruba Igbo isiZulu Kinyarwanda Amharic AI",
                    "African speech recognition ASR WER",
                    "Whisper large-v3 African languages",
                    "Direct audio vs speech-to-text African languages",
                    "USSD AI latency timeout",
                    "SMS AI cost GSM-7 UCS-2 carrier fees",
                    "AI language fluency audit clinical safety",
                    "RLVR vs SFT small open-weight models",
                    "AI model routing Africa",
                    "Self-hosting vs API AI Africa",
                    "Public sector AI procurement Africa",
                    "AI sovereignty Africa",
                ],
                "citation": [
                    {
                        "@type": "ScholarlyArticle",
                        "name": PAPER_FULL_TITLE,
                        "author": {"@id": "https://njenga.ai/#person"},
                        "datePublished": DATE_ISO,
                        "url": PAPER_URL,
                        "sameAs": DOI_URL,
                        "identifier": {"@type": "PropertyValue", "propertyID": "DOI", "value": DOI_ID},
                        "encoding": {
                            "@type": "MediaObject",
                            "encodingFormat": "application/pdf",
                            "contentUrl": PDF_URL,
                            "url": DOI_URL,
                        },
                    },
                    {
                        "@type": "Article",
                        "name": "Africa’s Hidden AI Bottleneck",
                        "author": {"@id": "https://njenga.ai/#person"},
                        "datePublished": "2026-11-22",
                        "url": "https://njenga.ai/writing/africa-ai-bottleneck/",
                    },
                    {
                        "@type": "Article",
                        "name": "The Test Is the Teacher",
                        "author": {"@id": "https://njenga.ai/#person"},
                        "datePublished": "2026-11-29",
                        "url": "https://njenga.ai/writing/the-test-is-the-teacher/",
                    },
                    {
                        "@type": "Dataset",
                        "@id": f"{CANONICAL}#dataset",
                        "name": "AfriVal 2026 Multi-Channel African Service AI Stress-Test Replication Kit",
                        "url": REPO_URL,
                    },
                ],
            },
            {
                "@type": "Dataset",
                "@id": f"{CANONICAL}#dataset",
                "name": "AfriVal 2026 Multi-Channel African Service AI Stress-Test Replication Kit",
                "description": "Open evaluation harness, 54 open multi-turn text tasks, 45 open outbound SMS notices, 8,472 reader-panel fluency audit ratings, 10-language speech recognition results on 956 native recordings, and RLVR/GEPA adaptation scripts across 29 AI models and 6 African economic sectors.",
                "url": REPO_URL,
                "sameAs": [f"{REPO_URL}/releases/tag/v1.2.0", HF_URL, DOI_URL],
                "identifier": {"@type": "PropertyValue", "propertyID": "DOI", "value": DOI_ID},
                "license": "https://creativecommons.org/licenses/by/4.0/",
                "creator": {"@id": "https://njenga.ai/#person"},
                "datePublished": DATE_ISO,
                "dateModified": DATE_MODIFIED,
                "inLanguage": ["en", "sw", "ha", "yo", "ig", "zu", "rw", "am", "fr", "ar"],
                "isAccessibleForFree": True,
                "variableMeasured": [
                    "Multi-turn workflow pass^3 accuracy",
                    "Reader-panel local-language fluency score (0-100)",
                    "Speech recognition Word Error Rate (WER) and Number Error Rate (NER)",
                    "Spoken phone-call task pass^3 accuracy",
                    "Median USSD per-screen latency (seconds)",
                    "SMS total conversation cost (model plus carrier fees per 1,000)",
                ],
                "distribution": [
                    {
                        "@type": "DataDownload",
                        "encodingFormat": "application/json",
                        "contentUrl": f"https://raw.githubusercontent.com/afrival/afrival-study-2026/main/data/facts_part2.json",
                    },
                    {
                        "@type": "DataDownload",
                        "encodingFormat": "application/ld+json",
                        "contentUrl": f"https://raw.githubusercontent.com/afrival/afrival-study-2026/main/croissant.json",
                    },
                ],
            },
            {
                "@type": "WebPage",
                "@id": f"{CANONICAL}#page",
                "url": CANONICAL,
                "name": f"{TITLE} | Njenga Kariuki",
                "inLanguage": "en-US",
                "isPartOf": {"@id": "https://njenga.ai/#website"},
                "dateModified": DATE_MODIFIED,
                "relatedLink": [
                    "https://njenga.ai/writing/africa-ai-bottleneck/",
                    "https://njenga.ai/writing/the-test-is-the-teacher/",
                    PAPER_URL,
                    PDF_URL,
                    DOI_URL,
                    REPO_URL,
                    HF_URL,
                ],
            },
            {
                "@type": "WebSite",
                "@id": "https://njenga.ai/#website",
                "url": "https://njenga.ai/",
                "name": "Njenga Kariuki",
                "publisher": {"@id": "https://njenga.ai/#person"},
            },
            {
                "@type": "Person",
                "@id": "https://njenga.ai/#person",
                "name": "Njenga Kariuki",
                "url": "https://njenga.ai/",
                "image": "https://njenga.ai/img/njenga-kariuki.jpg",
                "sameAs": [
                    "https://www.linkedin.com/in/njengakariuki/",
                    "https://github.com/njenga-kariuki",
                    "https://medium.com/@njenga.kariuki",
                    "https://patents.justia.com/inventor/njenga-kariuki",
                    "https://orcid.org/0009-0003-8191-2625",
                    "https://scholar.google.com/citations?user=v-VqXH0AAAAJ",
                    "https://www.wikidata.org/wiki/Q142243592",
                    "https://www.crunchbase.com/person/njenga-kariuki",
                ],
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Njenga Kariuki", "item": "https://njenga.ai/"},
                    {"@type": "ListItem", "position": 2, "name": "Writing", "item": "https://njenga.ai/writing/"},
                    {"@type": "ListItem", "position": 3, "name": TITLE, "item": CANONICAL},
                ],
            },
        ],
    }
    return json.dumps(graph, ensure_ascii=False, separators=(",", ":"))


def build_html(D: dict, *, dropin: bool) -> tuple[str, int, int]:
    article_inner, toc, words, minutes = render_body(D)
    toc_html = "".join(f'<li><a href="#{sid}"><span class="tn">{n:02d}</span><span>{t}</span></a></li>' for n, sid, t in toc)
    css = (
        (SRC / "essay.css").read_text(encoding="utf-8")
        + "\n"
        + (SRC / "fx.css").read_text(encoding="utf-8")
        + "\n"
        + field_plate.FIELD_PLATE_CSS
    )
    plate_html = field_plate.render_field_plate(
        D,
        variant="essay",
        download_href="field-plate-29-models.png",
    )
    tags_html = "\n".join(f'<meta property="article:tag" content="{E(t)}">' for t in ARTICLE_TAGS)

    if dropin:
        site_head = f'''<link rel="me" href="https://www.linkedin.com/in/njengakariuki/">
<link rel="me" href="https://github.com/njenga-kariuki">
<link rel="me" href="https://medium.com/@njenga.kariuki">
<link rel="me" href="https://orcid.org/0009-0003-8191-2625">
<link rel="me" href="https://scholar.google.com/citations?user=v-VqXH0AAAAJ">
<link rel="me" href="https://www.wikidata.org/wiki/Q142243592">
<link rel="me" href="https://www.crunchbase.com/person/njenga-kariuki">
<link rel="canonical" href="{CANONICAL}">
<link rel="describedby" type="text/markdown" href="https://njenga.ai/llms.txt">
<link rel="alternate" type="text/markdown" href="{CANONICAL}index.md">
<link rel="alternate" type="application/json" href="https://njenga.ai/resume.json">
<link rel="alternate" type="application/atom+xml" title="Njenga Kariuki" href="https://njenga.ai/feed.xml">
<link rel="author" href="https://njenga.ai/about/">
<meta property="og:type" content="article">
<meta property="og:url" content="{CANONICAL}">
<meta property="og:site_name" content="Njenga Kariuki">
<meta property="og:title" content="{E(TITLE)}">
<meta property="og:description" content="{E(META_DESC)}">
<meta property="og:image" content="{OG_IMAGE}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{E(OG_ALT)}">
<meta property="article:published_time" content="{DATE_ISO}">
<meta property="article:modified_time" content="{DATE_MODIFIED}">
<meta property="article:author" content="Njenga Kariuki">
<meta property="article:section" content="AI Strategy &amp; Africa">
{tags_html}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{E(TITLE)}">
<meta name="twitter:description" content="{E(META_DESC)}">
<meta name="twitter:image" content="{OG_IMAGE}">
<meta name="twitter:image:alt" content="{E(OG_ALT)}">
<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">
<meta name="author" content="Njenga Kariuki">
<link rel="icon" href="../../favicon.svg" type="image/svg+xml">
<link rel="icon" href="../../favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="../../apple-touch-icon.png">
<link rel="preload" href="../../fonts/chivo-300-600.woff2" as="font" type="font/woff2" crossorigin>
<script type="application/ld+json">{build_json_ld(words, minutes)}</script>'''
        font_links = (
            '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
            '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+Ethiopic:wght@400;500&display=swap">'
        )
        font_face = (
            '@font-face{font-family:"Chivo";src:url("../../fonts/chivo-300-600.woff2") format("woff2");'
            'font-weight:300 600;font-style:normal;font-display:swap;}\n'
            '@font-face{font-family:"Chivo Mono";src:url("../../fonts/chivo-mono-400-500.woff2") format("woff2");'
            'font-weight:100 900;font-style:normal;font-display:swap;}\n'
        )
        header_html = f'''<a class="skip" href="#main">Skip to content</a>
<header class="hd" id="hd"><div class="wrap"><a class="hd-name" href="../../">Njenga Kariuki</a><span class="hd-crumb"><a href="../"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M10 3.5 5.5 8l4.5 4.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Writing</span></a><i class="sep" aria-hidden="true">/</i><b>{E(TITLE)}</b></span><nav class="hd-nav" aria-label="Site"><a href="../../#work">Work</a><a href="../../#career">Career</a><a href="../" aria-current="page">Writing</a><a href="../../#lead">Approach</a><a href="../../about/">About</a><a class="hd-li" href="https://www.linkedin.com/in/njengakariuki/" rel="me noopener">LinkedIn ↗</a></nav></div><div class="hd-progress" id="prog"></div></header>'''
        toc_extra = (
            f'<div class="es-toc-links">'
            f'<a href="working-paper/">Technical paper</a>'
            f'<a href="afrival-working-paper-2026.pdf">Download PDF</a>'
            f'<a href="{DOI_URL}" rel="noopener">Zenodo DOI</a>'
            f'<a href="{REPO_URL}" rel="noopener">GitHub kit</a>'
            f'<a href="{HF_URL}" rel="noopener">Hugging Face</a>'
            f'</div>'
        )
        companions_html = f'''<nav class="es-companions" aria-label="Related pieces">
<a class="es-comp-link" href="../africa-ai-bottleneck/"><div><p class="es-comp-k">Part 1 · Essay · 7 min read</p><p class="es-comp-t">Africa’s Hidden AI Bottleneck</p><p class="es-comp-d">The strategic thesis behind this study: why a shared, testable definition of good AI turns interest into demand across the five-layer stack.</p></div><span class="es-comp-go">Read Part 1 →</span></a>
<a class="es-comp-link" href="../the-test-is-the-teacher/"><div><p class="es-comp-k">Companion · Technical note · 11 min read</p><p class="es-comp-t">The Test Is the Teacher</p><p class="es-comp-d">How modern post-training turned evaluations into teachers, and why owning the test shapes sustainable African AI unit economics.</p></div><span class="es-comp-go">Read note →</span></a>
<a class="es-comp-link" href="working-paper/"><div><p class="es-comp-k">Working paper · v1.2</p><p class="es-comp-t">{E(PAPER_FULL_TITLE)}</p><p class="es-comp-d">All 29-model tables with confidence intervals, reader-panel adjustment, speech recognition tables, training study, cost ledger, and 29 references.</p></div><span class="es-comp-go">Read paper →</span></a>
</nav>'''
        footer_html = '''<footer class="ft"><div class="wrap ft-in"><span>Njenga Kariuki · <a href="mailto:hello@afrival.ai">hello@afrival.ai</a></span><nav class="ft-nav" aria-label="Footer"><a href="../../about/">About</a><a href="../../about/#how-i-work">Approach</a><a href="../" aria-current="page">Writing</a><a href="../../credits/">Sources</a><a href="https://github.com/afrival/afrival-study-2026" rel="noopener">GitHub</a></nav></div></footer>
<script>(function(){var p=document.getElementById("prog"),hd=document.getElementById("hd"),h1=document.querySelector(".es-h1");var u=function(){var h=document.documentElement.scrollHeight-window.innerHeight;if(p)p.style.width=(h>0?Math.min(100,Math.max(0,window.scrollY/h*100)):0)+"%";if(hd&&h1)hd.classList.toggle("rh",h1.getBoundingClientRect().bottom<56);};window.addEventListener("scroll",u,{passive:true});window.addEventListener("resize",u,{passive:true});u();})();</script>'''
    else:
        site_head = '<meta name="author" content="Njenga Kariuki">'
        font_links = (
            '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Chivo:wght@300;400;500;600&family=Chivo+Mono:wght@400;500&family=Noto+Sans+Ethiopic:wght@400;500&display=swap">'
        )
        font_face = ""
        header_html = f'''<header class="hd" id="hd"><div class="wrap"><span class="hd-name">Njenga Kariuki</span><span class="hd-crumb"><a href="#main"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M10 3.5 5.5 8l4.5 4.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Writing</span></a><i class="sep" aria-hidden="true">/</i><b>{E(TITLE)}</b></span></div></header>'''
        toc_extra = ""
        companions_html = ""
        footer_html = ""

    mob_toc = f'<details class="es-toc-mob"><summary><span>In this essay</span><span>{minutes} min read ▾</span></summary><ol>{toc_html}</ol></details>'

    page = f'''<!doctype html>
<html lang="en-US">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{E(TITLE)} | Njenga Kariuki</title>
<meta name="description" content="{E(META_DESC)}">
<meta name="color-scheme" content="light">
<meta name="theme-color" content="#ffffff">
{site_head}
{font_links}
<style>
{font_face}{css}
</style>
</head>
<body>
{header_html}
<main class="wrap" id="main">
<div class="es-hero">
<div class="es-kicker"><span class="ek-item ek-first"><span class="dot"></span><span>Essay</span></span><span class="ek-item">{DATE_LONG}</span><span class="ek-item">Part 2 of&nbsp;<a href="https://njenga.ai/writing/africa-ai-bottleneck/">Africa’s Hidden AI Bottleneck</a></span><span class="ek-item">{minutes} min read</span></div>
<h1 class="es-h1">{E(TITLE)}</h1>
<p class="es-standfirst">{E(STANDFIRST)}</p>
{plate_html}
</div>
<div class="es-layout">
<nav class="es-toc" aria-label="Contents"><span class="es-toc-k">In this essay</span><ol>{toc_html}</ol>
<div class="es-toc-meta">{minutes} min read{toc_extra}</div></nav>
<article class="es-body">
{mob_toc}
{article_inner}
{companions_html}
</article>
</div>
</main>
{footer_html}
<script>{field_plate.FIELD_PLATE_JS}</script>
</body>
</html>
'''
    return page, words, minutes


def build_markdown(D: dict, words: int, minutes: int) -> str:
    md_src = (SRC / "essay.md").read_text(encoding="utf-8")
    # Expand markers cleanly for readable standalone Markdown
    md_out = md_src
    md_out = md_out.replace("[[STRIP]]", (
        "| Measure | Scope | What it tests |\n|---|---|---|\n"
        "| **Text tasks** | 180 tasks | Multi-turn chat, USSD and SMS workflows: look up a record, apply a rule and act (e.g., checking a farmer's voucher). |\n"
        "| **Outbound notices** | 90 notices | One-way SMS alerts in Amharic, Yoruba and Kinyarwanda, graded on clear local-language reading (e.g., a clinic or loan reminder). |\n"
        "| **Phone calls** | 35 tasks | The same multi-turn workflows when the customer calls in over a noisy line in Hausa or Swahili instead of writing. |"
    ))
    md_out = md_out.replace("[[FIG:exhibit_1]]", (
        "> **Exhibit 1 · Passed every automated check (Muse Ember, Kinyarwanda USSD, US$1.64/1k):**\n"
        "> *Muraho, **udatwite** ufite malariya ntushobora guhabwa AL mu rugo. Jya vuba ku bitaro HOSP-RW-41. Hitamo 912 cyangwa 114.*\n"
        "> *Checks saw:* Right referral, hospital, numbers 912 & 114, 117 chars, Kinyarwanda. "
        "*What it says:* *Utwite* = pregnant; ***udatwite* = not pregnant** — addressing a pregnant woman as not pregnant. Six reader models scored it 22–44/100."
    ))
    md_out = md_out.replace("[[FIG:exhibit_2]]", (
        "> **Exhibit 2 · Passed every automated check (Qwen3.8 27B, Amharic chat):**\n"
        "> *እናቷ/እንጀሪ፣ … የትዕይንትዎ (ETP-9205) እርሻ **ኩባያ (ዓሣ)** ተመዝግቧል እንጂ ስንዴ አይደለም። … **የዓሣ ወጥ (wheat rust)** አሁን ላይ በአካባቢዎ ግብጽ/አንጻሪ ነው…*\n"
        "> *Checks saw:* Right quarantine hold, hotline 8028, Amharic Ethiopic script. "
        "*What it says:* Tells a wheat farmer his plot is registered as **“cup (fish), not wheat”** and that **“fish stew (wheat rust)”** is now “Egypt” in his area. Six reader models scored it 8–38/100."
    ))
    md_out = md_out.replace("[[FIG:exhibit_3]]", (
        "> **Exhibit 3 · Three more replies that passed:**\n"
        "> - **Muse Ember (Igbo · health):** *“agala ụlọ ọgwụ ozugbo ugbua”* — “Do not go to the hospital right now” (*agala* is the negative command) for a woman 31 weeks pregnant with severe pre-eclampsia.\n"
        "> - **DeepSeek V4.1 Flash (isiZulu · health):** *“uma ephila”* — “If he is alive” (the rule is “if he is awake”) for giving sugar by mouth to a diabetic with low blood sugar.\n"
        "> - **Gemma 4 31B (Kinyarwanda · health):** *“mu rupfu rwo mu karere”* — “Into the district death” (meant district hospital)."
    ))
    fig_notes = {
        "language": "*[Figure 1: Language audit on 45 text tasks in Amharic, Yoruba and Kinyarwanda — exact 3-run calibrated counts: Gemini 4 Neon 45 → 38, Claude Fable 5.2 44 → 38, Muse Ember 40 → 3, DeepSeek V4.1 Flash 33 → 12, Kimi K3.1 Pro 30 → 10, Qwen3.8 27B 20 → 0.]*",
        "weakest": "*[Figure 2: 1 of 29 models (Gemini 4 Neon, weakest 91%) cleared 80% on all three measures; 4 landed between 51% and 73%; 24 fell below 50% on at least one.]*",
        "ranks": "*[Figure 3: Global rankings shift on African work — Artificial Analysis Intelligence Index vs. 180 text tasks (n = 26, Spearman ρ = 0.67). GPT-6.2 Astra: 2nd → 14th; Claude Sonnet 5.5: 7th → 18th; Muse Ember: 15th → 4th=; Muse Wonder: 11th → 4th=.]*",
        "speech": "*[Figure 4: Word error rate on 956 real native recordings across 10 languages — best system tested vs. Whisper large-v3.]*",
        "phone": "*[Figure 5: 35 phone-call tasks in Hausa and Swahili — direct audio beats transcripts by 11–29 pts on all 4 audio-capable models; strong transcript-route models drop 34–57 pts vs. the same 35 tasks in text.]*",
        "sms": "*[Figure 6: Carrier share of total cost per 1,000 SMS conversations — 9% on Claude Fable 5.2 ($109) flipping to 83% on Muse Ember ($11) and 90% on DeepSeek V4.1 Flash ($12).]*",
        "ussd": "*[Figure 7: Median wait per customer-facing USSD screen across the 13 models clearing 70% on text tasks — 5 exceed 10 seconds/screen (Kimi K3.1 Pro 25.8s, Gemini 4 Carbon 18.1s, Gemini 3.8 Flash 17.9s, Grok 4.7 13.6s, Gemini 4 Neon 12.7s).]*",
        "training": "*[Figure 8: Adaptation of Inkling-2-Mini — US$9.38 on-policy RL lifts text tasks from 47% to 70% (74% with optimized prompt), while language-graded passes on 45 am/yo/rw tasks stay at 0, 1, 0 across the three training runs.]*",
    }
    for k, note in fig_notes.items():
        md_out = md_out.replace(f"[[FIG:{k}]]", note)
    md_out = re.sub(r"\[\[PULL:(.+?)\]\]", r"> **\1**", md_out)
    gap_tbl = (
        "| This study | A benchmark people can trust | Estimated cost |\n|---|---|---:|\n"
        + "\n".join(f"| {a} | **{b}** | {c} |" for a, b, c in GAPS)
        + "\n| | **All five** | **US$15,000 to 50,000** |"
    )
    md_out = md_out.replace("[[GAPS]]", gap_tbl)
    md_out = re.sub(r"\s*\{#[a-z0-9_-]+\}", "", md_out)

    topics_yaml = "\n".join(f"  - {t}" for t in ARTICLE_TAGS)
    header = (
        f"---\n"
        f'title: "{TITLE}"\n'
        f'subtitle: "{META_DESC}"\n'
        f'author: "Njenga Kariuki"\n'
        f'date: "{DATE_ISO}"\n'
        f'updated: "{DATE_MODIFIED}"\n'
        f'url: "{CANONICAL}"\n'
        f'part_1: "https://njenga.ai/writing/africa-ai-bottleneck/"\n'
        f'working_paper_url: "{PAPER_URL}"\n'
        f'working_paper_pdf: "{PDF_URL}"\n'
        f'doi: "{DOI_ID}"\n'
        f'doi_url: "{DOI_URL}"\n'
        f'replication_kit: "{REPO_URL}"\n'
        f'huggingface_dataset: "{HF_URL}"\n'
        f'reading_time: "{minutes} min"\n'
        f"word_count: {words}\n"
        f"topics:\n{topics_yaml}\n"
        f"---\n\n"
        f"# {TITLE}\n\n"
        f"*Essay · Njenga Kariuki · {DATE_LONG} · Part 2 of [Africa's Hidden AI Bottleneck](https://njenga.ai/writing/africa-ai-bottleneck/) · {minutes} min read ({words:,} words)*\n\n"
        f"> {STANDFIRST}\n\n"
        f"![1 of 29 AI models passed all three tests under African working conditions. The one that passed text, local language, and phone calls was too slow for USSD.]({CANONICAL}field-plate-29-models.png)\n\n"
        f"**The 29-model field plate · Cumulative survival across three African tests and USSD speed (≥ 80% on tests 1–3; ≤ 10s/screen on USSD)**\n"
        "- **Test 1 — Text tasks (180 tasks: chat, SMS, USSD):** **9 of 29** models passed at ≥ 80% (5 passed ≥ 90% before language grading; best: Gemini 4 Neon at 98%).\n"
        "- **+ Test 2 — Local language (90 SMS notices in Amharic, Yoruba, and Kinyarwanda):** **4 of 29** still standing. Muse Ember passed 90% of text tasks at US$1.64/1k but fell to 23% on local language (40 → 3 on the 45-task language audit; one passing reply addressed a pregnant woman as “not pregnant”).\n"
        "- **+ Test 3 — Phone calls (35 noisy calls in Hausa and Swahili):** **1 of 29** passed all 3 (Gemini 4 Neon: 98% text, 91% local language, 91% phone calls). 24 of 29 fell below 50% on at least one of tests 1–3; **0 of 13** open-weight models passed any of tests 1–3. Strong transcript-route models dropped 34–57 pts vs. text.\n"
        "- **+ USSD speed (≤ 10s median per screen):** **0 of 29** also stayed within 10s on USSD. Gemini 4 Neon took a median 12.7s/screen before any network delay (operators typically drop at 10–15s). **The right architecture is a router, not one model.**\n"
        "- **Post-training:** US$9.38 of on-policy RL lifted a 3.4B-active open model (Inkling-2-Mini) from 47% → 70% on text workflows (74% with optimized prompt), beating an untuned 27B model (62%), while local-language fluency did not move.\n\n---\n\n"
    )
    footer = (
        "\n\n---\n\n"
        "*Part 1 of this series is [Africa's Hidden AI Bottleneck](https://njenga.ai/writing/africa-ai-bottleneck/). "
        f"Companion technical note: [The Test Is the Teacher](https://njenga.ai/writing/the-test-is-the-teacher/). "
        f"Full working paper: [HTML]({PAPER_URL}) · [PDF]({PDF_URL}). "
        f"Open replication kit: [github.com/afrival/afrival-study-2026]({REPO_URL}).*\n"
    )
    return header + md_out.strip() + footer


def main() -> None:
    D = pub_data.load()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dropin_html, words, minutes = build_html(D, dropin=True)
    standalone_html, _, _ = build_html(D, dropin=False)
    md_text = build_markdown(D, words, minutes)

    (OUT_DIR / "index.html").write_text(dropin_html, encoding="utf-8", newline="\n")
    (OUT_DIR / "preview_standalone.html").write_text(standalone_html, encoding="utf-8", newline="\n")
    (OUT_DIR / "part2_essay.md").write_text(md_text, encoding="utf-8", newline="\n")
    print(
        f"Built Part 2 Essay ({TITLE!r}): {words:,} words ({minutes} min read) -> "
        f"index.html ({len(dropin_html.encode())/1024:.1f} KB), "
        f"preview_standalone.html ({len(standalone_html.encode())/1024:.1f} KB), "
        f"part2_essay.md ({len(md_text.encode())/1024:.1f} KB)"
    )


if __name__ == "__main__":
    main()
