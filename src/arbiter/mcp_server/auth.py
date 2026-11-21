import secrets
import time

from fastmcp.server.auth.providers.in_memory import InMemoryOAuthProvider
from mcp.server.auth.provider import (
    AuthorizationCode,
    AuthorizationParams,
    RefreshToken,
    construct_redirect_uri,
)
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from arbiter.config import settings

AUTH_CODE_TTL_SECONDS = 5 * 60
LOGIN_REQUEST_TTL_SECONDS = 10 * 60


def check_credentials(email: str, password: str) -> bool:
    # Empty config means nobody can log in, never "anything goes"
    if not settings.mcp_login_email or not settings.mcp_login_password:
        return False
    # compare_digest so a wrong guess takes the same time as a near-miss
    email_ok = secrets.compare_digest(email.strip().lower(), settings.mcp_login_email.lower())
    password_ok = secrets.compare_digest(password, settings.mcp_login_password)
    return email_ok and password_ok


class ArbiterOAuthProvider(InMemoryOAuthProvider):
    """Arbiter acts as its own authorization server, like Google does for "Sign in with Google".

    Claude Code is the OAuth client: it registers itself, sends the user to
    /authorize, and swaps the returned code for tokens at /token. The only step
    we change is /authorize — instead of handing out a code straight away, it
    parks the request and sends the browser to our email/password page first.

    Everything is in memory, so restarting the app means Claude logs in again.
    """

    def __init__(self):
        super().__init__(
            base_url=settings.mcp_base_url,
            client_registration_options=ClientRegistrationOptions(enabled=True),
            revocation_options=RevocationOptions(enabled=True),
        )
        # request_id -> (client, params, created_at), waiting on the login form
        self.pending_logins: dict[
            str, tuple[OAuthClientInformationFull, AuthorizationParams, float]
        ] = {}
        # refresh token -> email, so a refreshed access token keeps its owner
        self.refresh_subjects: dict[str, str] = {}

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        request_id = secrets.token_urlsafe(32)
        self.pending_logins[request_id] = (client, params, time.time())
        return f"{settings.mcp_base_url}/login?request_id={request_id}"

    def has_pending_login(self, request_id: str) -> bool:
        pending = self.pending_logins.get(request_id)
        if pending is None:
            return False
        if pending[2] + LOGIN_REQUEST_TTL_SECONDS < time.time():
            del self.pending_logins[request_id]
            return False
        return True

    def complete_login(self, request_id: str, email: str) -> str:
        """Issue the auth code after a successful login; returns Claude's redirect URL."""
        client, params, _ = self.pending_logins.pop(request_id)
        code = secrets.token_urlsafe(32)
        self.auth_codes[code] = AuthorizationCode(
            code=code,
            client_id=client.client_id,
            redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            scopes=params.scopes or [],
            expires_at=time.time() + AUTH_CODE_TTL_SECONDS,
            code_challenge=params.code_challenge,
            resource=params.resource,
            subject=email,
        )
        return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state)

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        token = await super().exchange_authorization_code(client, authorization_code)
        self._attach_subject(token, authorization_code.subject)
        return token

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        subject = self.refresh_subjects.pop(refresh_token.token, None)
        token = await super().exchange_refresh_token(client, refresh_token, scopes)
        self._attach_subject(token, subject)
        return token

    def _attach_subject(self, token: OAuthToken, subject: str | None):
        # The parent class builds the token without an owner; stamp the email on
        # so tools can read who is calling via get_access_token().subject
        self.access_tokens[token.access_token].subject = subject
        if token.refresh_token and subject:
            self.refresh_subjects[token.refresh_token] = subject
