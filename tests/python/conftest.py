"""
pytest 配置 - 设置 Python 模块路径
"""
import sys
import os

# 将 src/python 添加到 Python 路径
# tests/python/conftest.py -> tests/ -> project root -> src/python
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src', 'python'))