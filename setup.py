"""
PainPoint Analytics — 用户痛点分析工具
"""
from setuptools import setup, find_packages

setup(
    name="painpoint-analytics",
    version="0.1.0",
    description="用户痛点分析工具 — 从社交媒体评论中精确捕捉用户痛点",
    author="PainPoint Analytics",
    packages=find_packages(),
    include_package_data=True,
    install_requires=[
        "python-dotenv>=1.0.0",
        "requests>=2.28.0",
        "jinja2>=3.1.2",
        "click>=8.1.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.4.0",
            "pytest-mock>=3.12.0",
            "chardet>=5.0.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "painpoint=cli:cli",
        ],
    },
    python_requires=">=3.8",
)
