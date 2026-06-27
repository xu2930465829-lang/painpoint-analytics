# 📊 痛点点点 — 用户痛点分析工具使用手册

> **版本 2.0** | 精益数据分析变现平台
> 从社交媒体评论中精确捕捉用户痛点，量化共鸣强度，生成专业分析报告。

---

## 📑 目录

1. [环境准备](#1-环境准备)
2. [快速开始](#2-快速开始)
3. [命令大全](#3-命令大全)
4. [完整工作流](#4-完整工作流)
5. [数据采集指南](#5-数据采集指南)
6. [报告解读](#6-报告解读)
7. [常见问题](#7-常见问题)

---

## 1. 环境准备

### 1.1 进入项目目录

```bash
cd C:\Users\OMEN\painpoint_analytics
```

### 1.2 安装依赖

```bash
pip install -r requirements.txt
```

### 1.3 配置 API Key

```bash
notepad .env
```

确保 `.env` 文件中的内容如下（API Key 已经配置好）：

```
DEEPSEEK_API_KEY=sk-your-deepseek-api-key
DEFAULT_MODEL=deepseek-chat
```

> **Pro 版模型**：如果想用更强的推理模型，把 `deepseek-chat` 改为 `deepseek-reasoner`（注意：会产生 API 费用）。

### 1.4 验证配置

```bash
python cli.py config-show
```

看到 `DeepSeek Key: ✅ 已配置` 即表示成功。

---

## 2. 快速开始

**5 分钟跑通完整流程：**

```bash
# 1. 创建项目
python cli.py project create "宠物饮水机分析" --category pet_water_fountain

# 2. 导入示例数据
python cli.py import data/sample_comments.csv 1

# 3. AI 分析痛点
python cli.py analyze 1

# 4. 生成报告
python cli.py report 1

# 5. 打开报告（用浏览器查看）
start reports\宠物饮水机分析_20260627_2052.html
```

---

## 3. 命令大全

### 3.1 项目管理

| 命令 | 说明 | 示例 |
|------|------|------|
| `project create <名称>` | 创建项目 | `python cli.py project create "产品分析" --category pet --client "客户名"` |
| `project list` | 查看所有项目 | `python cli.py project list` |
| `project info <ID>` | 查看项目详情 | `python cli.py project info 1` |
| `project delete <ID>` | 删除项目 | `python cli.py project delete 1` |

### 3.2 数据录入（三种方式）

**方式一：Web 界面（推荐）**

```bash
python cli.py web
```

然后浏览器打开 `http://127.0.0.1:5001`

- 支持单条录入：输入评论内容 + 点赞数
- 支持批量粘贴：一次复制多条评论，一键导入
- 支持 `内容,点赞数` 格式（例如：`质量太差了,45`）
- 实时显示已录入数据统计

---

**方式二：CSV 导入**

```bash
python cli.py import data/sample_comments.csv 1
```

CSV 格式要求：

| content（必需） | likes（可选） | replies（可选） | source（可选） | platform（可选） |
|----------------|-------------|----------------|--------------|----------------|
| 评论内容 | 点赞数 | 回复数 | 笔记ID | 平台名 |

支持中英文列名自动识别：`内容` / `评论` / `点赞` / `赞` / `来源` / `平台` 等。

---

**方式三：批量粘贴（CLI）**

```bash
python cli.py batch 1
```

然后粘贴评论内容（每行一条），按 `Ctrl+Z` 再按 `Enter` 结束输入。

支持格式：
```
纯文本评论
评论内容,点赞数
质量太差了,45
猫根本不喝,38
```

### 3.3 AI 分析

```bash
python cli.py analyze <项目ID>
```

可选参数：

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--model` / `-m` | 指定模型 | `deepseek-chat` |
| `--provider` / `-p` | AI 提供商 | `deepseek` |
| `--batch-size` / `-b` | 每批分析条数 | `50` |
| `--category` / `-c` | 品类（加载对应标签体系） | 项目品类 |

示例：

```bash
# 使用 Pro 模型
python cli.py analyze 1 --model deepseek-reasoner

# 指定品类标签体系
python cli.py analyze 1 --category pet_water_fountain
```

### 3.4 报告生成

```bash
python cli.py report <项目ID>
```

可选参数：

| 参数 | 说明 |
|------|------|
| `--output` / `-o` | 指定输出路径 |

示例：

```bash
# 生成到指定位置
python cli.py report 1 -o "C:\Users\OMEN\Desktop\分析报告.html"
```

生成的报告包含以下章节：
- 📈 **执行仪表盘** — 核心 KPI 一览
- 📄 **执行摘要** — 可直接发给客户看的结论
- 🔥 **Top 痛点深度分析** — 每个痛点的详细评分
- 🎯 **优先级矩阵** — 可视化气泡图，快速定位最重要问题
- 📊 **维度分布分析** — 各维度的提及率
- 😤 **情绪强度分析** — 用户情绪分布
- 👤 **用户画像聚类** — 自动识别用户类型
- 🗣️ **用户原声墙** — 高情绪值用户原话
- 💡 **行动建议** — 按优先级的可执行建议
- 🔬 **分析方法论** — 数据来源和算法说明

### 3.5 查看统计

```bash
python cli.py stats <项目ID>
```

### 3.6 客户线索管理

```bash
# 添加线索
python cli.py leads add "品牌方A" --channel xhs --contact @test --value 5000

# 列出线索
python cli.py leads list

# 更新线索状态
python cli.py leads status 1 negotiating --notes "已发报告，客户感兴趣"
```

线索状态流转：`new` → `contacted` → `replied` → `negotiating` → `closed` / `lost`

### 3.7 标签体系管理

```bash
# 查看当前标签体系
python cli.py taxonomy show

# 查看某个品类的标签体系
python cli.py taxonomy show --category pet_water_fountain

# 添加维度
python cli.py taxonomy add-dim "物流体验" --aliases "快递,发货" --desc "物流相关"
```

### 3.8 采集指南

```bash
python cli.py collect-guide
```

查看推荐的社交媒体数据采集工具和使用方法。

### 3.9 质量检测

```bash
python cli.py test-quality <项目ID> --gt ground_truth.json
```

需要准备人工标注的 JSON 文件，用于计算 AI 分析的精确率和召回率。

### 3.10 查看配置

```bash
python cli.py config-show
```

---

## 4. 完整工作流

### 4.1 标准流程（从零到报告）

```
第1步  创建项目
       └── python cli.py project create "项目名" --category 品类
       
第2步  录入数据
       ├── 推荐：python cli.py web（Web界面批量粘贴）
       ├── 或：python cli.py import data.csv 1（CSV导入）
       └── 或：python cli.py batch 1（命令行粘贴）
       
第3步  AI 分析
       └── python cli.py analyze 1
       
第4步  生成报告
       └── python cli.py report 1
       
第5步  交付客户
       └── 用浏览器打开 reports/xxx.html，打印为 PDF
```

### 4.2 推荐工作流（效率最高）

```bash
# 终端1：启动 Web 录入界面
python cli.py web

# 浏览器中：http://127.0.0.1:5001
# 批量粘贴评论 → 实时查看统计

# 终端2：分析（Web界面录入完后再执行）
python cli.py analyze 1
python cli.py report 1
```

### 4.3 跟进客户

```bash
# 添加潜在客户
python cli.py leads add "某品牌" --channel xhs --value 8000

# 发送报告后更新状态
python cli.py leads status 1 contacted --notes "已发报告"
```

---

## 5. 数据采集指南

### 5.1 推荐工具

由于各社交平台（小红书、B站、抖音）均有反爬机制，**不推荐写爬虫**。推荐使用以下免费浏览器扩展：

| 工具 | 类型 | 适用场景 | 费用 |
|------|------|---------|------|
| **Web Scraper** | Chrome 扩展 | 小红书/淘宝评论 | 免费 |
| **Simplescraper** | Chrome 扩展 | 快速单页抓取 | 免费 |
| **八爪鱼采集器** | 桌面软件 | 大规模批量采集 | 免费版够用 |

### 5.2 操作步骤

以 Web Scraper 为例：

1. 安装 [Web Scraper](https://webscraper.io/) Chrome 扩展
2. 打开目标笔记/帖子页面
3. 按 `F12` → 选择 `Web Scraper` 选项卡
4. 点击 `Create new sitemap` → `Create sitemap`
5. 选择评论列表元素，配置抓取字段（评论内容、点赞数）
6. 启动抓取，等待完成
7. 点击 `Export data as CSV` 导出
8. 用本工具导入：`python cli.py import 文件名.csv 项目ID`

### 5.3 采集注意事项

- ⚠️ 遵守各平台服务条款
- ⚠️ 仅采集**公开可见**的数据
- ⚠️ 每条评论间隔 3-5 秒，不要高频请求
- ⚠️ 不要登录抓取需要登录才能查看的内容

---

## 6. 报告解读

生成的 HTML 报告包含以下核心模块：

### 6.1 执行仪表盘

顶部 5 个 KPI 卡片：
- **有效评论数** — 分析的基础样本量
- **痛点提取总数** — AI 识别出的所有痛点数量
- **聚合痛点类别** — 去重合并后的独特痛点数量
- **情绪指数** — 1.0（温和）~ 3.0（强烈），反映用户整体不满程度
- **痛点提取率** — 数据质量指标，越高说明评论越有分析价值

### 6.2 优先级矩阵

气泡图可视化：
- **纵轴**：共鸣指数（互动量 × 情绪强度）
- **横轴**：置信度（该痛点占比）
- **气泡大小**：提及频次
- **右上角** = 最紧急的问题

### 6.3 用户画像

自动识别三类典型用户，例如：
- 🔧 **品质敏感型用户** — 关注产品质量
- 💡 **体验导向型用户** — 关注使用体验
- 💰 **价值敏感型用户** — 关注价格性价比

---

## 7. 常见问题

### Q: 提示 `'python' 不是内部或外部命令`

A: 使用完整路径或先激活 Python 环境：

```cmd
C:\Users\OMEN\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0\python.exe cli.py ...
```

或者安装 Python 后选择"添加到 PATH"。

### Q: 显示 `❌ AI API Key 未配置`

A: 检查 `.env` 文件是否存在，以及是否填入了正确的 Key：

```bash
notepad .env
```

确保 `DEEPSEEK_API_KEY` 的值不是 `sk-your-deepseek-api-key`。

### Q: 报告中的中文显示为乱码

A: 用浏览器打开 HTML 报告时会自动识别编码。如果乱码，请：
1. 在浏览器中按 `F12` → 设置编码为 UTF-8
2. 或使用 Chrome/Edge 等现代浏览器打开

### Q: Web 界面无法启动

A: 确保已安装 Flask：

```bash
pip install flask
```

如果端口 5001 被占用：

```bash
python cli.py web --port 5002
```

### Q: AI 分析很慢或者报错

A: 可能原因：
- API Key 余额不足 → 去 DeepSeek 平台充值
- 网络问题 → 检查能否访问 `api.deepseek.com`
- 评论过多 → 用 `--batch-size 20` 减小每批大小

---

> 📊 **痛点点点 v2.0** | 如有问题或建议，欢迎反馈
