#!/usr/bin/env python3
"""
测试缓存按路口正确写入
"""

import asyncio
import sys
import os
from datetime import datetime
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 独立加载模块
import importlib.util

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

cache_system = load_module(
    "cache_system",
    os.path.join(sys.path[0], "services/cache_system.py")
)

IStorageBackend = cache_system.IStorageBackend
CacheManager = cache_system.CacheManager
CacheEntry = cache_system.CacheEntry


@dataclass
class TestCacheEntry:
    device_id: str
    intersection_id: Optional[str]
    data: Dict
    timestamp: datetime = field(default_factory=datetime.now)


class TestStorageBackend:
    """
    测试用存储后端
    
    验证数据是否按路口正确分组写入。
    """
    
    def __init__(self):
        self.written_groups: Dict[str, List[Dict]] = defaultdict(list)
        self.flush_count = 0
    
    async def flush(self, entries) -> bool:
        """验证路口分组"""
        if not entries:
            return True
        
        self.flush_count += 1
        
        # 按路口分组
        by_intersection = defaultdict(list)
        for entry in entries:
            int_id = entry.intersection_id or "_no_intersection"
            by_intersection[int_id].append({
                "device_id": entry.device_id,
                "intersection_id": entry.intersection_id,
                "flow": entry.data.get("flow", 0),
                "timestamp": entry.timestamp.isoformat()
            })
        
        # 存储
        for int_id, items in by_intersection.items():
            self.written_groups[int_id].extend(items)
        
        print(f"\n  [Flush #{self.flush_count}] 写入 {len(entries)} 条数据:")
        for int_id, items in by_intersection.items():
            print(f"    路口 {int_id}: {len(items)} 条")
        
        return True
    
    async def health_check(self) -> bool:
        return True


async def test_intersection_grouping():
    """测试路口分组写入"""
    print("\n" + "=" * 50)
    print("  测试: 缓存按路口正确写入")
    print("=" * 50)
    
    storage = TestStorageBackend()
    manager = CacheManager()
    manager._storage_backend = storage
    
    # 场景: 一个设备管理 3 个路口
    device_id = "DEV_001"
    intersections = ["INT_001", "INT_002", "INT_003"]
    
    print("\n[1] 添加数据（每个路口 5 条）...")
    
    for int_id in intersections:
        for i in range(5):
            await manager.add_data(
                device_id=device_id,
                intersection_id=int_id,
                data={
                    "flow": 100 + i * 10,
                    "speed": 30 + i,
                    "device": device_id
                }
            )
    
    print(f"    已添加: 3 路口 x 5 条 = 15 条")
    
    # 获取状态
    state = manager.get_device_state(device_id)
    print(f"\n[2] 缓存状态:")
    print(f"    队列大小: {state.queue_size if state else 0}")
    
    # 手动 flush
    print("\n[3] 执行 Flush...")
    await manager.flush_device(device_id)
    
    # 验证结果
    print("\n[4] 验证写入结果:")
    
    # 检查分组
    passed = True
    for int_id in intersections:
        count = len(storage.written_groups[int_id])
        expected = 5
        status = "✅" if count == expected else "❌"
        print(f"    路口 {int_id}: {count} 条 (期望 {expected}) {status}")
        if count != expected:
            passed = False
    
    # 检查无路口数据
    no_int_count = len(storage.written_groups.get("_no_intersection", []))
    print(f"    无路口数据: {no_int_count} 条 (期望 0)")
    if no_int_count != 0:
        passed = False
    
    print("\n[5] 汇总:")
    total_written = sum(len(v) for v in storage.written_groups.values())
    print(f"    总写入: {total_written} 条")
    print(f"    路口数: {len(storage.written_groups)}")
    
    # 清理
    await manager.remove_adapter(device_id)
    
    print("\n" + ("✅ 测试通过!" if passed else "❌ 测试失败!"))
    return passed


async def test_mixed_intersection():
    """测试混合路口和无路口数据"""
    print("\n" + "=" * 50)
    print("  测试: 混合路口/无路口数据")
    print("=" * 50)
    
    storage = TestStorageBackend()
    manager = CacheManager()
    manager._storage_backend = storage
    
    print("\n[1] 添加混合数据...")
    
    # 有路口的数据
    await manager.add_data("DEV_A", {"flow": 100}, "INT_001")
    await manager.add_data("DEV_A", {"flow": 110}, "INT_001")
    await manager.add_data("DEV_A", {"flow": 200}, "INT_002")
    
    # 无路口的数据
    await manager.add_data("DEV_A", {"flow": 999}, None)
    await manager.add_data("DEV_A", {"flow": 888}, None)
    
    print("    有路口: 3 条, 无路口: 2 条")
    
    # Flush
    print("\n[2] Flush...")
    await manager.flush_device("DEV_A")
    
    # 验证
    print("\n[3] 验证:")
    print(f"    INT_001: {len(storage.written_groups['INT_001'])} 条")
    print(f"    INT_002: {len(storage.written_groups['INT_002'])} 条")
    print(f"    无路口: {len(storage.written_groups['_no_intersection'])} 条")
    
    passed = (
        len(storage.written_groups['INT_001']) == 2 and
        len(storage.written_groups['INT_002']) == 1 and
        len(storage.written_groups['_no_intersection']) == 2
    )
    
    print("\n" + ("✅ 测试通过!" if passed else "❌ 测试失败!"))
    return passed


async def main():
    print("\n" + "=" * 50)
    print("  缓存路口分组测试")
    print("=" * 50)
    
    results = []
    results.append(("路口分组写入", await test_intersection_grouping()))
    results.append(("混合数据", await test_mixed_intersection()))
    
    print("\n" + "=" * 50)
    print("  结果汇总")
    print("=" * 50)
    for name, passed in results:
        print(f"  {'✅' if passed else '❌'} {name}")
    
    return all(results for _, results in results)


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
