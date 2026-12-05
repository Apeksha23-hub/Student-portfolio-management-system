"""
Portfolio template gallery.

A portfolio theme = one entry in PORTFOLIO_THEMES + one full-page Jinja
template + one CSS file. To add a theme, copy an entry, create
templates/portfolio/themes/<key>.html and static/css/portfolio_<key>.css.
Every template receives the same context built by build_portfolio(user).
"""
from datetime import date

from flask import url_for

from app.forms import SKILL_CATEGORIES
from app.utils import date_range, month_year, newest_first

# Width of the skill bar for each proficiency level.
PROFICIENCY_PERCENT = {"Beginner": 30, "Intermediate": 55, "Advanced": 80, "Expert": 100}


def _timeline(user):
    """Education and internships merged into one list, newest first."""
    items = []
    for e in user.education.all():
        year = e.end_year or e.start_year or 0
        items.append({
            "kind": "Education", "sort": (year, 6),
            "title": e.level, "org": e.institution, "dates": date_range(e.start_year, e.end_year),
            "details": [x for x in [e.board_university, e.score and f"Score: {e.score}"] if x],
        })
    for i in user.internships.all():
        when = i.end_date or (date.today() if i.start_date else None)
        items.append({
            "kind": "Internship", "sort": (when.year, when.month) if when else (0, 0),
            "title": i.role, "org": i.company, "dates": date_range(i.start_date, i.end_date),
            "details": i.get_bullets() or ([i.description] if i.description else []),
        })
    return sorted(items, key=lambda x: x["sort"], reverse=True)


# ---------------------------------------------------------------------------
# Placeholder content for brand-new accounts
#
# Only used by the logged-in home-page preview when the student has not
# entered ANY details yet, so the page never looks broken. Public portfolios,
# share previews and resumes always show real saved data only.
# ---------------------------------------------------------------------------

_PLACEHOLDER_ABOUT = (
    "Aspiring software engineer and final-year student. I enjoy building "
    "small, useful web applications and learning how things work under the "
    "hood. This portfolio is a preview — replace it with your own story."
)

_PLACEHOLDER_SKILLS = [
    ("Languages", [
        {"name": "Python", "level": "Intermediate", "percent": 55},
        {"name": "JavaScript", "level": "Beginner", "percent": 30},
        {"name": "SQL", "level": "Intermediate", "percent": 55},
    ]),
    ("Frameworks & Tools", [
        {"name": "Flask", "level": "Advanced", "percent": 80},
        {"name": "Git", "level": "Intermediate", "percent": 55},
        {"name": "Figma", "level": "Beginner", "percent": 30},
    ]),
]

_PLACEHOLDER_PROJECTS = [
    {
        "title": "Task Manager Web App",
        "tech": ["Flask", "SQLite", "HTML/CSS"],
        "dates": "2025",
        "bullets": ["Built a Flask app for tracking daily tasks with login.",
                    "Designed a simple SQLite schema for users and tasks."],
        "description": "", "github": "", "demo": "",
    },
    {
        "title": "Study Notes Portal",
        "tech": ["JavaScript", "CSS"],
        "dates": "2024",
        "bullets": ["Created a static portal to organise class notes."],
        "description": "", "github": "", "demo": "",
    },
]

_PLACEHOLDER_TIMELINE = [
    {"kind": "Education", "sort": (2026, 6), "title": "B.E. Computer Engineering",
     "org": "Your University", "dates": "2022 - 2026",
     "details": ["CGPA: 8.5 / 10"]},
    {"kind": "Internship", "sort": (2025, 6), "title": "Software Development Intern",
     "org": "Your Company", "dates": "Jun 2025 - Aug 2025",
     "details": ["Worked on internal tools and fixed small bugs."]},
]

_PLACEHOLDER_CERTS = [
    {"title": "Python for Everybody", "issuer": "Coursera", "date": "Jan 2025",
     "url": "", "file": None},
    {"title": "Web Development Basics", "issuer": "Example Institute", "date": "Nov 2024",
     "url": "", "file": None},
]

_PLACEHOLDER_ACHIEVEMENTS = [
    {"title": "Winner — College Tech Fest", "description": "Led a small team project.",
     "date": "Mar 2025"},
]


class _HeadlineProxy:
    """
    Wraps the real profile so templates can read every attribute normally,
    but an empty headline falls back to friendly placeholder text on the
    home-page preview. Nothing is written back to the database.
    """

    def __init__(self, profile):
        self._profile = profile

    def __getattr__(self, name):
        value = getattr(self._profile, name)
        if name == "headline" and not value:
            return "Aspiring Software Engineer"
        return value


def build_portfolio(user, placeholder=False, include_cert_files=True):
    """
    Gather everything a portfolio template needs from the SAVED database
    rows. Never calls the LLM. Returns a dict every theme template can use.

    placeholder=True (home-page preview for a brand-new account only) fills
    EMPTY sections with sample text so the page still looks complete.
    include_cert_files=False hides uploaded certificate files — used for the
    PUBLIC portfolio so cert files stay private to the owner.
    """
    profile = user.profile
    groups = {}
    for s in user.skills.all():
        groups.setdefault(s.category or "Other", []).append(
            {"name": s.name, "level": s.proficiency, "percent": PROFICIENCY_PERCENT.get(s.proficiency, 50)})
    order = {name: i for i, name in enumerate(SKILL_CATEGORIES)}

    projects = [{
        "title": p.title, "tech": p.tech_list(), "dates": date_range(p.start_date, p.end_date),
        "bullets": p.get_bullets(), "description": p.description,
        "github": p.github_link, "demo": p.demo_link,
    } for p in newest_first(user.projects.all(), "end_date", "start_date")]

    certifications = [{
        "title": c.title, "issuer": c.issuer, "date": month_year(c.date),
        "url": c.credential_url,
        # Only link the uploaded file after the owner has confirmed it —
        # and never on the public portfolio (certificates stay private).
        # The link goes through the owner-only download route, which issues
        # a fresh signed Cloudinary URL (public delivery is ACL-blocked).
        "file": (url_for("profile.cert_download", item_id=c.id)
                 if (c.file_confirmed and include_cert_files) else None),
    } for c in newest_first(user.certifications.all(), "date")]

    achievements = [{"title": a.title, "description": a.description, "date": month_year(a.date)}
                    for a in newest_first(user.achievements.all(), "date")]

    skill_groups = [(cat, groups[cat]) for cat in sorted(groups, key=lambda c: order.get(c, 99))]
    timeline = _timeline(user)

    about_text = profile.bio or profile.summary
    if placeholder:
        # Fill only the EMPTY sections; anything the student typed stays real.
        about_text = about_text or _PLACEHOLDER_ABOUT
        skill_groups = skill_groups or _PLACEHOLDER_SKILLS
        projects = projects or _PLACEHOLDER_PROJECTS
        timeline = timeline or _PLACEHOLDER_TIMELINE
        certifications = certifications or _PLACEHOLDER_CERTS
        achievements = achievements or _PLACEHOLDER_ACHIEVEMENTS
        profile = _HeadlineProxy(profile)

    name_parts = (user.name or "").split()
    initials = "".join(part[0] for part in name_parts[:2]).upper() if name_parts else "?"
    skill_total = sum(len(skills) for _, skills in skill_groups)
    internship_total = sum(1 for item in timeline if item["kind"] == "Internship")

    return {
        "profile": profile,
        "about_text": about_text,
        "skill_groups": skill_groups,
        "projects": projects,
        "timeline": timeline,
        "certifications": certifications,
        "achievements": achievements,
        # Stats count what is actually displayed, so placeholders stay consistent.
        "stats": [("Projects", len(projects)), ("Skills", skill_total),
                  ("Internships", internship_total), ("Certifications", len(certifications))],
        "initials": initials,
        "nav": _nav_sections(about_text, skill_groups, projects, timeline,
                             certifications, achievements),
    }


def _nav_sections(about_text, skill_groups, projects, timeline, certifications, achievements):
    """Section anchors for the templates, skipping empty sections."""
    nav = []
    if about_text:
        nav.append(("about", "About"))
    if skill_groups:
        nav.append(("skills", "Skills"))
    if projects:
        nav.append(("projects", "Projects"))
    if timeline:
        nav.append(("journey", "Journey"))
    if certifications or achievements:
        nav.append(("recognition", "Recognition"))
    nav.append(("contact", "Contact"))
    return nav


# ---------------------------------------------------------------------------
# Theme registry
# ---------------------------------------------------------------------------

PORTFOLIO_THEMES = {
    "classic": {
        "name": "Classic",
        "description": "The original design in berry, mauve and blush: hero banner, cards and a gradient contact block.",
        "template": "portfolio/themes/classic.html",
        "css": "css/portfolio_classic.css",
        "uses_accent": False,
        "accent_default": "",
    },
    "editorial": {
        "name": "Editorial",
        "description": "Magazine style in sage and deep green: huge headline, thin rules, numbered project rows and a rotating badge.",
        "template": "portfolio/themes/editorial.html",
        "css": "css/portfolio_editorial.css",
        "uses_accent": True,
        "accent_default": "#2B5748",
    },
    "dark_dev": {
        "name": "Dark Dev",
        "description": "Near-black code-editor look with monospace headings, tag chips and a quiet green accent.",
        "template": "portfolio/themes/dark_dev.html",
        "css": "css/portfolio_dark_dev.css",
        "uses_accent": True,
        "accent_default": "#4ADE80",
    },
    "sidebar": {
        "name": "Sidebar",
        "description": "Fixed left panel with photo, links and section navigation in cream and olive.",
        "template": "portfolio/themes/sidebar.html",
        "css": "css/portfolio_sidebar.css",
        "uses_accent": True,
        "accent_default": "#5F6B45",
    },
    "warm": {
        "name": "Warm",
        "description": "Soft cream background with rounded cards in sage, forest, burgundy and blush.",
        "template": "portfolio/themes/warm.html",
        "css": "css/portfolio_warm.css",
        "uses_accent": True,
        "accent_default": "#2F5D4C",
    },
}

DEFAULT_THEME = "classic"


def get_portfolio_theme(key):
    """Return (key, theme), falling back to the default for unknown keys."""
    if key not in PORTFOLIO_THEMES:
        key = DEFAULT_THEME
    return key, PORTFOLIO_THEMES[key]
