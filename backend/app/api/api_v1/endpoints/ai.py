"""
AI 智能决策系统 API 路由
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timedelta

from app.schemas.ai import (
    AIQueryRequest, AIQueryResponse,
    AIReportRequest, AIReportResponse,
    AISettingsResponse, AISpeechRequest, AIVoiceSettingsResponse
)
from app.services.llm_service import LLMService
from app.services.speech_service import SophnetTTSService, SpeechServiceError
from app.services.transcription_service import (
    SophnetASRService,
    SpeechRecognitionError,
)
from app.services.vision_service import SophnetVisionService, VisionServiceError
from app.core.deps import get_db
from app.core.config import settings

router = APIRouter(tags=["AI 智能助手"])


def get_llm_service() -> LLMService:
    return LLMService()


def get_tts_service() -> SophnetTTSService:
    return SophnetTTSService()


def get_asr_service() -> SophnetASRService:
    return SophnetASRService()


def get_vision_service() -> SophnetVisionService:
    return SophnetVisionService()


@router.post("/query", response_model=AIQueryResponse)
async def natural_language_query(
    request: AIQueryRequest,
    db: AsyncSession = Depends(get_db),
    llm_service: LLMService = Depends(get_llm_service)
):
    """
    🌐 自然语言交通查询

    支持的查询类型：
    - 交通状态查询："现在哪个路口最堵？"
    - 事故查询："有哪些事故在处理？"
    - 预测查询："预测一下今晚的交通情况"
    - 紧急车辆："有紧急车辆在附近吗？"
    - 综合分析："分析一下今天的交通状况"
    """
    result = await llm_service.query(
        user_query=request.query,
        intersection_id=request.intersection_id,
        db=db
    )

    return AIQueryResponse(
        answer=result["answer"],
        sources=result.get("sources"),
        usage=result.get("usage")
    )


@router.post("/voice-query", response_model=AIQueryResponse)
async def voice_query(
    request: AIQueryRequest,
    llm_service: LLMService = Depends(get_llm_service),
):
    result = await llm_service.query_brief(request.query)
    return AIQueryResponse(
        answer=result["answer"],
        sources=result.get("sources"),
        usage=result.get("usage"),
    )


@router.post("/report", response_model=AIReportResponse)
async def generate_traffic_report(
    request: AIReportRequest,
    db: AsyncSession = Depends(get_db),
    llm_service: LLMService = Depends(get_llm_service)
):
    """
    📊 生成交通分析报告

    支持的报告类型：
    - daily: 日报（指定日期或默认昨天）
    - weekly: 周报（本周或指定周）
    - monthly: 月报（本月或指定月）
    """
    today = datetime.now().date()
    if request.report_type == "daily":
        start = request.start_date or (today - timedelta(days=1)).isoformat()
        end = request.end_date or (today - timedelta(days=1)).isoformat()
    elif request.report_type == "weekly":
        start = request.start_date or (today - timedelta(days=7)).isoformat()
        end = request.end_date or today.isoformat()
    else:
        start = request.start_date or (today.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()
        end = request.end_date or today.isoformat()

    result = await llm_service.generate_report(
        report_type=request.report_type,
        intersection_id=request.intersection_id,
        start_date=start,
        end_date=end,
        include_forecast=request.include_forecast,
        db=db
    )

    return AIReportResponse(
        report=result["report"],
        report_type=result["report_type"],
        period=result["period"],
        summary=result.get("summary")
    )


@router.get("/settings", response_model=AISettingsResponse)
async def get_ai_settings(
    llm_service: LLMService = Depends(get_llm_service)
):
    """
    ⚙️ 获取 AI 功能配置信息
    """
    return AISettingsResponse(
        enabled=llm_service.enabled,
        model=llm_service.model if llm_service.enabled else None,
        capabilities=[
            "自然语言交通查询",
            "实时交通状态分析",
            "事故影响评估",
            "交通预测查询",
            "拥堵排名分析",
            "日报/周报/月报生成"
        ]
    )


@router.get("/voice/settings", response_model=AIVoiceSettingsResponse)
async def get_voice_settings(
    tts_service: SophnetTTSService = Depends(get_tts_service),
    asr_service: SophnetASRService = Depends(get_asr_service),
):
    return AIVoiceSettingsResponse(
        recognition="server" if asr_service.enabled else "browser",
        tts_enabled=tts_service.enabled,
        voice=settings.TTS_VOICE if tts_service.enabled else None,
    )


@router.post("/transcribe")
async def transcribe_speech(
    audio: UploadFile = File(...),
    asr_service: SophnetASRService = Depends(get_asr_service),
):
    try:
        content = await audio.read(SophnetASRService.MAX_AUDIO_BYTES + 1)
        if not content:
            raise HTTPException(status_code=400, detail="录音内容为空")
        if len(content) > SophnetASRService.MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="录音文件超过10MB")
        return await asr_service.transcribe(
            content,
            audio.filename or "recording.wav",
            audio.content_type or "audio/wav",
        )
    except SpeechRecognitionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        await audio.close()


@router.post("/speech")
async def synthesize_speech(
    request: AISpeechRequest,
    voice: str = "",
    tts_service: SophnetTTSService = Depends(get_tts_service)
):
    try:
        audio, content_type = await tts_service.synthesize(request.text, voice or None)
        return Response(
            content=audio,
            media_type=content_type,
            headers={"Cache-Control": "no-store"},
        )
    except SpeechServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/vision")
async def analyze_traffic_image(
    image: UploadFile = File(...),
    prompt: str = Form("请分析这张交通现场图片"),
    vision_service: SophnetVisionService = Depends(get_vision_service),
):
    try:
        content = await image.read(settings.VISION_MAX_IMAGE_SIZE + 1)
        return await vision_service.analyze(content, image.content_type or "", prompt)
    except VisionServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await image.close()
