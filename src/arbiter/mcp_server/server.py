import html
import logging
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_access_token
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from arbiter.controllers.processdata import checkEligibilityFromText
from arbiter.mcp_server.auth import ArbiterOAuthProvider, check_credentials

log = logging.getLogger(__name__)

EXPIRED_LINK = "This sign-in link has expired. Reconnect from Claude."

LOGIN_PAGE = Path(__file__).resolve().parents[3] / "static" / "login.html"

auth = ArbiterOAuthProvider()
mcp = FastMCP(
    "arbiter",
    auth=auth,
    instructions=(
        "Arbiter checks whether a loan applicant is eligible. Deterministic rules "
        "decide; report the result as given, do not override or second-guess it."
    ),
)


def render_login(request_id: str, error: str = "", status_code: int = 200) -> HTMLResponse:
    page = LOGIN_PAGE.read_text()
    page = page.replace("{{request_id}}", html.escape(request_id))
    page = page.replace("{{error}}", html.escape(error))
    return HTMLResponse(page, status_code=status_code)


@mcp.custom_route("/login", methods=["GET", "POST"], include_in_schema=False)
async def login(request: Request) -> Response:
    if request.method == "GET":
        request_id = request.query_params.get("request_id", "")
        if not auth.has_pending_login(request_id):
            return HTMLResponse(EXPIRED_LINK, status_code=400)
        return render_login(request_id)

    form = await request.form()
    request_id = str(form.get("request_id", ""))
    if not auth.has_pending_login(request_id):
        return HTMLResponse(EXPIRED_LINK, status_code=400)

    email = str(form.get("email", ""))
    if not check_credentials(email, str(form.get("password", ""))):
        return render_login(request_id, "Wrong email or password.", status_code=401)

    log.info("mcp login succeeded for %s", email)
    # 302 so the browser follows with a GET back to Claude's local callback
    return RedirectResponse(auth.complete_login(request_id, email.strip().lower()), status_code=302)


def caller_email() -> str | None:
    token = get_access_token()
    return token.subject if token else None


@mcp.tool(annotations={"readOnlyHint": True})
def check_eligibility(document_text: str) -> dict:
    """Check whether a loan applicant is eligible, from the text of their loan application.

    Pass the full document text (applicant name, PAN, loan amount, purpose, tenure,
    monthly income, employer, liabilities table). Nothing is saved, so the same
    document can be checked any number of times.

    Returns "eligible": "yes" (APPROVED), "conditional" (CONDITIONAL), "no" (DENIED),
    or "needs_review" when required fields are missing, plus the confidence and
    every rule that passed or failed.
    """
    log.info("check_eligibility called by %s", caller_email())
    return checkEligibilityFromText(document_text)
