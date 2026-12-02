"""
tests/test_portfolio.py — Public portfolio page tests.

Verifies:
  - /portfolio/<slug> returns 200 when is_public=True
  - /portfolio/<slug> returns 404 when is_public=False
  - The public slug does NOT equal the user's integer id
  - /share toggle switches is_public and redirects
"""
import pytest
from app.models import Profile, User


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_slug(app, user_dict):
    with app.app_context():
        profile = Profile.query.filter_by(user_id=user_dict["id"]).first()
        return profile.public_slug


# ---------------------------------------------------------------------------
# Public access
# ---------------------------------------------------------------------------

class TestPublicPortfolio:

    def test_public_portfolio_returns_200_when_public(self, app, client, user_a,
                                                       auth_client_a):
        # Make it public via the share route.
        auth_client_a.post(
            "/share",
            data={"is_public": "y"},
            follow_redirects=False,
        )
        slug = _get_slug(app, user_a)
        resp = client.get(f"/portfolio/{slug}")
        assert resp.status_code == 200

    def test_private_portfolio_returns_404(self, app, client, user_a,
                                           auth_client_a):
        # Ensure the profile is private (submit present, is_public absent = unchecked).
        auth_client_a.post(
            "/share",
            data={"submit": "Save"},   # is_public absent = unchecked checkbox
            follow_redirects=False,
        )
        slug = _get_slug(app, user_a)
        resp = client.get(f"/portfolio/{slug}")
        assert resp.status_code == 404

    def test_nonexistent_slug_returns_404(self, client):
        resp = client.get("/portfolio/totally-fake-slug-xyz999")
        assert resp.status_code == 404

    def test_slug_is_not_user_id(self, app, user_a):
        """The slug must not be the numeric user id (prevents enumeration)."""
        slug = _get_slug(app, user_a)
        with app.app_context():
            u = User.query.filter_by(email=user_a["email"]).first()
            assert slug != str(u.id), "Slug must not be the plain user ID!"

    def test_public_portfolio_contains_user_name(self, app, client, user_a,
                                                  auth_client_a):
        auth_client_a.post("/share", data={"is_public": "y"}, follow_redirects=False)
        slug = _get_slug(app, user_a)
        resp = client.get(f"/portfolio/{slug}")
        assert b"User A" in resp.data


# ---------------------------------------------------------------------------
# Share toggle
# ---------------------------------------------------------------------------

class TestShareToggle:

    def test_share_toggle_makes_portfolio_public(self, app, auth_client_a, user_a):
        resp = auth_client_a.post(
            "/share",
            data={"is_public": "y"},
            follow_redirects=False,
        )
        assert resp.status_code == 302
        with app.app_context():
            profile = Profile.query.filter_by(user_id=user_a["id"]).first()
            assert profile.is_public is True

    def test_share_toggle_makes_portfolio_private(self, app, auth_client_a, user_a):
        # First make it public.
        auth_client_a.post("/share", data={"is_public": "y"}, follow_redirects=False)
        # Now toggle back to private (submit present, is_public absent = unchecked).
        resp = auth_client_a.post("/share", data={"submit": "Save"}, follow_redirects=False)
        assert resp.status_code == 302
        with app.app_context():
            profile = Profile.query.filter_by(user_id=user_a["id"]).first()
            assert profile.is_public is False

    def test_share_page_is_removed(self, client):
        """GET /share no longer exists (the page moved to the dashboard)."""
        resp = client.get("/share", follow_redirects=False)
        assert resp.status_code == 405

    def test_share_post_requires_login(self, client):
        resp = client.post("/share", data={"is_public": "y"}, follow_redirects=False)
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]

    def test_home_portfolio_when_logged_in(self, app, auth_client_a, user_a):
        """Logged-in users see their own portfolio on their home page (/home)."""
        resp = auth_client_a.get("/home")
        assert resp.status_code == 200
        assert b"User A" in resp.data
        # App navigation bar and the floating Share button are both present.
        assert b"pf-user-nav" in resp.data
        assert b"/dashboard" in resp.data
        assert b"pf-share-fab" in resp.data
        assert b"/dashboard#share" in resp.data

    def test_home_portfolio_requires_login(self, client):
        resp = client.get("/home", follow_redirects=False)
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]

    def test_root_shows_marketing_page_even_when_logged_in(self, auth_client_a, user_a):
        """/ is the public website home page for everyone, logged in or not."""
        resp = auth_client_a.get("/")
        assert resp.status_code == 200
        assert b"One profile" in resp.data

    def test_home_portfolio_placeholder_for_empty_profile(self, app, client):
        """A brand-new account with no details gets sample portfolio text."""
        client.post("/auth/register",
                    data={"name": "New Student", "email": "new@test.com",
                          "password": "Password1!", "confirm_password": "Password1!"},
                    follow_redirects=False)
        client.post("/auth/login",
                    data={"email": "new@test.com", "password": "Password1!"},
                    follow_redirects=False)
        resp = client.get("/home")
        assert resp.status_code == 200
        assert b"Aspiring Software Engineer" in resp.data
        assert b"Task Manager Web App" in resp.data
        assert b"New Student" in resp.data

    def test_home_guest_sees_marketing_page(self, client):
        """Visitors who are not logged in still see the normal home page."""
        resp = client.get("/")
        assert resp.status_code == 200
        assert b"One profile" in resp.data
