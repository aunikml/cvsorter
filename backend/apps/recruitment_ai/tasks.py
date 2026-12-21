"""Celery tasks for asynchronous JD analysis and background candidate evaluation."""

import logging

from celery import shared_task

from apps.recruitment_ai.services.jd_analyzer import JDAnalyzerService
from apps.workspaces.models import RecruitmentWorkspace

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=1, default_retry_delay=10)
def analyze_workspace_jd_task(self, workspace_id: str, force: bool = False) -> dict:
    """Analyze and cache a RecruitmentWorkspace Job Description asynchronously."""
    workspace = RecruitmentWorkspace.objects.filter(
        pk=workspace_id, is_deleted=False
    ).first()
    if not workspace:
        return {"workspace_id": workspace_id, "status": "not_found"}

    analysis = JDAnalyzerService.get_or_analyze(workspace, force=force)
    logger.info(
        "Analyzed JD for workspace=%s model=%s criteria=%d",
        workspace_id,
        analysis.model_name,
        len(analysis.evaluation_criteria or []),
    )
    return {
        "workspace_id": workspace_id,
        "analysis_id": str(analysis.id),
        "model_name": analysis.model_name,
    }
