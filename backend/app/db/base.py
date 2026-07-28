"""
数据库基础模型
"""
from sqlalchemy.ext.declarative import declarative_base

# 创建基础模型类，所有模型都继承自这个类
Base = declarative_base()
