import os

from authlib.integrations.starlette_client import OAuth

ADMIN_GITHUB_ID = int(os.environ["ADMIN_GITHUB_ID"])
REDIRECT_URI = os.environ["GITHUB_REDIRECT_URI"]
SESSION_SECRET = os.environ["SESSION_SECRET"]

oauth = OAuth()
oauth.register(
    name="github",
    client_id=os.environ["GITHUB_CLIENT_ID"],
    client_secret=os.environ["GITHUB_CLIENT_SECRET"],
    access_token_url="https://github.com/login/oauth/access_token",
    authorize_url="https://github.com/login/oauth/authorize",
    api_base_url="https://api.github.com/",
    # kein Scope: GET /user liefert die öffentliche ID auch ohne, mehr braucht der Login nicht
    client_kwargs={"code_challenge_method": "S256"},
)
