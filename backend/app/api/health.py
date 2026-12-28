from fastapi import APIRouter, Response

from app.api.deps import AdminUser
from app.schemas.health import ReadyResponse
from app.services import readiness

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    """Liveness probe: the process is up. Does not touch MongoDB."""
    return {"status": "ok"}


@router.get("/ready", response_model=ReadyResponse, responses={503: {"model": ReadyResponse}})
def ready(_: AdminUser, response: Response) -> ReadyResponse:
    """API-53, admin only: MongoDB, semantic model and worker readiness. 503 if a part is down."""
    report = readiness.check()
    if not readiness.is_ready(report):
        response.status_code = 503
    return report
