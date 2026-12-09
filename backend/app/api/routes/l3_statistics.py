"""Statistics for the chairman: /api/l3/statistics (Level 3 only). The same figures as the administrator's."""

from fastapi import APIRouter, Depends

from app.api.deps import require_roles
from app.api.routes import admin_statistics
from app.schemas.statistics import StatisticsOut

router = APIRouter(prefix="/api/l3/statistics", tags=["l3"], dependencies=[Depends(require_roles("l3"))])
router.add_api_route("", admin_statistics.statistics, methods=["GET"], response_model=StatisticsOut)
