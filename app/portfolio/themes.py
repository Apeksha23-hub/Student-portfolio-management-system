"""
Portfolio template gallery.

A portfolio theme = one entry in PORTFOLIO_THEMES + one full-page Jinja
template + one CSS file. To add a theme, copy an entry, create
templates/portfolio/themes/<key>.html and static/css/portfolio_<key>.css.
Every template receives the same context built by build_portfolio(user).
"""
from datetime import date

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


def build_portfolio(user):
    """
    Gather everything a portfolio template needs from the SAVED database
    rows. Never calls the LLM. Returns a dict every theme template can use.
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
        # Only link the uploaded file after the owner has confirmed it.
        "file": c.file_path if c.file_confirmed else None,
    } for c in newest_first(user.certifications.all(), "date")]

    achievements = [{"title": a.title, "description": a.description, "date": month_year(a.date)}
                    for a in newest_first(user.achievements.all(), "date")]

    name_parts = (user.name or "").split()
    initials = "".join(part[0] for part in name_parts[:2]).upper() if name_parts else "?"

    return {
        "profile": profile,
        "about_text": profile.bio or profile.summary,
        "skill_groups": [(cat, groups[cat]) for cat in sorted(groups, key=lambda c: order.get(c, 99))],
        "projects": projects,
        "timeline": _timeline(user),
        "certifications": certifications,
        "achievements": achievements,
        "stats": [("Projects", len(projects)), ("Skills", user.skills.count()),
                  ("Internships", user.internships.count()), ("Certifications", len(certifications))],
        "initials": initials,
        "nav": _nav_sections(profile, groups, projects, user,
                             certifications, achievements),
    }


def _nav_sections(profile, groups, projects, user, certifications, achievements):
    """Section anchors for the templates, skipping empty sections."""
    nav = []
    if profile.bio or profile.summary:
        nav.append(("about", "About"))
    if groups:
        nav.append(("skills", "Skills"))
    if projects:
        nav.append(("projects", "Projects"))
    if user.internships.count() or user.education.count():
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
        "description": "The original design: hero banner, cards and a soft gradient contact block.",
        "template": "portfolio/themes/classic.html",
        "css": "css/portfolio_classic.css",
        "uses_accent": False,
        "accent_default": "",
    },
    "editorial": {
        "name": "Editorial",
        "description": "Magazine style: huge headline, thin rules, numbered project rows and a rotating badge.",
        "template": "portfolio/themes/editorial.html",
        "css": "css/portfolio_editorial.css",
        "uses_accent": True,
        "accent_default": "#EAB308",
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
        "description": "Fixed left panel with photo, links and section navigation; corporate navy and white.",
        "template": "portfolio/themes/sidebar.html",
        "css": "css/portfolio_sidebar.css",
        "uses_accent": True,
        "accent_default": "#1E3A8A",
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
