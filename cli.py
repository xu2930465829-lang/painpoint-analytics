#!/usr/bin/env python3
"""
📊 PainPoint Analytics CLI — 用户痛点分析工具
===============================================
精益数据分析变现平台命令行入口

用法:
  painpoint project create <name>       创建项目
  painpoint project list                 列出项目
  painpoint import <csv_path> <project>  导入评论
  painpoint analyze <project>            AI 分析痛点
  painpoint report <project>            生成报告
  painpoint leads list                   列出线索
  painpoint leads add <company>         添加线索
  painpoint taxonomy show               查看标签体系
  painpoint stats <project>             项目统计
  painpoint test <project>              质量检测
"""
import os
import sys
import json
import logging

# 确保包在路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import click
from dotenv import load_dotenv

from painpoint_analytics.config import settings, ROOT_DIR
from painpoint_analytics.storage.database import Database
from painpoint_analytics.collector.importer import import_from_csv
from painpoint_analytics.analysis.taxonomy import Taxonomy
from painpoint_analytics.analysis.engine import AnalysisEngine
from painpoint_analytics.report.generator import ReportGenerator
from painpoint_analytics.crm.tracker import LeadTracker
from painpoint_analytics.quality.tester import QualityTester
from painpoint_analytics.observability.logger import setup_logging

# 加载 .env
load_dotenv(ROOT_DIR / ".env")

# 日志
logger = setup_logging("painpoint.cli")


# ============================================================
# 全局上下文
# ============================================================

@click.group()
@click.option("--db", help="数据库路径（覆盖默认）")
@click.option("--verbose", "-v", is_flag=True, help="详细输出")
@click.pass_context
def cli(ctx, db, verbose):
    """📊 用户痛点分析工具 — 精益数据分析变现平台"""
    ctx.ensure_object(dict)
    ctx.obj["db"] = Database(db_path=db) if db else Database()
    ctx.obj["verbose"] = verbose
    if verbose:
        logging.getLogger("painpoint").setLevel(logging.DEBUG)


# ============================================================
# 项目管理
# ============================================================

@cli.group()
def project():
    """项目管理"""
    pass


@project.command("create")
@click.argument("name")
@click.option("--category", "-c", default="", help="品类")
@click.option("--client", "-cl", default="", help="客户名称")
@click.option("--desc", "-d", default="", help="项目描述")
@click.pass_context
def project_create(ctx, name, category, client, desc):
    """创建新项目"""
    db: Database = ctx.obj["db"]
    pid = db.create_project(name=name, category=category,
                            client_name=client, description=desc)
    project_data = db.get_project(pid)
    click.echo(f"✅ 项目创建成功！")
    click.echo(f"  ID:   {project_data['id']}")
    click.echo(f"  名称: {project_data['name']}")
    click.echo(f"  品类: {project_data['category'] or '未设置'}")
    click.echo(f"  客户: {project_data['client_name'] or '未设置'}")


@project.command("list")
@click.pass_context
def project_list(ctx):
    """列出所有项目"""
    db: Database = ctx.obj["db"]
    projects = db.list_projects()
    if not projects:
        click.echo("📭 暂无项目。使用 `painpoint project create` 创建。")
        return

    click.echo(f"\n📋 项目列表（共 {len(projects)} 个）:")
    click.echo("-" * 70)
    for p in projects:
        stats = db.get_project_stats(p["id"])
        click.echo(
            f"  [{p['id']}] {p['name']}"
            f"  | 品类: {p['category'] or '-'}"
            f"  | 评论: {stats['valid_comments']}"
            f"  | 痛点: {stats['total_pain_points']}"
            f"  | {p['status']}"
        )
    click.echo("")


@project.command("info")
@click.argument("project_id", type=int)
@click.pass_context
def project_info(ctx, project_id):
    """查看项目详情"""
    db: Database = ctx.obj["db"]
    project_data = db.get_project(project_id)
    if not project_data:
        click.echo(f"❌ 项目不存在: {project_id}")
        return

    stats = db.get_project_stats(project_id)
    click.echo(f"\n📊 项目详情: {project_data['name']}")
    click.echo("=" * 50)
    click.echo(f"  ID:         {project_data['id']}")
    click.echo(f"  名称:       {project_data['name']}")
    click.echo(f"  品类:       {project_data['category'] or '未设置'}")
    click.echo(f"  客户:       {project_data['client_name'] or '未设置'}")
    click.echo(f"  描述:       {project_data['description'] or '无'}")
    click.echo(f"  状态:       {project_data['status']}")
    click.echo(f"  创建时间:   {project_data['created_at']}")
    click.echo(f"  更新时间:   {project_data['updated_at']}")
    click.echo("")
    click.echo(f"  📈 统计:")
    click.echo(f"    总评论数:   {stats['total_comments']}")
    click.echo(f"    有效评论:   {stats['valid_comments']}")
    click.echo(f"    痛点总数:   {stats['total_pain_points']}")
    dims = stats.get("dimension_distribution", [])
    if dims:
        click.echo(f"    维度分布:")
        for d in dims[:5]:
            click.echo(f"      {d['dimension']}: {d['cnt']}次")


@project.command("delete")
@click.argument("project_id", type=int)
@click.confirmation_option(prompt="确定删除此项目及其所有数据？")
@click.pass_context
def project_delete(ctx, project_id):
    """删除项目"""
    db: Database = ctx.obj["db"]
    if db.delete_project(project_id):
        click.echo(f"✅ 项目已删除")
    else:
        click.echo(f"❌ 删除失败")


# ============================================================
# 导入评论
# ============================================================

@cli.command(name="import")
@click.argument("csv_path")
@click.argument("project_id", type=int)
@click.option("--source", "-s", default="", help="默认来源（笔记ID）")
@click.option("--platform", "-p", default="", help="默认平台")
@click.pass_context
def import_comments(ctx, csv_path, project_id, source, platform):
    """从 CSV 导入评论数据"""
    db: Database = ctx.obj["db"]

    # 验证项目
    project_data = db.get_project(project_id)
    if not project_data:
        click.echo(f"❌ 项目不存在: {project_id}")
        return

    # 验证文件
    if not os.path.exists(csv_path):
        click.echo(f"❌ 文件不存在: {csv_path}")
        return

    click.echo(f"📥 正在导入: {csv_path}")
    click.echo(f"   项目: {project_data['name']} (ID: {project_id})")

    try:
        comments = import_from_csv(csv_path, source=source, platform=platform)
        click.echo(f"   读取到 {len(comments)} 条评论")

        if not comments:
            click.echo("❌ 未读取到有效评论。请检查 CSV 格式。")
            return

        imported = db.import_comments(project_id, comments)
        click.echo(f"✅ 成功导入 {imported} 条评论（自动去重）")

    except FileNotFoundError as e:
        click.echo(f"❌ {e}")
    except ValueError as e:
        click.echo(f"❌ 格式错误: {e}")
    except Exception as e:
        click.echo(f"❌ 导入失败: {e}")
        if ctx.obj["verbose"]:
            import traceback
            traceback.print_exc()


# ============================================================
# 分析
# ============================================================

@cli.command()
@click.argument("project_id", type=int)
@click.option("--model", "-m", default=None, help="模型（deepseek-chat / deepseek-reasoner）")
@click.option("--provider", "-p", default="deepseek", help="AI 提供商（deepseek / claude）")
@click.option("--batch-size", "-b", default=50, type=int, help="每批评论数")
@click.option("--category", "-c", default=None, help="品类（用于加载对应标签体系）")
@click.pass_context
def analyze(ctx, project_id, model, provider, batch_size, category):
    """运行 AI 痛点分析"""
    db: Database = ctx.obj["db"]

    # 验证项目
    project_data = db.get_project(project_id)
    if not project_data:
        click.echo(f"❌ 项目不存在: {project_id}")
        return

    # 检查 API 配置
    if not settings.is_ai_configured:
        click.echo("❌ AI API Key 未配置！")
        click.echo("   请在 .env 文件中设置 DEEPSEEK_API_KEY 或 CLAUDE_API_KEY")
        click.echo(f"   参考: {ROOT_DIR / '.env.example'}")
        return

    # 获取评论
    comments = db.get_comments(project_id, limit=10000, valid_only=True)
    if not comments:
        click.echo("❌ 项目中没有有效评论。请先导入数据。")
        return

    click.echo(f"\n🤖 开始 AI 痛点分析")
    click.echo(f"   项目: {project_data['name']} (ID: {project_id})")
    click.echo(f"   评论: {len(comments)} 条")
    click.echo(f"   模型: {model or settings.DEFAULT_MODEL}")
    click.echo(f"   每批: {batch_size} 条")
    click.echo("")

    # 加载标签体系
    cat = category or project_data.get("category") or "default"
    taxonomy = Taxonomy(category=cat)

    # 初始化引擎
    engine = AnalysisEngine(
        taxonomy=taxonomy,
        provider=provider,
        model=model,
    )

    # 分批处理
    all_pains = []
    total_batches = (len(comments) + batch_size - 1) // batch_size

    with click.progressbar(
        range(0, len(comments), batch_size),
        label="分析进度",
        length=total_batches,
    ) as batch_indices:
        for i in batch_indices:
            batch = comments[i:i + batch_size]
            # 转换为 RawComment（从数据库 dict）
            from painpoint_analytics.schema import RawComment
            raw_comments = [
                RawComment(
                    id=c["id"],
                    content=c["content"],
                    source=c.get("source", ""),
                    platform=c.get("platform", "unknown"),
                    likes=c.get("likes", 0),
                    replies=c.get("replies", 0),
                    timestamp=c.get("timestamp", ""),
                )
                for c in batch
            ]

            result = engine.analyze_batch(raw_comments, project_id=project_id)

            if result.success and result.pain_points:
                all_pains.extend(result.pain_points)
                # 分批保存
                db.save_pain_points(project_id, result.pain_points)
            elif not result.success:
                click.echo(f"\n  ⚠️ 批次处理失败: {result.error}")

    # 显示分析结果
    click.echo(f"\n✅ 分析完成！")
    click.echo(f"   总共提取 {len(all_pains)} 个痛点")

    # 显示引擎性能指标
    metrics = engine.get_metrics_report()
    click.echo(f"   API 调用: {metrics['total_calls']} 次")
    click.echo(f"   失败: {metrics['failed_calls']} 次 ({metrics['failure_rate']}%)")
    click.echo(f"   平均延迟: {metrics['avg_latency_ms']}ms")
    if metrics['total_tokens'] > 0:
        click.echo(f"   总 Token: {metrics['total_tokens']:,}")

    # 显示 Top 3 痛点预览
    if all_pains:
        aggregated = db.get_aggregated_pain_points(
            project_id, len(comments)
        )
        click.echo(f"\n🔥 Top 痛点预览:")
        for i, pp in enumerate(aggregated[:3], 1):
            click.echo(
                f"  #{i} [{pp.dimension}] {pp.pain_description[:40]}"
                f"  (共鸣:{pp.resonance_score} 置信度:{pp.confidence:.0f}%)"
            )


# ============================================================
# 报告生成
# ============================================================

@cli.command()
@click.argument("project_id", type=int)
@click.option("--output", "-o", default=None, help="输出路径")
@click.pass_context
def report(ctx, project_id, output):
    """生成分析报告"""
    db: Database = ctx.obj["db"]

    project_data = db.get_project(project_id)
    if not project_data:
        click.echo(f"❌ 项目不存在: {project_id}")
        return

    stats = db.get_project_stats(project_id)
    if stats["valid_comments"] == 0:
        click.echo("❌ 项目中没有有效评论。请先导入数据。")
        return
    if stats["total_pain_points"] == 0:
        click.echo("❌ 项目还未进行 AI 分析。请先运行 `painpoint analyze`。")
        return

    click.echo(f"📄 正在生成报告...")
    generator = ReportGenerator(db=db)

    try:
        output_path = generator.generate(project_id, output_path=output)
        click.echo(f"✅ 报告生成成功！")
        click.echo(f"   路径: {output_path}")

        # 显示文件大小
        size = os.path.getsize(output_path)
        click.echo(f"   大小: {size / 1024:.1f} KB")

    except Exception as e:
        click.echo(f"❌ 报告生成失败: {e}")
        if ctx.obj["verbose"]:
            import traceback
            traceback.print_exc()


# ============================================================
# 线索管理
# ============================================================

@cli.group()
def leads():
    """客户线索管理"""
    pass


@leads.command("list")
@click.option("--status", "-s", default=None,
              type=click.Choice(["new", "contacted", "replied",
                                 "negotiating", "closed", "lost"]))
@click.pass_context
def leads_list(ctx, status):
    """列出线索"""
    db: Database = ctx.obj["db"]
    tracker = LeadTracker(db=db)

    if not status:
        click.echo(tracker.get_summary())
        click.echo("")

    leads_data = tracker.list_leads(status)
    if not leads_data:
        click.echo("📭 暂无线索。")
        return

    for l in leads_data:
        click.echo(
            f"  [{l['id']}] {l['company_name']}"
            f"  | {l['status']}"
            f"  | {l['contact_channel']}: {l['contact_value'] or '-'}"
            f"  | ¥{l['estimated_value'] or 0:,.0f}"
        )
    click.echo("")


@leads.command("add")
@click.argument("company_name")
@click.option("--channel", "-c", default="", help="联系渠道")
@click.option("--contact", "-v", default="", help="联系方式")
@click.option("--source", "-s", default="", help="线索来源")
@click.option("--project", "-p", type=int, default=None, help="关联项目 ID")
@click.option("--value", "-e", type=float, default=0.0, help="预估价值")
@click.pass_context
def leads_add(ctx, company_name, channel, contact, source, project, value):
    """添加新线索"""
    db: Database = ctx.obj["db"]
    tracker = LeadTracker(db=db)
    lid = tracker.add_lead(
        company_name=company_name,
        contact_channel=channel,
        contact_value=contact,
        lead_source=source,
        project_id=project,
        estimated_value=value,
    )
    click.echo(f"✅ 线索已添加 (ID: {lid})")


@leads.command("status")
@click.argument("lead_id", type=int)
@click.argument("new_status",
                type=click.Choice(["new", "contacted", "replied",
                                   "negotiating", "closed", "lost"]))
@click.option("--notes", "-n", default="", help="备注")
@click.pass_context
def leads_status(ctx, lead_id, new_status, notes):
    """更新线索状态"""
    db: Database = ctx.obj["db"]
    tracker = LeadTracker(db=db)
    if tracker.update_status(lead_id, new_status, notes):
        click.echo(f"✅ 线索 #{lead_id} 状态已更新为: {new_status}")
    else:
        click.echo(f"❌ 更新失败")


# ============================================================
# 标签体系管理
# ============================================================

@cli.group()
def taxonomy():
    """标签体系管理"""
    pass


@taxonomy.command("show")
@click.option("--category", "-c", default="default", help="品类")
@click.pass_context
def taxonomy_show(ctx, category):
    """查看当前标签体系"""
    tax = Taxonomy(category=category)
    click.echo(f"\n🏷️  标签体系: {tax.category} (v{tax.data.get('version', '?')})")
    click.echo("=" * 50)
    for dim_name, dim_info in tax.data["dimensions"].items():
        aliases = ", ".join(dim_info.get("aliases", []))
        sub_dims = ", ".join(dim_info.get("sub_dims", []))
        click.echo(f"\n  📂 {dim_name}")
        click.echo(f"     别名: {aliases}")
        click.echo(f"     子类: {sub_dims}")
        click.echo(f"     说明: {dim_info.get('description', '')}")


@taxonomy.command("add-dim")
@click.argument("name")
@click.option("--aliases", "-a", default="", help="别名（逗号分隔）")
@click.option("--sub-dims", "-s", default="", help="子维度（逗号分隔）")
@click.option("--desc", "-d", default="", help="描述")
@click.option("--category", "-c", default="default", help="品类")
@click.pass_context
def taxonomy_add_dim(ctx, name, aliases, sub_dims, desc, category):
    """添加维度"""
    tax = Taxonomy(category=category)
    alias_list = [a.strip() for a in aliases.split(",") if a.strip()]
    sub_list = [s.strip() for s in sub_dims.split(",") if s.strip()]
    if tax.add_dimension(name, alias_list, sub_list, desc):
        click.echo(f"✅ 维度已添加: {name}")
    else:
        click.echo(f"⚠️ 维度已存在: {name}")


# ============================================================
# Web 数据录入界面
# ============================================================

@cli.command()
@click.option("--host", default="127.0.0.1", help="监听地址")
@click.option("--port", default=5001, type=int, help="监听端口")
@click.pass_context
def web(ctx, host, port):
    """🌐 启动Web数据录入界面"""
    try:
        from painpoint_analytics.webui.app import run_server
    except ImportError:
        click.echo("❌ 请先安装 Flask: pip install flask")
        return
    db: Database = ctx.obj["db"]
    run_server(db=db, host=host, port=port)


# ============================================================
# 批量粘贴导入
# ============================================================

@cli.command(name="batch")
@click.argument("project_id", type=int)
@click.option("--likes", "-l", default=0, type=int, help="默认点赞数")
@click.option("--source", "-s", default="", help="来源")
@click.pass_context
def batch_import(ctx, project_id, likes, source):
    """📋 从剪贴板批量粘贴导入评论

    使用方式：
      1. 复制评论内容（每行一条）
      2. 运行：python cli.py batch 项目ID
      3. 粘贴到提示符后，Ctrl+Z 结束输入

      支持格式：
        - 纯文本：评论内容
        - 文本,点赞数：质量太差了,35
    """
    import sys
    db: Database = ctx.obj["db"]

    project_data = db.get_project(project_id)
    if not project_data:
        click.echo(f"❌ 项目不存在: {project_id}")
        return

    click.echo(f"📋 批量导入 → {project_data['name']}")
    click.echo(f"   请输入评论（每行一条，支持: 内容,点赞数 格式）")
    click.echo(f"   按 Ctrl+Z (Windows) 或 Ctrl+D (Mac/Linux) 结束输入")
    click.echo("-" * 40)

    try:
        lines = sys.stdin.read().strip().split("\n")
    except KeyboardInterrupt:
        click.echo("\n❌ 已取消")
        return

    comments = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if "," in line:
            parts = line.rsplit(",", 1)
            content = parts[0].strip()
            try:
                clikes = int(parts[1].strip())
            except (ValueError, TypeError):
                clikes = likes
        else:
            content = line
            clikes = likes
        if content:
            from painpoint_analytics.schema import RawComment
            comments.append(RawComment(
                content=content, source=source,
                platform="manual", likes=clikes
            ))

    if not comments:
        click.echo("❌ 未读取到有效评论")
        return

    imported = db.import_comments(project_id, comments)
    click.echo(f"✅ 成功导入 {imported} 条评论")
    if imported < len(comments):
        click.echo(f"   去重跳过 {len(comments) - imported} 条")


# ============================================================
# 社交媒体采集指南
# ============================================================

@cli.command()
def collect_guide():
    """🕷️ 查看社交媒体数据采集指南"""
    guide = """
📦 社交媒体评论采集指南
=========================

由于各社交平台均有反爬机制，推荐使用以下**免费浏览器扩展**
进行半自动化采集，然后导出为 CSV 后再用本工具分析。

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🔧 推荐工具
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1️⃣ Web Scraper (Chrome 扩展)
   网址: https://webscraper.io/
   特点: 可视化点选元素，支持翻页，可导出 CSV
   教程: 安装后按 F12 → Web Scraper 选项卡
   适合: 小红书 / 淘宝评论区

2️⃣ Simplescraper (Chrome 扩展)
   网址: https://simplescraper.io/
   特点: 一键抓取，界面友好
   适合: 快速抓取单页评论

3️⃣ 八爪鱼采集器 (桌面软件)
   网址: https://www.bazhuayu.com/
   特点: 可视化配置，支持复杂翻页
   适合: 大规模批量采集

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📥 导入本工具
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

导出为 CSV 后，确保包含以下列：
  content  - 评论内容（必需）
  likes    - 点赞数（可选）
  replies  - 回复数（可选）
  source   - 来源/笔记ID（可选）
  platform - 平台（可选）

然后运行：
  python cli.py import data.csv 项目ID

或者使用批量粘贴模式：
  python cli.py batch 项目ID
  然后粘贴评论内容（每行一条）

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️ 注意事项
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• 遵守各平台的服务条款和 robots.txt
• 控制采集频率，不要对服务器造成压力
• 只采集公开数据，不登录抓取需要登录的内容
• 采集频率建议：每条间隔 3-5 秒
"""
    click.echo(guide)


# ============================================================
# 其他命令
# ============================================================

@cli.command()
@click.argument("project_id", type=int)
@click.pass_context
def stats(ctx, project_id):
    """查看项目统计"""
    db: Database = ctx.obj["db"]
    project_data = db.get_project(project_id)
    if not project_data:
        click.echo(f"❌ 项目不存在: {project_id}")
        return

    stats_data = db.get_project_stats(project_id)
    click.echo(f"\n📊 统计: {project_data['name']}")
    click.echo("=" * 40)
    click.echo(f"  总评论数:    {stats_data['total_comments']}")
    click.echo(f"  有效评论:    {stats_data['valid_comments']}")
    click.echo(f"  痛点总数:    {stats_data['total_pain_points']}")
    for d in stats_data.get("dimension_distribution", []):
        click.echo(f"    {d['dimension']}: {d['cnt']}")


@cli.command()
@click.argument("project_id", type=int)
@click.option("--gt", "-g", default="", help="人工标注 JSON 文件路径")
@click.pass_context
def test_quality(ctx, project_id, gt):
    """运行质量检测"""
    db: Database = ctx.obj["db"]

    if not gt:
        click.echo("❌ 请提供人工标注文件路径 (--gt)")
        click.echo("   格式: [{\"comment_id\": 1, \"expected_pains\": [...]}]")
        return

    if not os.path.exists(gt):
        click.echo(f"❌ 文件不存在: {gt}")
        return

    with open(gt, "r", encoding="utf-8") as f:
        ground_truth = json.load(f)

    tester = QualityTester(db=db)
    report = tester.evaluate(project_id, ground_truth)
    tester.print_report(report)


@cli.command()
@click.pass_context
def config_show(ctx):
    """查看当前配置"""
    click.echo(f"\n⚙️  当前配置")
    click.echo("=" * 40)
    click.echo(f"  AI 提供商:    {settings.AI_PROVIDER}")
    click.echo(f"  默认模型:     {settings.DEFAULT_MODEL}")
    click.echo(f"  DeepSeek Key: {'✅ 已配置' if settings.is_deepseek_configured else '❌ 未配置'}")
    click.echo(f"  Claude Key:   {'✅ 已配置' if settings.is_claude_configured else '❌ 未配置'}")
    click.echo(f"  数据库路径:   {settings.DATABASE_PATH}")
    click.echo(f"  日志级别:     {settings.LOG_LEVEL}")
    click.echo(f"  分批评数:     {settings.AI_BATCH_SIZE}")
    click.echo(f"  项目根目录:   {ROOT_DIR}")


# ============================================================
# 入口
# ============================================================

def main():
    """入口函数，处理 Windows 编码兼容性"""
    import sys
    # Windows CMD GBK 下 emoji 会报错，设置编码为 UTF-8
    if sys.platform == "win32":
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    cli()

if __name__ == "__main__":
    main()
