"""Allowlist checks for the hosted MCP auth wrapper.

These do not need the database. They confirm a denied login stays denied after
the FastMCP pin moves, which is the seam deploy/requirements.txt warns about.
"""
import asyncio
import os
import sys
import unittest
from unittest.mock import patch

AGENT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "oracle", "agent"))
sys.path.insert(0, AGENT)

# Importing the server builds auth from the environment. Keep that import
# unauthenticated; each test sets the hosted-auth variables itself.
for _key in ("AUTHKIT_DOMAIN", "MCP_BASE_URL", "ALLOWED_EMAILS", "ALLOWED_SUBS"):
    os.environ.pop(_key, None)

import mcp_server  # noqa: E402


class _Token:
    def __init__(self, claims):
        self.claims = claims


class AllowlistTests(unittest.TestCase):
    def setUp(self):
        self._saved = {
            key: os.environ.get(key)
            for key in ("AUTHKIT_DOMAIN", "MCP_BASE_URL", "ALLOWED_EMAILS", "ALLOWED_SUBS")
        }

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _set_auth_env(self, emails="", subs=""):
        os.environ["AUTHKIT_DOMAIN"] = "https://example.authkit.app"
        os.environ["MCP_BASE_URL"] = "https://brain.example"
        os.environ["ALLOWED_EMAILS"] = emails
        os.environ["ALLOWED_SUBS"] = subs

    def test_empty_allowlist_refuses_to_start(self):
        self._set_auth_env()
        with self.assertRaises(SystemExit):
            mcp_server._build_auth()

    def test_denied_login_stays_denied(self):
        async def fake_verify(self, token):
            return _Token({"email": "stranger@example.com", "sub": "user_denied"})

        self._set_auth_env(emails="owner@example.com")
        with patch(
            "fastmcp.server.auth.providers.jwt.JWTVerifier.verify_token",
            fake_verify,
        ):
            provider = mcp_server._build_auth()
            denied = asyncio.run(provider.token_verifier.verify_token("denied-token"))
        self.assertIsNone(denied)

    def test_allowed_email_and_subject_pass(self):
        async def fake_verify(self, token):
            if token == "email-token":
                return _Token({"email": "Owner@example.com", "sub": "user_other"})
            return _Token({"sub": "user_allowed"})

        self._set_auth_env(emails="owner@example.com", subs="user_allowed")
        with patch(
            "fastmcp.server.auth.providers.jwt.JWTVerifier.verify_token",
            fake_verify,
        ):
            provider = mcp_server._build_auth()
            allowed_email = asyncio.run(provider.token_verifier.verify_token("email-token"))
            allowed_sub = asyncio.run(provider.token_verifier.verify_token("sub-token"))
        self.assertEqual(allowed_email.claims["email"], "Owner@example.com")
        self.assertEqual(allowed_sub.claims["sub"], "user_allowed")


if __name__ == "__main__":
    unittest.main()
