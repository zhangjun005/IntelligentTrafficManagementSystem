"""
数据验证工具
"""
import re
from typing import Optional, Tuple

from app.core.config import settings


class DataValidator:
    """
    数据验证器
    """

    @staticmethod
    def validate_license_plate(license_plate: str) -> Tuple[bool, Optional[str]]:
        """
        验证车牌号格式
        支持常见的中国车牌格式
        """
        if not license_plate or not isinstance(license_plate, str):
            return False, "车牌号不能为空"

        # 去除空格
        license_plate = license_plate.strip().upper()

        # 车牌号正则表达式 (简化的验证)
        # 支持: 普通车牌(豫A12345)、新能源车牌(豫A12345D)等格式
        pattern = r'^[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼使领][A-Z][A-Z0-9]{4,5}[A-Z]?$'

        if not re.match(pattern, license_plate):
            return False, "车牌号格式不正确"

        if len(license_plate) < 7 or len(license_plate) > 8:
            return False, "车牌号长度不正确"

        return True, None

    @staticmethod
    def validate_phone_number(phone: str) -> Tuple[bool, Optional[str]]:
        """
        验证手机号格式
        """
        if not phone:
            return True, None  # 手机号可以为空

        phone = phone.strip()

        # 中国手机号正则表达式
        pattern = r'^1[3-9]\d{9}$'

        if not re.match(pattern, phone):
            return False, "手机号格式不正确"

        return True, None

    @staticmethod
    def validate_coordinates(latitude: Optional[float], longitude: Optional[float]) -> Tuple[bool, Optional[str]]:
        """
        验证坐标格式
        """
        if latitude is None and longitude is None:
            return True, None  # 坐标可以为空

        if latitude is None or longitude is None:
            return False, "经纬度必须同时提供"

        if not (-90 <= latitude <= 90):
            return False, "纬度必须在-90到90之间"

        if not (-180 <= longitude <= 180):
            return False, "经度必须在-180到180之间"

        return True, None

    @staticmethod
    def validate_intersection_id(intersection_id: str) -> Tuple[bool, Optional[str]]:
        """
        验证路口ID格式
        """
        if not intersection_id or not isinstance(intersection_id, str):
            return False, "路口ID不能为空"

        # 路口ID格式: 字母数字下划线组合，不超过50字符
        if not re.match(r'^[a-zA-Z0-9_]{1,50}$', intersection_id):
            return False, "路口ID格式不正确，只能包含字母、数字和下划线，长度不超过50"

        return True, None

    @staticmethod
    def validate_road_id(road_id: str) -> Tuple[bool, Optional[str]]:
        """
        验证道路ID格式
        """
        if not road_id or not isinstance(road_id, str):
            return False, "道路ID不能为空"

        # 道路ID格式: 字母数字下划线组合，不超过50字符
        if not re.match(r'^[a-zA-Z0-9_]{1,50}$', road_id):
            return False, "道路ID格式不正确，只能包含字母、数字和下划线，长度不超过50"

        return True, None

    @staticmethod
    def validate_camera_id(camera_id: str) -> Tuple[bool, Optional[str]]:
        """
        验证摄像头ID格式
        """
        if not camera_id or not isinstance(camera_id, str):
            return False, "摄像头ID不能为空"

        # 摄像头ID格式: 字母数字下划线组合，不超过50字符
        if not re.match(r'^[a-zA-Z0-9_]{1,50}$', camera_id):
            return False, "摄像头ID格式不正确，只能包含字母、数字和下划线，长度不超过50"

        return True, None

    @staticmethod
    def validate_rtsp_url(rtsp_url: Optional[str]) -> Tuple[bool, Optional[str]]:
        """
        验证RTSP URL格式
        """
        if not rtsp_url:
            return True, None  # RTSP URL可以为空

        rtsp_url = rtsp_url.strip()

        # RTSP URL基本格式验证
        if not rtsp_url.startswith(('rtsp://', 'rtmp://')):
            return False, "RTSP URL必须以rtsp://或rtmp://开头"

        if len(rtsp_url) > 500:
            return False, "RTSP URL长度不能超过500字符"

        return True, None


# 便捷验证函数
def validate_vehicle_data(license_plate: str, phone: Optional[str] = None) -> Tuple[bool, Optional[str]]:
    """
    验证车辆数据
    """
    # 验证车牌号
    valid, error = DataValidator.validate_license_plate(license_plate)
    if not valid:
        return False, error

    # 验证手机号
    if phone:
        valid, error = DataValidator.validate_phone_number(phone)
        if not valid:
            return False, error

    return True, None


def validate_intersection_data(
    intersection_id: str,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None
) -> Tuple[bool, Optional[str]]:
    """
    验证路口数据
    """
    # 验证路口ID
    valid, error = DataValidator.validate_intersection_id(intersection_id)
    if not valid:
        return False, error

    # 验证坐标
    valid, error = DataValidator.validate_coordinates(latitude, longitude)
    if not valid:
        return False, error

    return True, None


def validate_road_data(
    road_id: str,
    start_intersection_id: Optional[str] = None,
    end_intersection_id: Optional[str] = None
) -> Tuple[bool, Optional[str]]:
    """
    验证道路数据
    """
    # 验证道路ID
    valid, error = DataValidator.validate_road_id(road_id)
    if not valid:
        return False, error

    # 验证关联路口ID
    if start_intersection_id:
        valid, error = DataValidator.validate_intersection_id(start_intersection_id)
        if not valid:
            return False, f"起始路口ID错误: {error}"

    if end_intersection_id:
        valid, error = DataValidator.validate_intersection_id(end_intersection_id)
        if not valid:
            return False, f"结束路口ID错误: {error}"

    return True, None


def validate_camera_data(
    camera_id: str,
    intersection_id: Optional[str] = None,
    road_id: Optional[str] = None,
    rtsp_url: Optional[str] = None
) -> Tuple[bool, Optional[str]]:
    """
    验证摄像头数据
    """
    # 验证摄像头ID
    valid, error = DataValidator.validate_camera_id(camera_id)
    if not valid:
        return False, error

    # 验证关联ID（至少要关联到一个路口或道路）
    if not intersection_id and not road_id:
        return False, "摄像头必须至少关联到一个路口或道路"

    if intersection_id:
        valid, error = DataValidator.validate_intersection_id(intersection_id)
        if not valid:
            return False, f"路口ID错误: {error}"

    if road_id:
        valid, error = DataValidator.validate_road_id(road_id)
        if not valid:
            return False, f"道路ID错误: {error}"

    # 验证RTSP URL
    if rtsp_url:
        valid, error = DataValidator.validate_rtsp_url(rtsp_url)
        if not valid:
            return False, error

    return True, None
