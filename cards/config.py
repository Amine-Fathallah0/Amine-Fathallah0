"""Everything personal on the profile cards: text, links and colours. Edit this, then preview with

    python cards/draw.py --sample      (made-up GitHub numbers, writes to preview/, which git ignores)

and open preview/index.html. The nightly GitHub Action draws the real cards into img/.
"""

LOGIN = 'Amine-Fathallah0'  # the GitHub account whose contributions the live cards show

# ---- colours, taken from the logo (assets/logo-dark.png) -------------------------------------------------
BG = '#0b0d0c'       # card background: near-black with a touch of green, so the logo blends in
PANEL = '#121714'    # tiles, chips, the terminal window
LINE = '#232b27'     # hairlines and outlines
FRAME = '#bfd0c5'    # the logo's frame colour; every card repeats that frame as a thin inner line
TEXT = '#f2f1e8'     # cream, the background of the light logo
SOFT = '#cdd3ce'     # body text
MUTED = '#a3ada7'    # captions
DIM = '#7c8781'      # labels and small print
ACCENT = '#bfd0c5'   # sage, the logo's letter: the highlight colour
ON_ACCENT = '#0b0d0c'
DEEP = '#648879'     # the light logo's frame green, used for second-rank highlights
HEAT = ['#151a17', '#22312a', '#365243', '#5f8473', '#bfd0c5']  # empty, then four levels, leaf to letter

# ---- hero ------------------------------------------------------------------------------------------------
NAME = 'Amine'
TAGLINE = ['Computer science engineering student at ENSI, Tunisia.',
           'I build AI systems that have to work outside a notebook.']
CHIPS = [('AI / ML engineering', True), ('RAG & multi-agent systems', False), ('computer vision', False)]
STICKER = ['looking for a master thesis', 'or end-of-study internship']  # one entry per line

# ---- links: each becomes its own button image, because links inside an SVG don't work on GitHub ---------
LINKS = [
    # (file name, label, small text after the label, url, highlighted)
    ('btn-linkedin', 'LinkedIn', '', 'https://www.linkedin.com/in/amine-fathallah0/', True),
    ('btn-email', 'Email', 'fathallah.amine@outlook.com', 'mailto:fathallah.amine@outlook.com', False),
]

# ---- terminal --------------------------------------------------------------------------------------------
TERMINAL_TITLE = 'amine@offenburg: ~'
TERMINAL = [
    # ('$', command) | ('', output line) | ('->', list item)
    ('$', 'whoami'),
    ('', 'amine fathallah  ·  CS engineering student  ·  ENSI, Tunisia'),
    ('$', 'cat now.txt'),
    ('->', 'on exchange at Hochschule Offenburg, Germany (Oct 2026 – Feb 2027)'),
    ('->', 'looking for a master thesis or end-of-study internship in AI / ML / Data Science'),
    ('->', 'exploring agent orchestration and evaluation, and medical image segmentation'),
    ('$', 'cat ask-me-about.txt'),
    ('->', 'RAG pipelines  ·  YOLOv8  ·  CrewAI  ·  running ML workshops for beginners'),
]

# ---- projects: the first is drawn full width, the rest two per row ----------------------------------------
PROJECTS = [
    dict(name='project-rag', title='RAG agent for a BigQuery warehouse',
         where='Sofrecom Tunisie · Orange Group · 2026',
         url='https://github.com/Amine-Fathallah0/data-explorer-assistant',
         figure=('0', 'hallucinations on 20 test questions'),
         text='Lets non-technical teams query a 70+ dataset BigQuery warehouse in plain language. '
              'Built proof-of-concept first, and validated on a test set before it grew.',
         tech=['LangChain LCEL', 'Google Gemini', 'Qdrant Cloud', 'BigQuery']),
    dict(name='project-redsahead', title='RedsAhead',
         where='Liverpool FC analytics · 2 of 4 phases done',
         url='https://github.com/Amine-Fathallah0/RedsAhead',
         figure=('0.822', 'RMSE, vs 0.911 for the league-average baseline'),
         text='A DuckDB pipeline on free data (Understat, FBref) feeds an attack/defence xG model, '
              'validated walk-forward on held-out matches. Unofficial, non-commercial fan project.',
         tech=['DuckDB', 'xG model', 'FastAPI + React next']),
    dict(name='project-hireai', title='HireAI',
         where='TSYP CS Challenge',
         url='https://github.com/Amine-Fathallah0/HireAI',
         figure=('2', 'CrewAI agents: job-data extraction and CV-to-job fit scoring'),
         text='A multi-agent career platform. The agents run on Groq Llama-3.3-70B and are served '
              'with FastAPI inside a 6-microservice stack.',
         tech=['CrewAI', 'Groq Llama-3.3-70B', 'FastAPI']),
    dict(name='project-dentalyze', title='Dentalyze',
         where='ENSI · defended May 2026 · 17.6/20',
         url='https://github.com/Amine-Fathallah0/pcdent',
         figure=('25,000', 'radiographs in a benchmark curated with dentists'),
         text='An AI-assisted dental radiograph platform: a YOLOv8m-seg pipeline behind '
              'Django REST and React, with hot-swappable models.',
         tech=['YOLOv8m-seg', 'Django REST', 'React']),
    dict(name='project-wildfire', title='Wildfire detection',
         where='Smart For Green (AgriTech) · 2025',
         url='https://github.com/Amine-Fathallah0/smart-farm-watcher',
         figure=('5', 'Scrum sprints from first commit to shipped'),
         text='YOLOv8 detection behind Django, Redis-decoupled microservices, '
              'and live WebSocket alerts.',
         tech=['Django', 'YOLOv8', 'Redis', 'WebSockets']),
]

# ---- wins --------------------------------------------------------------------------------------------------
WINS = [
    # (place, ordinal suffix, event, detail)
    ('1', 'st', 'Orbyx ML Challenge', 'Nov 2025'),
    ('1', 'st', 'Data Leaders Competition', 'IEEE ENSI / ENSIT · Jan 2025'),
    ('22', 'nd', 'GODS 4.0 · IEEE × Zindi', 'internationally · 1st among first-year teams'),
]

# ---- problem setter: competitions designed rather than entered, two tiles side by side -----------------------
SETTER_NOTE = 'designing the trap instead of solving it'
SETTER = [
    dict(event='GODS 5.0', tag='international', org='IEEE ENSI Student Branch · 2026',
         figure=('E·S·G', 'multi-label text classification'),
         text='Environmental, Social and Governance signals in real corporate language from reports, '
              'statements and the news: messy, overlapping and ambiguous on purpose, so preprocessing, '
              'feature engineering and threshold tuning decide the ranking. Industry input from PwC\u00a0Tunisia.'),
    dict(event='Orbyx ML Challenge 2.0', tag='I won edition 1', org='Orbyx ENSI Club',
         figure=('164k', 'real CVE records from the U.S. National Vulnerability Database'),
         text='Predict four CVSS v3 metrics and a 16-class CWE weakness family from free text and messy '
              'metadata. The test set is later in time, with unseen vendors and analyst-only labels, so '
              'honest validation beats tuning. Best benchmark 0.763 mean macro-F1, vs 0.714 for TF-IDF.'),
]

# ---- stack: one row per group; items in PRIMARY are highlighted ------------------------------------------
STACK = [
    ('AI / ML', ['PyTorch', 'HuggingFace Transformers', 'RAG pipelines', 'LangChain (LCEL)', 'CrewAI', 'YOLOv8',
                 'prompt engineering & evaluation', 'Gemini', 'Groq / Llama', 'Qdrant', 'pgvector']),
    ('Languages', ['Python', 'C', 'C++', 'Java', 'JavaScript / TypeScript']),
    ('Web & services', ['FastAPI', 'Flask', 'Django (REST Framework, Channels)', 'Spring Boot', 'React', 'Next.js']),
    ('Data & infra', ['PostgreSQL', 'MongoDB', 'Redis', 'Docker', 'Git', 'Linux', 'GCP (BigQuery)']),
]
PRIMARY = {'Python', 'PyTorch', 'RAG pipelines'}
