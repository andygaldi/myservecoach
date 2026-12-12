from fastapi import APIRouter, HTTPException
from app.engine.pros import UnknownPro
from app.engine.context import ServeContext
from app.models import AnalyzeRequest, AnalyzeResponse
from app.engine.scoring import UnknownGoalRuleId, score_segment

router = APIRouter()


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    try:
        return score_segment(
            request.frames,
            request.detections,
            goal_rule_id=request.goal_rule_id,
            context=ServeContext(view=request.view, swing=request.swing, pro=request.pro_id),
        )
    except (UnknownGoalRuleId, UnknownPro) as e:
        raise HTTPException(400, str(e))
