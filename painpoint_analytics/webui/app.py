"""
Web 数据录入界面 — Flask 应用
提供评论录入、批量粘贴、数据预览和简单统计功能。
"""
import os
import sys
from typing import Optional

from flask import Flask, render_template, request, jsonify, redirect, url_for

from ..storage.database import Database
from ..schema import RawComment
from ..observability.logger import setup_logging

logger = setup_logging("painpoint.webui")

TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "templates")


def create_app(db: Optional[Database] = None) -> Flask:
    """创建 Flask 应用"""
    app = Flask(__name__, template_folder=TEMPLATE_DIR)
    app.db = db or Database()

    @app.route("/")
    def index():
        projects = app.db.list_projects()
        return render_template("index.html", projects=projects)

    @app.route("/project/<int:pid>")
    def project_page(pid):
        project = app.db.get_project(pid)
        if not project:
            return "项目不存在", 404
        comments = app.db.get_comments(pid, valid_only=False)
        stats = app.db.get_project_stats(pid)
        return render_template("project.html", project=project,
                               comments=comments, stats=stats)

    @app.route("/api/project/<int:pid>/add_comment", methods=["POST"])
    def add_comment(pid):
        """添加单条评论"""
        data = request.json
        content = (data.get("content") or "").strip()
        if not content:
            return jsonify({"error": "评论内容不能为空"}), 400
        try:
            likes = int(data.get("likes", 0))
        except (ValueError, TypeError):
            likes = 0
        try:
            replies = int(data.get("replies", 0))
        except (ValueError, TypeError):
            replies = 0

        comment = RawComment(
            content=content,
            source=data.get("source", ""),
            platform=data.get("platform", "manual"),
            likes=likes,
            replies=replies,
        )
        count = app.db.import_comments(pid, [comment])
        if count > 0:
            return jsonify({"success": True, "message": "评论已添加"})
        return jsonify({"error": "评论已存在（去重）"}), 409

    @app.route("/api/project/<int:pid>/batch_add", methods=["POST"])
    def batch_add(pid):
        """批量添加评论（剪贴板粘贴）"""
        data = request.json
        text = (data.get("text") or "").strip()
        if not text:
            return jsonify({"error": "内容不能为空"}), 400

        default_likes = int(data.get("default_likes", 0))
        lines = text.strip().split("\n")
        comments = []
        skipped = 0

        for line in lines:
            line = line.strip()
            if not line:
                continue
            # 尝试解析 "内容,点赞数" 格式
            if "," in line:
                parts = line.rsplit(",", 1)
                content_part = parts[0].strip()
                try:
                    likes = int(parts[1].strip())
                except (ValueError, TypeError):
                    likes = default_likes
            elif "\t" in line:
                parts = line.rsplit("\t", 1)
                content_part = parts[0].strip()
                try:
                    likes = int(parts[1].strip())
                except (ValueError, TypeError):
                    likes = default_likes
            else:
                content_part = line
                likes = default_likes

            if not content_part:
                continue

            comments.append(RawComment(
                content=content_part,
                source=data.get("source", ""),
                platform="manual",
                likes=likes,
                replies=0,
            ))

        if not comments:
            return jsonify({"error": "未解析到有效评论"}), 400

        imported = app.db.import_comments(pid, comments)
        return jsonify({
            "success": True,
            "imported": imported,
            "skipped": len(comments) - imported,
            "total_parsed": len(comments),
        })

    @app.route("/api/project/<int:pid>/stats")
    def api_stats(pid):
        stats = app.db.get_project_stats(pid)
        comments = app.db.get_comments(pid, valid_only=False)
        return jsonify({
            "stats": stats,
            "comments_count": len(comments),
        })

    return app


def run_server(db: Optional[Database] = None, host: str = "127.0.0.1",
               port: int = 5001, debug: bool = False):
    """运行 Web 界面"""
    app = create_app(db)
    logger.info(f"Web 界面启动: http://{host}:{port}")
    print(f"\n  🌐 数据录入界面: http://{host}:{port}")
    print(f"  📝 在浏览器中打开即可录入评论")
    print(f"  [Ctrl+C] 停止服务\n")
    app.run(host=host, port=port, debug=debug)
