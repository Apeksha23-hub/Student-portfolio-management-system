"""
Resume themes.

A theme = one entry in THEMES + one Jinja template + one CSS file.
To add a new theme, copy an entry below, create templates/resume/theme_<key>.html
(extending base_resume.html) and static/css/resume_<key>.css. Nothing else changes.

Section keys must match a partial in templates/sections/<key>.html.
"""

# Default heading for each section. A theme can override any of them in "titles".
SECTION_TITLES = {
    "summary": "Professional Summary",
    "skills": "Technical Skills",
    "projects": "Projects",
    "internships": "Internships & Experience",
    "education": "Education",
    "certifications": "Certifications",
    "achievements": "Achievements",
    "extracurriculars": "Extracurricular Activities",
    "personal_details": "Personal Details",
}

THEMES = {
    "it": {
        "name": "IT / Industry",
        "description": "Single column, ATS-friendly, no photo. Skills and projects first.",
        "template": "resume/theme_it.html",
        "css": "css/resume_it.css",
        "sections": ["summary", "skills", "projects", "internships",
                     "education", "certifications", "achievements"],
        "show_photo": False,
        "education_style": "list",
        "titles": {},
        "uses_accent": False,
        "accent_default": "",
        # Limits that keep the resume close to one page.
        "max_projects": 3,
        "max_internships": 2,
        "max_bullets": 3,
        "max_certifications": 4,
        "max_achievements": 4,
        "max_extracurriculars": 3,
        "max_description_chars": 220,
    },
    "college": {
        "name": "College / Campus",
        "description": "Education and CGPA first, with a personal details block for campus placements.",
        "template": "resume/theme_college.html",
        "css": "css/resume_college.css",
        "sections": ["education", "projects", "internships", "skills",
                     "achievements", "extracurriculars", "personal_details"],
        "show_photo": True,
        "education_style": "table",
        "titles": {"skills": "Skills", "education": "Academic Qualifications"},
        "uses_accent": False,
        "accent_default": "",
        "max_projects": 2,
        "max_internships": 2,
        "max_bullets": 2,
        "max_certifications": 3,
        "max_achievements": 4,
        "max_extracurriculars": 3,
        "max_description_chars": 180,
    },
    "classic": {
        "name": "Classic",
        "description": "Serif headings, single column, black and white. The safest ATS-friendly layout.",
        "template": "resume/theme_classic.html",
        "css": "css/resume_classic.css",
        "sections": ["summary", "skills", "projects", "internships",
                     "education", "certifications", "achievements"],
        "show_photo": False,
        "education_style": "list",
        "titles": {},
        "uses_accent": False,
        "accent_default": "",
        "max_projects": 3,
        "max_internships": 2,
        "max_bullets": 3,
        "max_certifications": 4,
        "max_achievements": 4,
        "max_extracurriculars": 3,
        "max_description_chars": 220,
    },
    "modern": {
        "name": "Modern",
        "description": "Two columns: a skills and contact sidebar next to projects and experience, with an accent colour.",
        "template": "resume/theme_modern.html",
        "css": "css/resume_modern.css",
        "sections": ["summary", "skills", "projects", "internships",
                     "education", "certifications", "achievements",
                     "personal_details"],
        "show_photo": False,
        "education_style": "list",
        "titles": {},
        "uses_accent": True,
        "accent_default": "#2F5D4C",
        "max_projects": 3,
        "max_internships": 2,
        "max_bullets": 3,
        "max_certifications": 4,
        "max_achievements": 4,
        "max_extracurriculars": 3,
        "max_description_chars": 200,
    },
    "minimal": {
        "name": "Minimal",
        "description": "Compact single column with small-caps headings and lots of white space. Fits one page easily.",
        "template": "resume/theme_minimal.html",
        "css": "css/resume_minimal.css",
        "sections": ["summary", "skills", "projects", "internships",
                     "education", "certifications", "achievements"],
        "show_photo": False,
        "education_style": "list",
        "titles": {},
        "uses_accent": True,
        "accent_default": "#334155",
        "max_projects": 2,
        "max_internships": 2,
        "max_bullets": 2,
        "max_certifications": 3,
        "max_achievements": 3,
        "max_extracurriculars": 2,
        "max_description_chars": 160,
    },
    "bold": {
        "name": "Bold",
        "description": "A coloured header band with the name in large type, then a clean single column below.",
        "template": "resume/theme_bold.html",
        "css": "css/resume_bold.css",
        "sections": ["summary", "skills", "projects", "internships",
                     "education", "certifications", "achievements"],
        "show_photo": False,
        "education_style": "list",
        "titles": {},
        "uses_accent": True,
        "accent_default": "#7A0C45",
        "max_projects": 3,
        "max_internships": 2,
        "max_bullets": 3,
        "max_certifications": 4,
        "max_achievements": 4,
        "max_extracurriculars": 3,
        "max_description_chars": 200,
    },
}

# ---------------------------------------------------------------------------
# Browse-gallery themes
#
# The generator page shows only FEATURED_THEMES; every other theme lives on
# the /resume/browse page. Gallery themes share ONE template
# (resume/theme_custom.html) and differ only through their own CSS file —
# that keeps the registry small while still giving 20+ distinct looks.
# To add one: add a line to _EXTRA_THEME_SPECS and create
# static/css/resume_<key>.css.
# ---------------------------------------------------------------------------

_EXTRA_THEME_SPECS = {
    # key: (display name, one-line description, default accent colour)
    "executive": ("Executive", "Formal serif layout in navy and gold for senior roles.", "#B08D3E"),
    "creative": ("Creative", "Rounded shapes and a warm coral accent for design portfolios.", "#E4572E"),
    "tech": ("Tech", "Monospace details on slate grey, like a developer profile.", "#0EA5E9"),
    "elegant": ("Elegant", "Thin rules and soft warm greys with a serif body.", "#8B7E74"),
    "vibrant": ("Vibrant", "Bold purple headings and strong section blocks.", "#7C3AED"),
    "corporate": ("Corporate", "Clean enterprise blue with boxed section titles.", "#1D4ED8"),
    "artistic": ("Artistic", "Terracotta accents and generous spacing for creative fields.", "#C05621"),
    "startup": ("Startup", "Fresh green accent with compact modern cards.", "#059669"),
    "academic": ("Academic", "Olive and gold scholarly style, ideal for research profiles.", "#854D0E"),
    "sleek": ("Sleek", "Near-black minimal design with sharp thin lines.", "#111827"),
    "colorblock": ("Colorblock", "A solid colour band behind the name, then bold black type.", "#DC2626"),
    "retro": ("Retro", "Typewriter monospace for a vintage engineering feel.", "#92400E"),
    "pastel": ("Pastel", "Soft pink and lilac tints with rounded section cards.", "#DB2777"),
    "forest": ("Forest", "Deep green theme matching the app's nature palette.", "#166534"),
    "mono": ("Mono", "Strict black and white monospace, maximally ATS-safe.", "#000000"),
    "magazine": ("Magazine", "Large editorial serif masthead like a printed feature.", "#B91C1C"),
    "blueprint": ("Blueprint", "Blueprint-blue grid lines and technical drawing style.", "#1E40AF"),
    "sunset": ("Sunset", "Warm orange and amber tones for a friendly look.", "#EA580C"),
}

for _key, (_name, _desc, _accent) in _EXTRA_THEME_SPECS.items():
    THEMES[_key] = {
        "name": _name,
        "description": _desc,
        "template": "resume/theme_custom.html",
        "css": f"css/resume_{_key}.css",
        "sections": ["summary", "skills", "projects", "internships",
                     "education", "certifications", "achievements"],
        "show_photo": False,
        "education_style": "list",
        "titles": {},
        "uses_accent": True,
        "accent_default": _accent,
        "max_projects": 3,
        "max_internships": 2,
        "max_bullets": 3,
        "max_certifications": 4,
        "max_achievements": 4,
        "max_extracurriculars": 3,
        "max_description_chars": 200,
    }
del _key, _name, _desc, _accent  # keep the module namespace clean

# The four templates shown on the main generator page; everything else is
# reachable through the "Browse more templates" page.
FEATURED_THEMES = ["it", "college", "modern", "bold"]

DEFAULT_THEME = "it"


def get_theme(key):
    """Return (key, theme) and fall back to the default for unknown keys."""
    if key not in THEMES:
        key = DEFAULT_THEME
    return key, THEMES[key]
