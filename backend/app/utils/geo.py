"""
地理计算工具

使用平面距离计算，适用于小范围区域（几十公里内）
"""
import math
from typing import List, Dict, Optional, Any


# 地球参数
METERS_PER_DEGREE_LAT = 111320.0  # 纬度方向：1度 ≈ 111.32公里


def get_meters_per_degree_lon(latitude: float) -> float:
    """
    获取指定纬度处经度1度对应的米数

    公式: 111320 * cos(纬度)

    Args:
        latitude: 纬度（度）

    Returns:
        经度1度对应的米数
    """
    lat_rad = math.radians(latitude)
    return METERS_PER_DEGREE_LAT * math.cos(lat_rad)


def calculate_distance_2d(
    lat1: float, lon1: float,
    lat2: float, lon2: float
) -> float:
    """
    使用平面距离公式计算两点间的距离

    适用于小范围区域（精度误差 < 0.1%）

    Args:
        lat1, lon1: 第一个点的纬度和经度
        lat2, lon2: 第二个点的纬度和经度

    Returns:
        距离（米）
    """
    # 计算该区域的平均纬度，用于经度距离换算
    avg_lat = (lat1 + lat2) / 2.0
    meters_per_lon = get_meters_per_degree_lon(avg_lat)

    # 计算差值
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    # 转换为米
    dy = delta_lat * METERS_PER_DEGREE_LAT
    dx = delta_lon * meters_per_lon

    # 平面距离
    return math.sqrt(dx * dx + dy * dy)


def calculate_road_length(coordinates: List[Dict[str, float]]) -> float:
    """
    根据道路坐标点序列计算总长度

    Args:
        coordinates: 坐标点列表，格式: [{"latitude": x, "longitude": y}, ...]

    Returns:
        道路总长度（米）
    """
    if not coordinates or len(coordinates) < 2:
        return 0.0

    total_length = 0.0

    for i in range(len(coordinates) - 1):
        p1 = coordinates[i]
        p2 = coordinates[i + 1]

        total_length += calculate_distance_2d(
            p1['latitude'], p1['longitude'],
            p2['latitude'], p2['longitude']
        )

    return total_length


def estimate_road_length_from_endpoints(
    start_lat: float, start_lon: float,
    end_lat: float, end_lon: float,
    road_factor: float = 1.3
) -> float:
    """
    根据道路两端点坐标估算道路长度

    适用于只有端点坐标，没有中间点的情况

    Args:
        start_lat, start_lon: 起点坐标
        end_lat, end_lon: 终点坐标
        road_factor: 道路弯曲系数（直线距离乘以此值得到估算长度）

    Returns:
        估算长度（米）
    """
    direct_distance = calculate_distance_2d(
        start_lat, start_lon,
        end_lat, end_lon
    )

    # 直线距离 × 弯曲系数 作为实际道路长度的估算
    return direct_distance * road_factor


def calculate_road_length_with_endpoints(
    coordinates: Optional[List[Dict[str, float]]],
    start_lat: Optional[float],
    start_lon: Optional[float],
    end_lat: Optional[float],
    end_lon: Optional[float]
) -> Optional[float]:
    """
    综合计算道路长度

    优先使用中间坐标点 + 端点坐标，如果不完整则只使用可用的端点估算

    Args:
        coordinates: 中间坐标点列表
        start_lat, start_lon: 起点路口坐标
        end_lat, end_lon: 终点路口坐标

    Returns:
        道路总长度（米），如果无法计算则返回 None
    """
    # 都没有，直接返回
    if not coordinates and not (start_lat and start_lon and end_lat and end_lon):
        return None

    # 没有中间点，使用端点估算
    if not coordinates:
        if start_lat and start_lon and end_lat and end_lon:
            return estimate_road_length_from_endpoints(
                start_lat, start_lon,
                end_lat, end_lon
            )
        return None

    # 构建完整坐标序列
    full_coords: List[Dict[str, float]] = []

    # 添加起点（如果提供了端点坐标）
    if start_lat is not None and start_lon is not None:
        full_coords.append({"latitude": start_lat, "longitude": start_lon})

    # 添加中间点（去重）
    for coord in coordinates:
        if not full_coords or (
            coord['latitude'] != full_coords[-1]['latitude'] or
            coord['longitude'] != full_coords[-1]['longitude']
        ):
            full_coords.append(coord)

    # 添加终点（如果提供了端点坐标）
    if end_lat is not None and end_lon is not None:
        # 检查终点是否与最后一个点重复
        if not full_coords or (
            end_lat != full_coords[-1]['latitude'] or
            end_lon != full_coords[-1]['longitude']
        ):
            full_coords.append({"latitude": end_lat, "longitude": end_lon})

    # 需要至少2个点才能计算长度
    if len(full_coords) < 2:
        # 尝试只用端点
        if start_lat and start_lon and end_lat and end_lon:
            return estimate_road_length_from_endpoints(
                start_lat, start_lon,
                end_lat, end_lon
            )
        return None

    return calculate_road_length(full_coords)


def calculate_road_length_auto(
    coordinates: Optional[List[Dict[str, float]]],
    start_intersection: Optional[Dict[str, Any]],
    end_intersection: Optional[Dict[str, Any]]
) -> Optional[float]:
    """
    自动计算道路长度（根据提供的数据智能选择计算方式）

    Args:
        coordinates: 道路中间坐标点列表
        start_intersection: 起点路口信息，包含 latitude 和 longitude
        end_intersection: 终点路口信息，包含 latitude 和 longitude

    Returns:
        道路总长度（米），如果无法计算则返回 None
    """
    start_lat = float(start_intersection['latitude']) if start_intersection and start_intersection.get('latitude') else None
    start_lon = float(start_intersection['longitude']) if start_intersection and start_intersection.get('longitude') else None
    end_lat = float(end_intersection['latitude']) if end_intersection and end_intersection.get('latitude') else None
    end_lon = float(end_intersection['longitude']) if end_intersection and end_intersection.get('longitude') else None

    return calculate_road_length_with_endpoints(
        coordinates=coordinates,
        start_lat=start_lat,
        start_lon=start_lon,
        end_lat=end_lat,
        end_lon=end_lon
    )
