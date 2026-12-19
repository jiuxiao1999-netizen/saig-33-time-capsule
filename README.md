# Mark 印时间胶囊 · 写给十年后的自己

SAIG #33 · T06 · v1.0.1

从今天想说的事聊起。满两轮可点「帮我整理成信」，默认生成温暖书信。第四轮只会高亮按钮，想多聊几句可以继续到第十二轮。三分钟是提示时间，超时仍可完成。点一句整理稿就能高亮原话。改好标题、正文、落款，再选明信片、设口令、亲自确认。

## 本地启动

需要 Python 3.12、简体中文字体和现代浏览器。以下命令在项目根目录运行。首次安装可使用已有 wheel 缓存，离线环境也可用 `pip install --no-index --find-links WHEEL_DIR -r requirements.txt`。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
OFFLINE_ONLY=1 sh scripts/start.sh
```

访问 [创作台](http://127.0.0.1:8734/)、[我的胶囊](http://127.0.0.1:8734/mine.html)、[公开时光墙](http://127.0.0.1:8734/gallery.html) 或 [健康检查](http://127.0.0.1:8734/api/v1/health)。首次启动创建数据目录和三封系统虚拟示范信。默认仅监听本机。不要双击 HTML，页面依赖同源 REST 服务。`DEMO_FALLBACK=1` 也可强制离线。

| 目录 | 用途 |
| --- | --- |
| `frontend/` | 四个独立页面（创作台、我的胶囊、专属卡片、公开时光墙），共用本地 CSS、ES 模块、SVG、系统字体。无构建步骤、CDN 或第三方脚本 |
| `backend/` | FastAPI、模型适配、原话校对、SQLite、配图、QR 与 NDEF 生成 |
| `data/` | 运行时创建。会话、胶囊、审计、写卡记录和配图，禁止作为静态站点发布 |
| `tests/`、`scripts/` | 后端测试、启动、浏览器验收、PDF 和脱敏打包 |
| `docs/` | [五分钟演示稿](docs/DEMO_SCRIPT_5MIN.md) 和 [A4 交付说明源页](docs/DELIVERY_ONEPAGER.html) |

## 真实数据流和授权边界

- **草稿暂存于当前会话 · 本人勾选确认后才正式封存胶囊**。每次创作从 `/api/v1/sessions` 开始。陪聊和草稿写入 SQLite `sessions`，确认前不会写入正式 `capsules` 表。关闭标签页不会删除服务端会话。本版本未提供自动清理、找回口令或端到端加密。
- 温暖书信、原话轻顺、极简便签使用同一批原话。逐句对照可检查原意，忠实度评分只针对生成稿，不随手工编辑重新计算。
- 确认勾选并输入 4–32 位口令后，`POST /api/v1/capsules` 创建私密记录和 1200 × 1600 PNG。照片在浏览器重新编码清理 EXIF，服务端再解码合成。图上有 AI 辅助标识和 PNG 元数据。十年日期是纪念日，本人随时可以解锁预览。
- 无令牌先查脱敏 `/meta`，私密正文、配图和 .ndef 无权读取时返回 403。本人可用口令或 `#k=` 令牌解锁，后续以请求头鉴权。页面移除地址栏片段，令牌仅放在当前页面内存中。请保存卡片地址与口令，勿分享含令牌链接，持有人能阅读、公开和撤回。主题偏好存在浏览器本地。
- 公开前需本人再次勾选知情同意。公开范围含标题、落款、正文、创作原话和照片。可撤回并核对审计记录，已被下载的副本无法收回。仅测试时使用虚构内容。
- 二维码与模拟碰卡打开卡片地址；写卡与 .ndef 文件另含编号及启封日期，不含口令或管理令牌。NTAG213 容量检查含格式开销。兼容的 Android Chrome 在 HTTPS 和用户授权下可使用 [Web NFC](https://developer.chrome.com/docs/capabilities/nfc)。桌面可下载载荷、复制链接或模拟碰卡。模拟只打开同源卡片，不等于实卡验收。手机不能用电脑的回环地址，写入前配置手机可达的 HTTPS 域名。语音输入仅启用支持本地识别且具备中文语音包的浏览器。

## 模型与协作

DeepSeek 的[官方 API 说明](https://api-docs.deepseek.com/zh-cn/)注明 `deepseek-flash` 对应 **DeepSeek-V4.1-Flash-1214**。参考[模型与价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing)。别名指向可能随服务升级变化。模型为可选远程服务，未随项目分发。

仅在允许向模型提供方发送对话时，关闭强制离线并通过服务器进程环境注入 `LLM_API_KEY`。前端不持有密钥。服务端通过 httpx 调用 `/v1/chat/completions`。未配置、超时、接口失败或回复校验未通过时可使用本地抽取整理。顶部徽章在请求后根据实际返回的 `ai_provider` 与 `ai_model` 更新。断网验收不能证明线上模型调用成功。

| 变量 | 默认或用途 |
| --- | --- |
| `LLM_BASE_URL`、`LLM_MODEL` | `https://api.deepseek.com`、`deepseek-flash` |
| `LLM_FALLBACK_MODELS`、`LLM_TIMEOUT_SEC` | `deepseek-v4.1-flash-1214,deepseek-chat`、8 秒 |
| `OFFLINE_ONLY`、`DEMO_FALLBACK` | 任一为 1 时仅用本地引擎 |
| `CAPSULE_DATA_DIR`、`FRONTEND_DIST_DIR` | 默认项目下的 `data`、`frontend` |
| `PUBLIC_BASE_URL` | 默认按请求推断。部署时固定为自己的短 HTTPS 站点根地址 |
| `PORT` | 启动脚本默认 8734，隔离复验 8735 |

**AI 协作分工占比**按交付范围估算，用于说明责任分配，未经工时计量。人工提出任务和红线，最终验收由交付方完成。

| 工作范围 | 估算占比 |
| --- | ---: |
| AI 协调与契约、集成验收设计 | 10% |
| AI 后端、模型、图像、NFC、接口单测 | 45% |
| AI 前端、交互、端到端验收、文档与交付脚本 | 45% |

## 云服务器前后端分离

1. 在 Linux 服务器创建无特权服务账户。安装 Python 3.12 和中文字体（如 Noto Serif CJK SC）。把代码放在 `/opt/markin`，按本地步骤建虚拟环境。将 `frontend/` 内容单独部署到 `/srv/markin`，只让 Nginx 读取静态目录。
2. 将 `/var/lib/markin` 设为仅服务账户可读写，放在站点目录之外。由进程管理器在 `/opt/markin` 运行下列命令。给域名配置有效 TLS 证书并替换示例域名。外网只开放 HTTPS，后端保持回环监听。切换到线上模型前确认用户已获知数据流向。

```sh
CAPSULE_DATA_DIR=/var/lib/markin FRONTEND_DIST_DIR=/opt/markin/no-static \
PUBLIC_BASE_URL=https://capsule.example.org OFFLINE_ONLY=1 sh scripts/start.sh
```

3. 将下列配置加入对应的 Nginx HTTPS `server` 块，检查配置后再生效。反代保持原始 API 路径，勿把数据库、配图目录或项目根作为网站目录。

```nginx
root /srv/markin;
index index.html;
client_max_body_size 4m;
location / { try_files $uri $uri/ =404; }
location /api/ {
    proxy_pass http://127.0.0.1:8734;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_cache off;
    access_log off;
}
```

4. 核对健康检查、三张示范卡、未授权拦截与手机扫码地址。正式承载私密数据前，按实际环境完善访问限速、备份加密、会话保留周期及删除流程。SQLite 使用 WAL，备份时使用一致性快照并包含对应配图。交付包只含应用代码和演示资料。

## 复验与制作交付包

后端单测运行 `.venv/bin/python -m pytest -q tests`。浏览器脚本使用现代 Node.js（建议 22 或以上）、playwright-core 和本机 Chrome 或 Chromium。可指定 `PLAYWRIGHT_PATH` 为模块目录、`CHROME_PATH` 为可执行文件。未指定时探测项目、本机运行时及全局安装。Linux 打印前安装中文字体。

**只在测试库运行 E2E**。脚本会创建并短暂公开两封虚构信，再撤回。两个终端均在项目根目录，使用同一隔离目录。先在终端一启动服务。

```sh
CAPSULE_DATA_DIR="$PWD/runtime-e2e" PORT=8735 OFFLINE_ONLY=1 \
PUBLIC_BASE_URL=http://127.0.0.1:8735 sh scripts/start.sh
```

在终端二执行以下命令。

```sh
CAPSULE_DATA_DIR="$PWD/runtime-e2e" node scripts/e2e_verify.mjs
node scripts/build_pdf.mjs
sh scripts/package_release.sh
```

验收脚本读取隔离库正式表行数，覆盖 1440 × 900 和 390 × 844 两个视口，输出 8 张双倍分辨率 PNG、严格一页 A4 PDF 和 `deliverables/SAIG_33_MarkIn_TimeCapsule_v1.0.0.zip`。设置 `VERIFY_ONLY=1` 可仅在内存校验产物，E2E 仍会在隔离库创建测试记录。打包只收录指定源码、测试、文档及上述导出件，检查常见密钥格式和个人主目录路径。请另外人工核对截图内容，避免用真实私信演示。

## 主要开源组件许可证

| 组件 | 使用范围 | 许可 |
| --- | --- | --- |
| FastAPI、Pydantic | 接口与参数校验 | MIT |
| Uvicorn、Starlette、httpx | 服务、路由及模型请求 | BSD-3-Clause |
| Pillow | 照片清理、PNG 合成 | MIT-CMU |
| resvg_py | SVG 渲染 | MIT |
| SQLite | 数据持久化 | 公有领域 |
| pytest | 后端测试 | MIT |
| Playwright Core | 浏览器复验与打印 | Apache-2.0 |
| Node.js | 脚本运行时 | MIT，含第三方声明 |

Python 直接依赖版本见 `requirements.txt`。浏览器、操作系统字体、模型权重、依赖安装目录和真实运行数据均不随包分发。版本变化见 [CHANGELOG](CHANGELOG.md)。
