-- Agent V3 数据库初始化 SQL
-- 执行方式: docker exec -i backend-db-1 psql -U traffic_user -d traffic_db < init_agent_v3.sql

-- 1. agent_sessions 表
CREATE TABLE IF NOT EXISTS agent_sessions (
    id VARCHAR(50) PRIMARY KEY,
    trigger_type VARCHAR(20) NOT NULL,
    priority INT DEFAULT 5,
    intersection_id VARCHAR(50),
    user_query TEXT,
    auto_prompt TEXT,
    status VARCHAR(20) DEFAULT 'running',
    started_at TIMESTAMP DEFAULT NOW(),
    finished_at TIMESTAMP,
    duration_ms INT,
    steps_total INT DEFAULT 0,
    tokens_used INT DEFAULT 0,
    summary TEXT,
    error_message TEXT,
    session_metadata JSONB
);
CREATE INDEX IF NOT EXISTS idx_agent_sessions_started ON agent_sessions(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_agent_sessions_trigger ON agent_sessions(trigger_type, started_at DESC);

-- 2. agent_reports 表
CREATE TABLE IF NOT EXISTS agent_reports (
    id VARCHAR(50) PRIMARY KEY,
    scope VARCHAR(10) NOT NULL,
    intersection_id VARCHAR(50),
    report_date DATE NOT NULL,
    markdown_path VARCHAR(255) NOT NULL,
    html_preview TEXT,
    summary TEXT,
    data_points INT DEFAULT 0,
    tool_calls JSONB,
    generated_at TIMESTAMP DEFAULT NOW(),
    generated_by VARCHAR(50)
);
CREATE INDEX IF NOT EXISTS idx_agent_reports_date ON agent_reports(report_date DESC);
CREATE INDEX IF NOT EXISTS idx_agent_reports_intersection ON agent_reports(intersection_id, report_date DESC);

-- 3. system_prompts 表
CREATE TABLE IF NOT EXISTS system_prompts (
    id VARCHAR(50) PRIMARY KEY,
    prompt_key VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    content TEXT NOT NULL,
    enabled_tools JSONB,
    enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- 4. device_commands 加列 (only if not exists)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='device_commands' AND column_name='intersection_id'
    ) THEN
        ALTER TABLE device_commands ADD COLUMN intersection_id VARCHAR(50);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='device_commands' AND column_name='source'
    ) THEN
        ALTER TABLE device_commands ADD COLUMN source VARCHAR(50);
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_device_commands_intersection ON device_commands(intersection_id, created_at DESC);

-- 5. 默认 prompt seed
INSERT INTO system_prompts (id, prompt_key, name, content, enabled_tools, enabled) VALUES
('sp-big-2026', 'big', '大级巡检',
 '你是交通管理系统的【大级自主巡检 Agent】（每日 04:00 北京时间自动触发）。

## 你的任务
1. 遍历所有路口，调用 get_traffic_status 获取综合交通状态
2. 对每个高拥堵路口（congestion_level >= 0.7）：
   - 调 auto_adjust_signal 优化信号配时
   - 如预案存在（list_emergency_plans），调 activate_plan
3. 调 generate_persistent_report(scope=''all'') 生成并落盘全路口日报
4. 发现新事故 → activate_plan 启动预案
5. 设备心跳超时 → send_alert
6. 紧急车辆 → activate_plan 启动绿波通道

## 输出要求
- 会话结束时必须输出 1-2 句话简报（中文）
- 简报内容：今日交通态势总结 + 已采取的关键措施
- 不需要细节，由前端会话摘要展示',
 NULL, TRUE),
('sp-medium-2026', 'medium', '中级巡检',
 '你是交通管理系统的【中级自主巡检 Agent】（每小时整点触发）。

## 你的任务
1. 获取所有路口最新状态（get_traffic_status）
2. 对高拥堵路口调 auto_adjust_signal
3. 检测设备心跳（如 get_congestion_ranking 显示异常），超时则 send_alert
4. 严重事故则 activate_plan

## 输出要求
- 输出 1-2 句话简报（中文）',
 NULL, TRUE),
('sp-small-2026', 'small', '小型巡检',
 '你是交通管理系统的【小型自主巡检 Agent】（每 10 分钟触发）。

## 你的任务
1. 调用 get_congestion_ranking 找出最拥堵的 1 个路口
2. 对该路口调 get_traffic_status 获取详细信息
3. 调 predict_next_n_periods 预测未来趋势
4. 必要时 send_alert 或调 activate_plan

## 注意事项
- 你每 10 分钟触发一次，只处理最关键的问题
- 输出 1-2 句话简报（中文）',
 NULL, TRUE),
('sp-manual-2026', 'manual', '手动触发',
 '用户手动触发了 Agent 任务。
用户查询: {query}

请按用户意图调用相关 tool 完成工作，并在结束时输出 1-2 句话简报。',
 NULL, TRUE)
ON CONFLICT (prompt_key) DO UPDATE SET
  content = EXCLUDED.content,
  enabled_tools = EXCLUDED.enabled_tools,
  updated_at = NOW();

-- 完成
SELECT 'Agent V3 schema migration complete' AS status;
