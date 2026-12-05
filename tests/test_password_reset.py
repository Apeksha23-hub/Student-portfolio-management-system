"""
tests/test_password_reset.py — forgot/reset password flow.

The email sender is mocked so no SMTP/console output is needed; everything
else (token signing, expiry check, password change) runs for real.
"""
from unittest import mock

import pytest


def _request_reset(client, email):
    """POST /auth/forgot and return the reset link that would be emailed."""
    captured = {}

    def fake_send(user, link):
        captured["link"] = link

    with mock.patch("app.auth.routes._send_reset_email", side_effect=fake_send):
        resp = client.post("/auth/forgot", data={"email": email},
                           follow_redirects=False)
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]
    return captured.get("link")


def _token_from_link(link):
    return link.rsplit("/", 1)[-1]


class TestForgotPassword:
    def test_forgot_page_renders(self, client):
        assert client.get("/auth/forgot").status_code == 200

    def test_existing_email_sends_link(self, client, user_a):
        link = _request_reset(client, user_a["email"])
        assert link is not None
        assert "/auth/reset/" in link

    def test_unknown_email_same_response_no_link(self, client):
        """No account enumeration: same redirect, and no email is sent."""
        link = _request_reset(client, "nobody@test.com")
        assert link is None

    def test_invalid_email_rejected(self, client):
        resp = client.post("/auth/forgot", data={"email": "not-an-email"},
                           follow_redirects=True)
        assert resp.status_code == 200  # form re-rendered with errors


class TestResetPassword:
    def test_invalid_token_redirects(self, client):
        resp = client.get("/auth/reset/not-a-real-token", follow_redirects=False)
        assert resp.status_code == 302
        assert "/auth/forgot" in resp.headers["Location"]

    def test_tampered_token_rejected(self, client, user_a):
        link = _request_reset(client, user_a["email"])
        token = _token_from_link(link)[:-3] + "bad"  # break the signature
        resp = client.get(f"/auth/reset/{token}", follow_redirects=False)
        assert "/auth/forgot" in resp.headers["Location"]

    def test_successful_reset_changes_password(self, client, user_a):
        link = _request_reset(client, user_a["email"])
        token = _token_from_link(link)

        resp = client.post(f"/auth/reset/{token}",
                           data={"password": "NewPass123!",
                                 "confirm_password": "NewPass123!"},
                           follow_redirects=False)
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]

        # Old password no longer works, new one does.
        resp_old = client.post("/auth/login",
                               data={"email": user_a["email"], "password": "Password1!"},
                               follow_redirects=False)
        assert "/home" not in resp_old.headers.get("Location", "")
        resp_new = client.post("/auth/login",
                               data={"email": user_a["email"], "password": "NewPass123!"},
                               follow_redirects=False)
        assert "/home" in resp_new.headers["Location"]

    def test_mismatched_passwords_rejected(self, client, user_a):
        link = _request_reset(client, user_a["email"])
        token = _token_from_link(link)
        resp = client.post(f"/auth/reset/{token}",
                           data={"password": "NewPass123!",
                                 "confirm_password": "Different123!"},
                           follow_redirects=True)
        # Form re-renders; password unchanged.
        resp_login = client.post("/auth/login",
                                 data={"email": user_a["email"], "password": "Password1!"},
                                 follow_redirects=False)
        assert "/home" in resp_login.headers["Location"]

    def test_reset_form_renders_with_valid_token(self, client, user_a):
        from urllib.parse import urlsplit
        link = _request_reset(client, user_a["email"])
        resp = client.get(urlsplit(link).path)
        assert resp.status_code == 200
        assert b"new password" in resp.data.lower()
