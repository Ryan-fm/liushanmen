# 六扇门

**简体中文** · [English](README.en.md)

六扇门是本地优先的个人情报工作台。给它一个长期关注的话题，Agno Agent 团队会查新闻、逐条核对主张，并把引用定位到原始报道、知识库段落或 PDF 页码。你可以把同一话题设为持续监测，接收变化提醒和每日简报。

**跨境卖家示例。** 爱尔兰 CCPC 公告列出了玩具型号 PZ-473 和批次 20250501-1。给采购的任务是把公告与在售清单逐项对照。型号、批次均相符的优先复核，缺少批次的请供应商补资料。可在知识库导入[可复现的案例笔记](examples/toy-recall.md)，搜索型号并打开引用段落。示例库存由我们虚构，公告可在 [CCPC 原文](https://www.ccpc.ie/consumer-advice/product-safety/product-safety-notifications/details/david-fun-max-limited-t-a-hugmie-recalls-pinvi-cute-kawaii-food-squishies) 核对。

另附独立的 X 账号运营应用 [Flow Studio · 你的推特指挥官](apps/flow-studio/README.md)，用 LangGraph 编排排期、审稿和帖后监测。[项目介绍](docs/flow-studio.md)

## 功能截图

市场话题和建仓报价取自截图时的 Polymarket，持仓、钱包及任务数据用于演示。点击图片可查看原尺寸。

| 首页与任务概览 | 任务问答与情报收件箱 |
| --- | --- |
| [![首页的自然语言输入入口和场景示例](docs/screenshots/zh-home.webp)](docs/screenshots/zh-home.webp) | [![任务 Chat 展示已保存的记忆和证据引用](docs/screenshots/zh-chat.webp)](docs/screenshots/zh-chat.webp) |
| [![任务概览展示证据增量、检查趋势和来源分布](docs/screenshots/zh-dashboard.webp)](docs/screenshots/zh-dashboard.webp) | [![今日情报收件箱突出优先进展和信源状态](docs/screenshots/zh-inbox.webp)](docs/screenshots/zh-inbox.webp) |

### 预测市场

在首页选择合约和方向，填入模拟点数与判断理由。「我的预测」展示入场价、现价和估算盈亏，并可打开相关新闻与证据。输入 Polymarket 公开持仓地址即可同步钱包，无需签名。

| 从首页模拟建仓 | 我的预测 | 只读钱包 |
| --- | --- | --- |
| [![从首页模拟建仓](docs/screenshots/zh-paper.webp)](docs/screenshots/zh-paper.webp) | [![我的预测](docs/screenshots/zh-predictions.webp)](docs/screenshots/zh-predictions.webp) | [![只读钱包](docs/screenshots/zh-wallet.webp)](docs/screenshots/zh-wallet.webp) |

## 本地运行

需要 Python 3.11+，以下命令使用 Python 3.11。后端使用 Agno SDK 编排工作流，前端为原生 HTML、CSS 和 JavaScript。

```sh
git clone https://github.com/Ryan-fm/liushanmen.git
cd liushanmen
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

打开 [本地工作台](http://127.0.0.1:8765/)，试试「跟踪「欧盟玩具召回」的新闻」。可用 `--empty` 跳过演示数据，或用 `--db` 指定数据库路径。默认数据目录为 `data/`，服务监听本机回环地址。

首页的预测市场话题来自 Polymarket。服务首次启动时拉取，随后每天北京时间 08:00 更新「24 小时热门」和「最新上线」，错过时在下次启动后补跑。结果缓存在 SQLite，读取失败后每 15 分钟重试。点击话题可查看市场原页，或检索相关新闻并确认持续监测。

## 技术架构

| 层 | 实现 |
| --- | --- |
| Web 与 API | [原生 Web 界面](static/)调用 [Python HTTP 服务](app.py)。`POST /api/discover` 接受 `application/x-ndjson` 响应格式，逐步返回信源状态、样本和最终预览。 |
| 意图与采集 | [检索路由](intel/news.py)识别查询主题，按主题并行读取 Google 新闻、Bing 新闻和 RSS/Atom 订阅。专项适配器读取 [F1 官方赛果](intel/f1_results.py)及[上海黄金交易所 Au99.99 日行情](intel/gold_quotes.py)。 |
| 监测与交付 | [监测引擎](intel/engine.py)按照观察窗口、独立记录数与来源数研判。正式检查保存证据和事件，[今日情报](intel/inbox.py)归并相似报道并展示信源故障，[交付模块](intel/delivery.py)处理 macOS 桌面提醒与 Markdown 日报。 |
| Chat 与记忆 | [任务 Chat](intel/task_chat.py)读取当前任务的证据、历史对话和记忆。模型回复会校验引用 ID，模型不可用时回到本地证据。显式记忆指令由应用直接写入。全局记忆跨任务共享，任务记忆参与本任务的检索和研判。 |
| 持久化 | [SQLite 存储](intel/store.py)维护方案、证据、事件、运行记录、对话、记忆和通知队列。用户确认后才启用持续监测，调度和提醒随本地服务运行。 |

### Agent 工作流

[Agno 工作流](intel/workflows.py)负责检索分流和任务对话。监测工作流依次收集窗口数据、研判、提交结果，手动与定时检查使用同一入口。[证据问答 Agent](intel/evidence_agent.py)通过现有 Codex CLI 或兼容 HTTP 接口生成结构化回复，应用校验引用后保存。Agno 遥测在这些流程中关闭。

检索预览在 SQLite 中保留 30 分钟，最多 32 份。客户端持有预览 ID 时可在后端重启后继续确认。创建任务、导入证据和登记确认结果在同一事务中完成。

1. 输入目标并查看检索过程。预览中可以核对新闻原文、命中的关注词及读取失败的信源。
2. 确认监测方案。可按主题调整来源、检查频率和阈值，并先试跑查看触发结果。
3. 在任务概览中查看趋势、证据与事件，或用 Chat 追问。全局偏好可以说「记住：回复尽量简短」，任务专属笔记可以说「任务记忆：关注车手变动」。

首页和侧栏的「全局助手」提供独立对话，使用当前工作区的全部全局记忆和各任务保存的笔记。显式保存的个人偏好会同步到任务 Chat，任务笔记保留所属任务。普通提问使用同一模型配置。

在首页或工作台输入公共新闻主题并选择 **「团队研判」**，即可启动 Agno Team。Agno Team 负责人依次委派检索员和核查员。检索员调用新闻搜索工具，核查员引用订阅标题或摘要的原文摘录并标注支持、证据不足或冲突。负责人只基于通过核查的主张汇总。页面展示引用、核查理由和信源状态，运行使用任务 Chat 配置的模型。

## 知识库

输入公开主题，点击「联网找资料并入库」。通用主题检索维基百科的版本化导言，F1 主题还会查询 FIA 官方目录，按赛季和修订号选取运动规则或技术规则 PDF。来源链接随段落保存。核查员在本地无匹配时会用本次公开主题补查并重新检索。

从侧栏打开「知识库」，选择工作区共享或指定任务，上传 UTF-8 Markdown 或文本型 PDF（单文件上限 5 MB）。SQLite FTS5 使用 BM25 对段落排序，中文按相邻字符组合建索引。PDF 保留实际页序，Markdown 保留章节和段落位置。同一范围内重复上传相同文件会复用索引，修改后的文件保存为独立版本。

输入关键词可搜索并打开段落。从此页启动「团队研判」，核查员会按主张搜索共享文档和所选任务的文档；从首页或工作台启动时只查共享文档。命中的段落会发送给配置的模型。结果中的 K 编号可打开原文段落，PDF 还可打开对应原页。

在黄金任务 Chat 或全局助手中输入「金价到了 700 元/克提醒我」。Agno 提醒工具将一次性条件存入 SQLite。服务运行时每 15 分钟读取上金所 Au99.99 日收盘价，触及或跨越阈值即在原对话留言。开启桌面提醒时同步排入 macOS 通知队列。可用「查看提醒」「取消提醒 编号」管理。

## 模型配置

把 [配置模板](.env.example) 复制到 `.env` 并选一组配置。任务 Chat 会在下一次提问时读取文件，启动时继承的环境变量优先。

- **Codex CLI** — 使用已通过 ChatGPT 登录的本机 CLI。设置 `LSM_TASK_PROVIDER=codex`，可用 `LSM_TASK_CODEX_BIN` 或 `LSM_TASK_CODEX_MODEL` 指定路径和模型。推理通过该登录连接 OpenAI。
- **OpenAI 兼容接口** — 设置 `LSM_TASK_LLM_ENDPOINT`、`LSM_TASK_LLM_MODEL` 和接口要求的 `LSM_TASK_LLM_KEY`。Endpoint 使用完整的 Chat Completions 路径。OpenAI 官方接口也可用 `OPENAI_MODEL` 和 `OPENAI_API_KEY`。

使用外部模型时，问答会发送当前问题、近期对话、相关任务资料和部分全局记忆。`.env` 与本地数据目录由 Git 忽略。

## 开发验证

```sh
.venv/bin/python -m unittest discover -s tests -v
```

测试覆盖信源解析、监测和简报、任务范围隔离、跨任务记忆及引用校验。情报研判的职责拆分参考了 [BettaFish](https://github.com/666ghj/BettaFish)。
