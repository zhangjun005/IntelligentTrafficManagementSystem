"""Speech synthesis service."""
import re
from typing import Optional, Tuple

import httpx

from app.core.config import settings


class SpeechServiceError(RuntimeError):
    pass


class SophnetTTSService:
    SUPPORTED_VOICES = {
        "longjiqi",
        "longxiaoxia_v2",
        "longyumi_v2",
        "longanwen",
        "longanmin",
    }

    @property
    def enabled(self) -> bool:
        return bool(
            settings.TTS_ENABLED
            and (settings.TTS_API_KEY or settings.LLM_API_KEY)
            and settings.TTS_PROJECT_ID
            and settings.TTS_EASYLLM_ID
        )

    async def synthesize(
        self,
        text: str,
        voice: Optional[str] = None,
    ) -> Tuple[bytes, str]:
        clean_text = self._clean_text(text)
        if not self.enabled:
            raise SpeechServiceError("语音合成服务未配置")

        selected_voice = voice if voice in self.SUPPORTED_VOICES else settings.TTS_VOICE
        url = (
            f"{settings.TTS_BASE_URL.rstrip('/')}"
            f"/api/open-apis/projects/{settings.TTS_PROJECT_ID}"
            "/easyllms/voice/synthesize-audio"
        )
        payload = {
            "easyllm_id": settings.TTS_EASYLLM_ID,
            "text": [clean_text],
            "synthesis_param": {
                "model": settings.TTS_MODEL,
                "voice": selected_voice,
                "format": "MP3_22050HZ_MONO_256KBPS",
                "volume": 80,
                "speechRate": 1.05,
                "pitchRate": 1.0,
            },
        }
        headers = {
            "Authorization": f"Bearer {settings.TTS_API_KEY or settings.LLM_API_KEY}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=settings.TTS_TIMEOUT) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise SpeechServiceError("云端语音合成失败") from exc

        content_type = response.headers.get("content-type", "audio/mpeg").split(";", 1)[0]
        if not response.content or content_type == "application/json":
            raise SpeechServiceError("云端未返回有效音频")
        return response.content, content_type

    @staticmethod
    def _clean_text(text: str) -> str:
        text = re.sub(r"[`*_#>|]", "", text or "")
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            raise SpeechServiceError("播报内容为空")
        return text[: settings.TTS_MAX_TEXT_LENGTH]
