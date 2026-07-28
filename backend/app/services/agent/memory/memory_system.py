"""
Agent 记忆系统核心
三层记忆架构：短期记忆、长期记忆、知识图谱
"""
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
import json
import hashlib
import logging

import redis.asyncio as aioredis
from app.core.config import settings

logger = logging.getLogger(__name__)


class AgentMemory:
    """Agent 记忆管理系统 - 三层记忆架构"""

    def __init__(self):
        self._redis: Optional[aioredis.Redis] = None
        self.short_term_max = 20  # 短期记忆最大条数
        self.session_ttl = 3600 * 24 * 7  # 会话记忆保留 7 天
        self.pattern_ttl = 3600 * 24 * 90  # 模式记忆保留 90 天

    async def get_redis(self) -> aioredis.Redis:
        """获取或创建 Redis 连接"""
        if self._redis is None:
            self._redis = await aioredis.from_url(
                settings.REDIS_URI,
                encoding="utf-8",
                decode_responses=False
            )
        return self._redis

    async def close(self):
        """关闭 Redis 连接"""
        if self._redis:
            await self._redis.close()
            self._redis = None

    # ==================== 短期记忆（会话上下文） ====================

    async def add_conversation(
        self,
        session_id: str,
        role: str,
        content: str,
        metadata: Dict = None
    ):
        """添加对话到短期记忆"""
        entry = {
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {}
        }
        key = f"memory:short:{session_id}"
        
        try:
            redis = await self.get_redis()
            await redis.lpush(key, json.dumps(entry, ensure_ascii=False))
            await redis.ltrim(key, 0, self.short_term_max - 1)
            await redis.expire(key, self.session_ttl)
            
            # 记录活跃会话
            await redis.sadd("memory:active_sessions", session_id)
            await redis.expire("memory:active_sessions", self.session_ttl)
        except Exception as e:
            logger.error(f"Failed to add conversation to memory: {e}")

    async def get_conversation_context(
        self,
        session_id: str,
        limit: int = 10
    ) -> str:
        """获取对话上下文用于 LLM"""
        try:
            redis = await self.get_redis()
            key = f"memory:short:{session_id}"
            entries = await redis.lrange(key, 0, limit - 1)
            
            if not entries:
                return ""
            
            formatted = []
            for e in entries:
                entry_str = e.decode() if isinstance(e, bytes) else e
                entry = json.loads(entry_str)
                formatted.append(f"{entry['role']}: {entry['content']}")
            return "\n".join(formatted)
        except Exception as e:
            logger.error(f"Failed to get conversation context: {e}")
            return ""

    async def get_conversation_history(
        self,
        session_id: str,
        limit: int = 20
    ) -> List[Dict]:
        """获取对话历史记录"""
        try:
            redis = await self.get_redis()
            key = f"memory:short:{session_id}"
            entries = await redis.lrange(key, 0, limit - 1)
            result = []
            for e in entries:
                entry_str = e.decode() if isinstance(e, bytes) else e
                result.append(json.loads(entry_str))
            return result
        except Exception as e:
            logger.error(f"Failed to get conversation history: {e}")
            return []

    async def get_last_interactions(
        self,
        session_id: str,
        n: int = 5
    ) -> List[Dict]:
        """获取最近 N 次交互"""
        history = await self.get_conversation_history(session_id, n)
        return history[:n]

    async def clear_session_memory(self, session_id: str):
        """清除会话记忆"""
        try:
            redis = await self.get_redis()
            key = f"memory:short:{session_id}"
            await redis.delete(key)
            await redis.srem("memory:active_sessions", session_id)
        except Exception as e:
            logger.error(f"Failed to clear session memory: {e}")

    async def get_active_sessions(self) -> List[str]:
        """获取所有活跃会话"""
        try:
            redis = await self.get_redis()
            sessions = await redis.smembers("memory:active_sessions")
            return [s.decode() if isinstance(s, bytes) else s for s in sessions] if sessions else []
        except Exception as e:
            logger.error(f"Failed to get active sessions: {e}")
            return []

    # ==================== 长期记忆（成功模式） ====================

    async def save_successful_pattern(
        self,
        pattern_type: str,
        problem_context: Dict,
        solution: Dict,
        success_metrics: Dict = None
    ):
        """保存成功的解决方案模式"""
        try:
            redis = await self.get_redis()
            pattern_hash = hashlib.md5(
                json.dumps(problem_context, sort_keys=True).encode()
            ).hexdigest()[:8]

            key = f"memory:pattern:{pattern_type}:{pattern_hash}"
            data = {
                "problem_context": problem_context,
                "solution": solution,
                "success_metrics": success_metrics or {},
                "success_count": 1,
                "first_used": datetime.now().isoformat(),
                "last_used": datetime.now().isoformat()
            }

            await redis.setex(key, self.pattern_ttl, json.dumps(data, ensure_ascii=False))
            await redis.sadd(f"memory:patterns:{pattern_type}", pattern_hash)

        except Exception as e:
            logger.error(f"Failed to save pattern: {e}")

    async def increment_pattern_success(self, pattern_type: str, pattern_hash: str):
        """增加模式使用成功次数"""
        try:
            redis = await self.get_redis()
            key = f"memory:pattern:{pattern_type}:{pattern_hash}"
            data = await redis.get(key)
            if data:
                data_str = data.decode() if isinstance(data, bytes) else data
                pattern = json.loads(data_str)
                pattern["success_count"] += 1
                pattern["last_used"] = datetime.now().isoformat()
                await redis.setex(key, self.pattern_ttl, json.dumps(pattern, ensure_ascii=False))
        except Exception as e:
            logger.error(f"Failed to increment pattern success: {e}")

    async def find_similar_patterns(
        self,
        pattern_type: str,
        current_context: Dict,
        top_k: int = 3
    ) -> List[Dict]:
        """查找相似的历史问题和解决方案"""
        try:
            redis = await self.get_redis()
            pattern_hashes = await redis.smembers(f"memory:patterns:{pattern_type}")
            if not pattern_hashes:
                return []

            patterns = []
            for ph in pattern_hashes:
                ph_str = ph.decode() if isinstance(ph, bytes) else ph
                key = f"memory:pattern:{pattern_type}:{ph_str}"
                data = await redis.get(key)
                if data:
                    data_str = data.decode() if isinstance(data, bytes) else data
                    pattern = json.loads(data_str)
                    similarity = self._calculate_similarity(
                        current_context,
                        pattern.get("problem_context", {})
                    )
                    patterns.append({
                        **pattern,
                        "similarity": similarity,
                        "pattern_hash": ph_str
                    })

            patterns.sort(key=lambda x: x["similarity"], reverse=True)
            return patterns[:top_k]
        except Exception as e:
            logger.error(f"Failed to find similar patterns: {e}")
            return []

    async def get_pattern_stats(self, pattern_type: str = None) -> Dict[str, Any]:
        """获取模式统计信息"""
        try:
            redis = await self.get_redis()
            stats = {
                "total_patterns": 0,
                "pattern_types": {}
            }
            
            pattern_keys = []
            if pattern_type:
                pattern_keys = [pattern_type]
            else:
                async for key in redis.scan_iter("memory:patterns:*"):
                    key_str = key.decode() if isinstance(key, bytes) else key
                    if not key_str.endswith(":meta"):
                        pt = key_str.replace("memory:patterns:", "")
                        pattern_keys.append(pt)
            
            for pt in pattern_keys:
                hashes = await redis.smembers(f"memory:patterns:{pt}")
                count = len(hashes) if hashes else 0
                stats["pattern_types"][pt] = count
                stats["total_patterns"] += count
                
            return stats
        except Exception as e:
            logger.error(f"Failed to get pattern stats: {e}")
            return {"total_patterns": 0, "pattern_types": {}}

    # ==================== 知识图谱 ====================

    async def update_knowledge_graph(
        self,
        entity: str,
        relation: str,
        target: str,
        weight: float = 1.0
    ):
        """更新知识图谱关系"""
        try:
            redis = await self.get_redis()
            # 实体 -> 关系 -> 目标
            await redis.sadd(f"kg:entity:{entity}", f"{relation}:{target}:{weight}")
            # 目标 -> 反向关系
            await redis.sadd(f"kg:target:{target}", f"reverse_{relation}:{entity}")
        except Exception as e:
            logger.error(f"Failed to update knowledge graph: {e}")

    async def update_intersection_relations(
        self,
        intersection_id: str,
        neighbors: List[str],
        relation_type: str = "adjacent_to"
    ):
        """更新路口关系"""
        for neighbor in neighbors:
            await self.update_knowledge_graph(
                entity=intersection_id,
                relation=relation_type,
                target=neighbor,
                weight=1.0
            )

    async def query_knowledge_graph(
        self,
        entity: str,
        relation: str = None
    ) -> List[Dict[str, Any]]:
        """查询知识图谱"""
        try:
            redis = await self.get_redis()
            results = []
            relations = await redis.smembers(f"kg:entity:{entity}")
            
            if not relations:
                return []
                
            for r in relations:
                r_str = r.decode() if isinstance(r, bytes) else r
                parts = r_str.split(":")
                if len(parts) >= 2:
                    rel = parts[0]
                    tgt = parts[1]
                    weight = float(parts[2]) if len(parts) > 2 else 1.0

                    if relation is None or rel == relation:
                        results.append({
                            "entity": entity,
                            "relation": rel,
                            "target": tgt,
                            "weight": weight
                        })

            return results
        except Exception as e:
            logger.error(f"Failed to query knowledge graph: {e}")
            return []

    async def find_connected_entities(
        self,
        entity: str,
        depth: int = 2
    ) -> Dict[str, List]:
        """查找关联实体（支持多跳）"""
        try:
            redis = await self.get_redis()
            visited = {entity}
            current_level = {entity}
            graph = {}

            for _ in range(depth):
                next_level = set()
                for e in current_level:
                    connections = await self.query_knowledge_graph(e)
                    graph[e] = connections
                    for conn in connections:
                        target = conn["target"]
                        if target not in visited:
                            next_level.add(target)
                            visited.add(target)
                current_level = next_level

            return graph
        except Exception as e:
            logger.error(f"Failed to find connected entities: {e}")
            return {}

    async def get_intersection_network(self, intersection_id: str) -> Dict[str, Any]:
        """获取路口的完整网络信息"""
        connected = await self.find_connected_entities(intersection_id, depth=2)
        
        return {
            "intersection_id": intersection_id,
            "network": connected,
            "neighbors_count": len(connected.get(intersection_id, []))
        }

    # ==================== 记忆摘要 ====================

    async def create_memory_summary(
        self,
        session_id: str,
        force: bool = False
    ) -> Optional[str]:
        """为会话创建记忆摘要"""
        try:
            redis = await self.get_redis()
            key = f"memory:summary:{session_id}"
            existing = await redis.get(key)

            if existing and not force:
                return existing.decode() if isinstance(existing, bytes) else existing

            context = await self.get_conversation_context(session_id, limit=20)
            if not context:
                return None

            summary = f"会话摘要（生成于 {datetime.now().strftime('%Y-%m-%d %H:%M')}）"
            if len(context) > 500:
                summary += f"\n\n最近的对话：\n{context[-500:]}"
            else:
                summary += f"\n\n{context}"

            await redis.setex(key, timedelta(days=7), summary)
            return summary
        except Exception as e:
            logger.error(f"Failed to create memory summary: {e}")
            return None

    async def get_or_create_context(
        self,
        session_id: str
    ) -> str:
        """获取或创建会话上下文"""
        try:
            redis = await self.get_redis()
            # 1. 尝试获取摘要
            summary_key = f"memory:summary:{session_id}"
            summary = await redis.get(summary_key)
            if summary:
                summary = summary.decode() if isinstance(summary, bytes) else summary

            # 2. 获取最近对话
            recent = await self.get_conversation_context(session_id, limit=10)

            if summary:
                return f"{summary}\n\n最近对话:\n{recent}"
            return recent
        except Exception as e:
            logger.error(f"Failed to get/create context: {e}")
            return ""

    # ==================== 辅助方法 ====================

    def _calculate_similarity(
        self,
        context1: Dict,
        context2: Dict,
        threshold: float = 0.6
    ) -> float:
        """简单相似度计算"""
        if not context1 or not context2:
            return 0.0

        common_keys = set(context1.keys()) & set(context2.keys())
        if not common_keys:
            return 0.0

        matches = sum(
            1 for k in common_keys
            if context1[k] == context2[k]
        )
        return matches / max(len(context1), len(context2))

    async def init_default_knowledge(self):
        """初始化默认知识图谱"""
        default_intersections = [
            ("intersection_001", ["intersection_002", "intersection_003"], "相邻路口"),
            ("intersection_002", ["intersection_001", "intersection_004"], "相邻路口"),
            ("intersection_003", ["intersection_001", "intersection_005"], "相邻路口"),
            ("intersection_004", ["intersection_002", "intersection_006"], "相邻路口"),
            ("intersection_005", ["intersection_003", "intersection_006"], "相邻路口"),
            ("intersection_006", ["intersection_004", "intersection_005"], "相邻路口"),
        ]
        
        for intersection_id, neighbors, relation in default_intersections:
            await self.update_intersection_relations(intersection_id, neighbors, relation)


# 全局记忆实例
_agent_memory: Optional[AgentMemory] = None


def get_agent_memory() -> AgentMemory:
    """获取全局 Agent 记忆实例"""
    global _agent_memory
    if _agent_memory is None:
        _agent_memory = AgentMemory()
    return _agent_memory
