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

DEFAULT_THEME = "it"


def get_theme(key):
    """Return (key, theme) and fall back to the default for unknown keys."""
    if key not in THEMES:
        key = DEFAULT_THEME
    return key, THEMES[key]
