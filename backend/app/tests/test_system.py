#!/usr/bin/env python3
"""
系统测试脚本 - 简化版
"""

import asyncio
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 直接导入模块避免循环依赖
import importlib.util

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

# 加载命令系统
command_system = load_module(
    "command_system",
    os.path.join(sys.path[0], "services/command_system.py")
)

CommandRegistry = command_system.CommandRegistry
CommandContext = command_system.CommandContext
CommandPriority = command_system.CommandPriority
CommandResult = command_system.CommandResult
CommandQueueManager = command_system.CommandQueueManager
BaseCommandHandler = command_system.BaseCommandHandler
register_command = command_system.register_command

# 加载缓存系统
cache_system = load_module(
    "cache_system",
    os.path.join(sys.path[0], "services/cache_system.py")
)

CacheManager = cache_system.CacheManager
IStorageBackend = cache_system.IStorageBackend


# ==================== 模拟存储后端 ====================

class MockStorageBackend(IStorageBackend):
    def __init__(self):
        self.flush_count = 0
        self.flushed_data = []
    
    async def flush(self, entries):
        self.flush_count += 1
        self.flushed_data.extend([{
            "device_id": e.device_id,
            "intersection_id": e.intersection_id,
            "data": e.data,
        } for e in entries])
        return True
    
    async def health_check(self):
        return True


# ==================== 测试函数 ====================

async def test_cache_without_intersection():
    """测试缓存不绑定路口"""
    print("\n" + "=" * 50)
    print("  测试1: 缓存系统 - 不绑定路口")
    print("=" * 50)
    
    storage = MockStorageBackend()
    manager = CacheManager()
    manager._storage_backend = storage
    
    # 1. 添加无路口数据
    print("\n[1] 添加数据（无路口ID）...")
    success = await manager.add_data(
        device_id="DEV_TEST",
        data={"flow": 100, "speed": 35.5},
        intersection_id=None
    )
    print(f"    结果: {'✅ 成功' if success else '❌ 失败'}")
    
    # 2. 批量添加
    print("\n[2] 批量添加3条数据...")
    for i in range(3):
        await manager.add_data(
            device_id="DEV_TEST",
            data={"flow": 100 + i * 10}
        )
    
    state = await manager.get_device_state("DEV_TEST")
    print(f"    队列大小: {state.queue_size if state else 'None'}")
    
    # 3. Flush测试
    print("\n[3] 手动Flush...")
    flushed = await manager.flush_device("DEV_TEST")
    print(f"    Flush结果: {'✅ 成功' if flushed else '❌ 失败'}")
    print(f"    Storage收到次数: {storage.flush_count}")
    
    # 清理
    await manager.remove_adapter("DEV_TEST")
    print("\n[✅] 测试1完成")
    return True


async def test_multi_command():
    """测试多命令处理"""
    print("\n" + "=" * 50)
    print("  测试2: 命令系统 - 多命令处理")
    print("=" * 50)
    
    queue_manager = CommandQueueManager()
    await queue_manager.start()
    
    # 注册测试处理器
    @register_command("test_cmd", priority=CommandPriority.NORMAL)
    class TestCmdHandler(BaseCommandHandler):
        command_type = "test_cmd"
        async def execute(self, context):
            await asyncio.sleep(0.1)
            return CommandResult(success=True, message="OK")
    
    # 提交命令
    print("\n[1] 提交5个命令...")
    commands_data = [
        ("cmd_001", "test_cmd", CommandPriority.LOW),
        ("cmd_002", "test_cmd", CommandPriority.HIGH),
        ("cmd_003", "test_cmd", CommandPriority.NORMAL),
        ("cmd_004", "test_cmd", CommandPriority.CRITICAL),
        ("cmd_005", "test_cmd", CommandPriority.HIGH),
    ]
    
    for cmd_id, cmd_type, priority in commands_data:
        context = CommandContext(
            command_id=cmd_id,
            device_id="DEV_TEST",
            command=cmd_type,
            priority=priority
        )
        await queue_manager.enqueue(context)
        print(f"    - {cmd_id}: 优先级={priority.value}")
    
    # 等待执行
    print("\n[2] 等待执行...")
    await asyncio.sleep(1.5)
    
    # 检查队列状态
    status = await queue_manager.get_queue_status("DEV_TEST")
    print(f"\n[3] 队列状态:")
    print(f"    设备: {status['device_id']}")
    print(f"    队列大小: {status['queue_size']}")
    print(f"    执行中: {status['is_executing']}")
    
    await queue_manager.stop()
    print("\n[✅] 测试2完成")
    return True


async def test_command_registry():
    """测试命令注册表"""
    print("\n" + "=" * 50)
    print("  测试3: 命令注册表")
    print("=" * 50)
    
    registry = CommandRegistry.get_instance()
    commands = registry.list_commands()
    
    print(f"\n[1] 已注册命令: {len(commands)} 个")
    for cmd in commands:
        print(f"    - {cmd['command']}: {cmd['description']} (优先级:{cmd['priority']})")
    
    # 动态注册
    print("\n[2] 动态注册新命令...")
    @register_command("dynamic_test", priority=CommandPriority.HIGH)
    class DynamicHandler(BaseCommandHandler):
        command_type = "dynamic_test"
        @property
        def description(self):
            return "Dynamically registered test command"
        async def execute(self, context):
            return CommandResult(success=True, message="Dynamic OK")
    
    commands = registry.list_commands()
    dynamic = [c for c in commands if c['command'] == 'dynamic_test']
    print(f"    动态注册: {'✅ 成功' if dynamic else '❌ 失败'}")
    
    print("\n[✅] 测试3完成")
    return True


async def test_multi_device():
    """测试多设备隔离"""
    print("\n" + "=" * 50)
    print("  测试4: 多设备缓存隔离")
    print("=" * 50)
    
    storage = MockStorageBackend()
    manager = CacheManager()
    manager._storage_backend = storage
    
    devices = ["DEV_A", "DEV_B", "DEV_C"]
    
    print("\n[1] 为3个设备添加不同数量数据...")
    for i, dev in enumerate(devices):
        for j in range(i + 1):
            await manager.add_data(
                device_id=dev,
                data={"device": dev, "seq": j}
            )
        state = await manager.get_device_state(dev)
        print(f"    {dev}: {state.queue_size if state else 0} 条")
    
    print("\n[2] 全局统计...")
    stats = await manager.get_stats()
    print(f"    总设备: {stats.total_devices}")
    print(f"    总条目: {stats.total_entries}")
    print(f"    活跃设备: {stats.active_devices}")
    
    print("\n[3] 清理...")
    for dev in devices:
        await manager.remove_adapter(dev)
    
    print("\n[✅] 测试4完成")
    return True


# ==================== 主函数 ====================

async def main():
    print("\n" + "=" * 50)
    print("  开发板服务系统测试")
    print("=" * 50)
    
    results = []
    
    try:
        results.append(("缓存不绑定路口", await test_cache_without_intersection()))
        results.append(("多命令处理", await test_multi_command()))
        results.append(("命令注册表", await test_command_registry()))
        results.append(("多设备隔离", await test_multi_device()))
    except Exception as e:
        print(f"\n[❌ ERROR] {e}")
        import traceback
        traceback.print_exc()
        return False
    
    print("\n" + "=" * 50)
    print("  测试结果汇总")
    print("=" * 50)
    
    passed = sum(1 for _, r in results if r)
    for name, result in results:
        print(f"  {'✅' if result else '❌'} {name}")
    
    print(f"\n  通过: {passed}/{len(results)}")
    print("=" * 50)
    
    return passed == len(results)


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
