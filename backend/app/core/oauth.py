from fastapi import HTTPException, Request
from fastapi.openapi.models import OAuthFlowClientCredentials, OAuthFlows as OAuthFlowsModel
from fastapi.security import OAuth2
from fastapi.security.utils import get_authorization_scheme_param


API_SCOPES = {
    "contracts:read": "Read contract records and extracted clauses",
    "contracts:write": "Upload, process, or delete contracts",
    "reviews:read": "Read review results and findings",
    "reviews:create": "Create contract reviews",
    "playbooks:read": "Read active company playbooks",
}


class OAuth2ClientCredentials(OAuth2):
    def __init__(self, token_url: str) -> None:
        super().__init__(
            flows=OAuthFlowsModel(
                clientCredentials=OAuthFlowClientCredentials(tokenUrl=token_url, scopes=API_SCOPES)
            ),
            scheme_name="ApiClientCredentials",
            description="Machine-to-machine access using an API client ID and secret.",
            auto_error=False,
        )

    async def __call__(self, request: Request) -> str | None:
        authorization = request.headers.get("Authorization")
        if not authorization:
            return None
        scheme, token = get_authorization_scheme_param(authorization)
        if scheme.lower() != "bearer":
            raise HTTPException(status_code=401, detail="Bearer token required", headers={"WWW-Authenticate": "Bearer"})
        return token
