"""Sophnet speech recognition service."""
import asyncio
import json
from typing import Any, Dict

import httpx

from app.core.config import settings


class SpeechRecognitionError(RuntimeError):
    pass


class SophnetASRService:
    MAX_AUDIO_BYTES = 10 * 1024 * 1024

    @property
    def enabled(self) -> bool:
        return bool(settings.TTS_API_KEY or settings.LLM_API_KEY)

    async def transcribe(
        self,
        audio: bytes,
        filename: str = "recording.wav",
        content_type: str = "audio/wav",
    ) -> Dict[str, Any]:
        if not self.enabled:
            raise SpeechRecognitionError("语音识别服务未配置")
        if not audio:
            raise SpeechRecognitionError("录音内容为空")
        if len(audio) > self.MAX_AUDIO_BYTES:
            raise SpeechRecognitionError("录音文件超过10MB")

        url = (
            f"{settings.TTS_BASE_URL.rstrip('/')}"
            "/api/open-apis/projects/easyllms/speechtotext/transcriptions"
        )
        headers = {
            "Authorization": f"Bearer {settings.TTS_API_KEY or settings.LLM_API_KEY}"
        }
        params = {"speech_recognition_param": {"model": "Fun-ASR"}}
        files = {
            "audio_file": (filename, audio, content_type or "audio/wav"),
            "data": (None, json.dumps(params), "application/json"),
        }

        try:
            async with httpx.AsyncClient(timeout=settings.TTS_TIMEOUT) as client:
                response = await client.post(url, headers=headers, files=files)
                response.raise_for_status()
                result = response.json()
                task_id = result.get("taskId") or result.get("task_id")
                if not task_id:
                    raise SpeechRecognitionError("语音识别服务未返回任务ID")

                for _ in range(45):
                    response = await client.get(f"{url}/{task_id}", headers=headers)
                    response.raise_for_status()
                    result = response.json()
                    status = str(result.get("status", "")).lower()
                    if status in {"success", "succeeded"}:
                        text = self._extract_text(result)
                        if not text:
                            raise SpeechRecognitionError("没有识别到有效语音")
                        return {
                            "text": text,
                            "duration": result.get("audio_duration"),
                        }
                    if status in {"failed", "failure"}:
                        raise SpeechRecognitionError(
                            result.get("errorMsg") or "语音识别失败"
                        )
                    await asyncio.sleep(1)
        except SpeechRecognitionError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise SpeechRecognitionError("云端语音识别请求失败") from exc

        raise SpeechRecognitionError("语音识别超时")

    @staticmethod
    def _extract_text(result: Dict[str, Any]) -> str:
        if isinstance(result.get("result"), str):
            return result["result"].strip()

        texts = []
        for item in result.get("results") or []:
            for transcript in item.get("transcripts") or []:
                text = transcript.get("text")
                if text:
                    texts.append(str(text).strip())
        return "".join(texts)
