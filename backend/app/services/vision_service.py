"""Traffic image analysis service."""
import asyncio
import base64
from typing import Any, Dict

from app.core.config import settings


class VisionServiceError(RuntimeError):
    pass


class SophnetVisionService:
    ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}

    @property
    def enabled(self) -> bool:
        return bool(settings.VISION_ENABLED and settings.LLM_API_KEY and settings.VISION_MODEL)

    async def analyze(self, image: bytes, content_type: str, prompt: str) -> Dict[str, Any]:
        if not self.enabled:
            raise VisionServiceError("视觉分析服务未配置")
        if content_type not in self.ALLOWED_TYPES:
            raise VisionServiceError("仅支持JPEG、PNG和WebP图片")
        if not image or len(image) > settings.VISION_MAX_IMAGE_SIZE:
            raise VisionServiceError("图片为空或超过8MB")

        from openai import OpenAI

        data_url = f"data:{content_type};base64,{base64.b64encode(image).decode('ascii')}"
        user_prompt = (prompt or "请分析这张交通现场图片").strip()[:500]
        messages = [
            {
                "role": "system",
                "content": (
                    "你是智能交通视觉分析助手。请基于图片识别车辆、拥堵、事故风险、"
                    "道路异常和信号状态。看不清时直接说明，不得编造车牌或人数。回答使用中文。"
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]

        try:
            client = OpenAI(
                api_key=settings.LLM_API_KEY,
                base_url=settings.LLM_BASE_URL,
                timeout=settings.VISION_TIMEOUT,
            )
            response = await asyncio.to_thread(
                client.chat.completions.create,
                model=settings.VISION_MODEL,
                messages=messages,
                max_tokens=1024,
                temperature=0.2,
            )
        except Exception as exc:
            raise VisionServiceError("云端视觉分析失败") from exc

        answer = response.choices[0].message.content
        if not answer:
            raise VisionServiceError("视觉模型未返回结果")
        usage = response.usage
        return {
            "answer": answer,
            "model": settings.VISION_MODEL,
            "sources": ["uploaded_image", settings.VISION_MODEL],
            "usage": {
                "input_tokens": usage.prompt_tokens if usage else 0,
                "output_tokens": usage.completion_tokens if usage else 0,
            },
        }
