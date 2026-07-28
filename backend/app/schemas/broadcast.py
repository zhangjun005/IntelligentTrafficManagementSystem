"""
语音播报相关 Pydantic 模式
"""
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BroadcastBase(BaseModel):
    """播报基础模式"""
    intersection_id: str = Field(..., description="路口ID", max_length=50)
    text: str = Field(..., description="播报文本内容", max_length=500)
    volume: int = Field(80, ge=0, le=100, description="音量 0-100")
    repeat: int = Field(1, ge=1, le=10, description="重复次数")


class BroadcastCreate(BroadcastBase):
    """发送播报请求模式"""
    pass


class BroadcastUpdate(BaseModel):
    """更新播报状态模式"""
    status: Optional[str] = Field(None, description="状态")
    sent_at: Optional[datetime] = Field(None, description="发送时间")
    error_message: Optional[str] = Field(None, description="错误信息")


class BroadcastRecordResponse(BaseModel):
    """播报记录响应模式"""
    id: UUID
    intersection_id: str
    device_id: Optional[str] = None
    text: str
    volume: int
    repeat: int
    status: str
    sent_at: Optional[datetime] = None
    created_at: datetime
    created_by: Optional[str] = None
    error_message: Optional[str] = None
    command_id: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class BroadcastSendResponse(BaseModel):
    """发送播报响应模式"""
    success: bool
    record_id: Optional[UUID] = None
    device_id: Optional[str] = None
    message: str


class BroadcastHistoryResponse(BaseModel):
    """播报历史响应模式"""
    records: list[BroadcastRecordResponse]
    total: int
