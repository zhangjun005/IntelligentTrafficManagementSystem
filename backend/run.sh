#!/bin/bash

# 智能交通管理系统启动脚本

set -e

echo "🚀 启动智能交通管理系统..."

# 检查Docker是否运行
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker未运行，请先启动Docker"
    exit 1
fi

# 停止可能存在的旧容器
echo "🛑 停止旧容器..."
docker compose down

# 启动服务
echo "🐳 启动Docker服务..."
docker compose up -d

# 等待数据库就绪
echo "⏳ 等待数据库启动..."
sleep 10

# 检查数据库连接
echo "🔍 检查数据库连接..."
until docker compose exec -T db psql -U traffic_user -d traffic_db -c "SELECT 1;" > /dev/null 2>&1; do
    echo "数据库未就绪，等待中..."
    sleep 2
done
echo "✅ 数据库连接正常"

# 初始化数据库
echo "🗄️  初始化数据库..."
python3 init_db.py

echo "🎉 系统启动完成！"
echo ""
echo "📋 服务信息:"
echo "   API服务: http://localhost:8000"
echo "   API文档: http://localhost:8000/api/v1/openapi.json"
echo "   数据库: localhost:5432"
echo "   Redis: localhost:6379"
echo ""
echo "👤 初始管理员账号:"
echo "   用户名: admin"
echo "   密码: admin123"
