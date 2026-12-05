"""
tests/test_google.py — Google OAuth sign-in.

Google's servers are never contacted: _fetch_google_user() (the only function
that talks to Google) is mocked. Everything else — state CSRF check, account
linking, user creation — runs for real against the test database.
"""
from unittest import mock

import pytest

from app.models import User


@pytest.fixture()
def google_off(app):
    """Force Google OAuth OFF for one test (the real .env may have keys)."""
    old_id = app.config["GOOGLE_CLIENT_ID"]
    old_secret = app.config["GOOGLE_CLIENT_SECRET"]
    app.config["GOOGLE_CLIENT_ID"] = ""
    app.config["GOOGLE_CLIENT_SECRET"] = ""
    yield
    app.config["GOOGLE_CLIENT_ID"] = old_id
    app.config["GOOGLE_CLIENT_SECRET"] = old_secret


@pytest.fixture()
def google_on(app):
    """Turn Google OAuth on for one test, then restore the config."""
    old_id = app.config["GOOGLE_CLIENT_ID"]
    old_secret = app.config["GOOGLE_CLIENT_SECRET"]
    app.config["GOOGLE_CLIENT_ID"] = "test-client-id"
    app.config["GOOGLE_CLIENT_SECRET"] = "test-secret"
    yield
    app.config["GOOGLE_CLIENT_ID"] = old_id
    app.config["GOOGLE_CLIENT_SECRET"] = old_secret


def _start_flow(client):
    """GET /auth/google and return the state value Google would echo back."""
    resp = client.get("/auth/google", follow_redirects=False)
    assert resp.status_code == 302
    location = resp.headers["Location"]
    assert "accounts.google.com" in location
    assert "client_id=test-client-id" in location
    # The state is in the redirect URL AND stored in the session cookie.
    state = location.split("state=")[1].split("&")[0]
    return state


def _google_info(email="guser@test.com", sub="g-123", name="Google User",
                 verified=True):
    return {"sub": sub, "email": email, "email_verified": verified, "name": name}


class TestGoogleLogin:
    def test_disabled_redirects_to_login(self, client, google_off):
        """Without keys, /auth/google bounces back to the login page."""
        resp = client.get("/auth/google", follow_redirects=False)
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]

    def test_button_hidden_when_disabled(self, client, google_off):
        resp = client.get("/auth/login")
        assert b"/auth/google" not in resp.data

    def test_button_shown_when_enabled(self, client, google_on):
        resp = client.get("/auth/login")
        assert b"/auth/google" in resp.data

    def test_redirects_to_google_consent(self, client, google_on):
        state = _start_flow(client)
        assert state


class TestGoogleCallback:
    def test_bad_state_rejected(self, client, google_on):
        """A callback with a forged/missing state must not sign anyone in."""
        resp = client.get("/auth/google/callback?code=x&state=forged",
                          follow_redirects=False)
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]

    def test_cancelled_signin(self, client, google_on):
        _start_flow(client)
        resp = client.get("/auth/google/callback?error=access_denied",
                          follow_redirects=False)
        assert "/auth/login" in resp.headers["Location"]

    def test_google_unreachable_shows_error(self, client, google_on):
        state = _start_flow(client)
        with mock.patch("app.auth.routes._fetch_google_user",
                        side_effect=Exception("network down")):
            resp = client.get(f"/auth/google/callback?code=x&state={state}",
                              follow_redirects=False)
        assert "/auth/login" in resp.headers["Location"]

    def test_unverified_email_rejected(self, client, google_on, db):
        state = _start_flow(client)
        with mock.patch("app.auth.routes._fetch_google_user",
                        return_value=_google_info(verified=False)):
            resp = client.get(f"/auth/google/callback?code=x&state={state}",
                              follow_redirects=False)
        assert "/auth/login" in resp.headers["Location"]
        assert User.query.filter_by(email="guser@test.com").first() is None

    def test_new_google_user_created_and_logged_in(self, client, google_on, db):
        state = _start_flow(client)
        with mock.patch("app.auth.routes._fetch_google_user",
                        return_value=_google_info()):
            resp = client.get(f"/auth/google/callback?code=x&state={state}",
                              follow_redirects=False)
        # Lands on the student's home page, logged in.
        assert resp.status_code == 302
        assert "/home" in resp.headers["Location"]

        user = User.query.filter_by(email="guser@test.com").first()
        assert user is not None
        assert user.google_id == "g-123"
        assert user.name == "Google User"
        # A profile row exists (every user gets one) and is private.
        assert user.profile is not None
        assert user.profile.is_public is False
        # The random password hash can never match a real password.
        assert not user.check_password("anything")

        # Session is logged in: /home renders without redirect.
        assert client.get("/home").status_code == 200

    def test_existing_password_account_gets_linked(self, client, google_on, db):
        """Same verified email -> sign in and attach google_id, no new user."""
        client.post("/auth/register",
                    data={"name": "Existing", "email": "guser@test.com",
                          "password": "Password1!", "confirm_password": "Password1!"},
                    follow_redirects=False)
        state = _start_flow(client)
        with mock.patch("app.auth.routes._fetch_google_user",
                        return_value=_google_info()):
            client.get(f"/auth/google/callback?code=x&state={state}",
                       follow_redirects=False)
        users = User.query.filter_by(email="guser@test.com").all()
        assert len(users) == 1
        assert users[0].google_id == "g-123"
        # Password login still works afterwards.
        client.post("/auth/logout")
        resp = client.post("/auth/login",
                           data={"email": "guser@test.com", "password": "Password1!"},
                           follow_redirects=False)
        assert "/home" in resp.headers["Location"]

    def test_same_google_id_reuses_account(self, client, google_on, db):
        """Second Google sign-in finds the user by google_id, not email."""
        state = _start_flow(client)
        with mock.patch("app.auth.routes._fetch_google_user",
                        return_value=_google_info()):
            client.get(f"/auth/google/callback?code=x&state={state}",
                       follow_redirects=False)
        client.post("/auth/logout")

        state = _start_flow(client)
        with mock.patch("app.auth.routes._fetch_google_user",
                        return_value=_google_info(email="different@test.com")):
            resp = client.get(f"/auth/google/callback?code=x&state={state}",
                              follow_redirects=False)
        # google_id match wins -> same account, email unchanged.
        assert User.query.filter_by(email="guser@test.com").count() == 1
        assert User.query.filter_by(email="different@test.com").count() == 0
        assert "/home" in resp.headers["Location"]
