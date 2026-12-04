# Flow Studio · 你的推特指挥官

本地优先的单账号运营工作台。作为独立应用收录在六扇门仓库中，单独启动 Node 前端和 Python 后端。[项目介绍](../../docs/flow-studio.md)

## 本地启动

准备 Node.js 20+、uv、Python 3.12 和支持文件锁的 macOS 或 Linux 环境。在本目录打开两个终端。

```sh
cd backend
uv sync --locked --python 3.12
uv run uvicorn app:app --host 127.0.0.1 --port 8768
```

```sh
cd frontend
npm start
```

浏览器打开 [本地首页](http://127.0.0.1:8767/)。首次进入工作台时，从应用目录的 `.local/setup-code` 读取一次性设置码，在登录页设置管理员用户名和密码。首页、历史选题回放和排期预览可以先体验；点击保存计划后排期才启用。

## 按需配置

| 后端设置 | 用途 |
| --- | --- |
| `FLOW_STATE_DIR` | 私有状态目录，默认应用目录下的 .local。包含运行检查点、会话和时钟。 |
| `FLOW_HANDBOOK` | UTF-8 编辑手册，默认使用随仓库提供的示例。保留“当前版本 1.0”这样的版本行。 |
| `FLOW_ANALYTICS_DIR` | 自己的 X Analytics CSV 导出目录。没有导出时看板显示缺数据。 |
| `FLOW_X_OWNER`、`FLOW_X_CLIENT_ID` | 本人 X 用户名和自己的公开 PKCE 应用 Client ID。配置应用回调为 http://127.0.0.1:18763/callback，重启后从账号设置进入授权。 |
| `FLOW_X_AUTH_DIR` | OAuth 凭据保存目录，默认 .local/x-auth。 |
| `FLOW_LEDGER`、`FLOW_ARTICLE_DIR` | 可选的发布台账和按日期存放 article.md 的文章目录。 |

审稿、运营建议和互动决策调用本机已登录的 Codex CLI。X 接口的可用性取决于自己的权限、余额和平台条件；AI 自动回复还需要平台书面批准。确认已获得批准后，在状态目录的 x-reply-approval.txt 登记批准依据。原始发文由操作者在 X 完成。此应用面向单管理员本地部署，默认监听回环地址。重置本机管理员密码可在 backend 目录运行 `uv run python sessions.py reset-password`。

前端和 API 通过同源 /api 网关通信。backend/langgraph.json 导出 editorial 与 operations 两张图。在 backend 中运行 `uv run langgraph dev --no-browser` 可独立调试图。用于定时备稿的另外两个桌面任务不包含在仓库中。
