---
doc_id: fusion-office/readme
product: fusion-office
class: app
entry: guided-ui
doc_type: readme
title: { zh: "Fusion Office 总览（中文）", en: "Fusion Office" }
audience: end-user
status: draft
version: 0.1.0
updated: 2026-11-07
owner: "@dahai"
source_of_truth:
  - README.md
---

# Fusion Office

面向 Fusion 生态的本地优先办公套件。

五个浏览器应用共享一套存储层和一个 AI 客户端，全部在本机运行，并通过
`fusion-gateway` 挂载到 Fusion 联合 Web Shell。

## 包含内容

| 应用 | 用途 | 来源 |
| --- | --- | --- |
| `apps/documents` | 文字处理，支持 `.docx` 打开保存、修订、批注、拼写检查 | MIT，迁移自 HeyPuter/everything |
| `apps/spreadsheet` | 电子表格，支持公式、图表、透视表、`.xlsx` | AGPL-3.0-only，迁移自 HeyPuter/everything |
| `apps/presentation` | 幻灯片编辑，支持 `.pptx` 和 AI 生成演示文稿 | MIT，迁移自 HeyPuter/everything |
| `apps/pdf` | PDF 阅读、批注、表单填写、OCR、AI 助手 | MIT，迁移自 HeyPuter/everything |
| `apps/pm` | 本地项目管理，包含任务、看板、时间线 | MIT，迁移自 HeyPuter/everything |
| `packages/storage` | 本地优先文件存储：File System Access API、OPFS 回退、IndexedDB 索引，可选 artifacts-engine 写穿镜像（`configureRemote`，fail-soft；会话 id 按账号稳定，文件跨浏览器跟随账号，issue #120；`readRemoteFile` 可回拉被逐出的文件；`reconcileRemote` 修复漂移并回拉其他浏览器写入的文件；`wireShellRemote` 接入 shell 会话，issue #71） | 本项目 |
| `packages/ai-client` | 面向 `fusion-gateway` 的 OpenAI 兼容客户端，支持流式、工具调用、JSON、共享 agent 循环 | 本项目 |

每个应用都是纯静态 Vite 构建产物。没有服务端组件，没有账号系统，也不依赖云服务。
文件保存在用户选择的目录或浏览器的源私有文件系统中。

## 架构

```text
apps/documents  apps/spreadsheet  apps/presentation  apps/pdf  apps/pm
        |                |                |             |         |
        +----------------+----------------+-------------+---------+
                                   |
                         packages/storage   packages/ai-client
                                   |                |
                        FSA / OPFS / IndexedDB     |
                                                   |
                                          fusion-gateway :11432
                                                   |
                                            fusion-mlx :11434
```

- 每个应用是独立的 Vite 入口。Vite 使用相对 `base`，因此同一份构建既能独立运行，
  也能挂在网关的 `/shell/<id>/` 前缀下。
- `packages/storage` 每个会话只解析一次可写根目录：浏览器支持时使用 File System
  Access API 目录选择器，否则使用 OPFS。用户关闭选择器，或浏览器在没有用户手势时
  直接中止选择器，同样回退到 OPFS，应用不会因此不可用。IndexedDB 中维护尽力而为的
  路径、大小、修改时间索引，用于列表展示。读取尚不存在的目录返回空列表，stat 缺失
  目录下的路径返回 `null`，首次启动不会记录 not-found 错误。
- `packages/ai-client` 是访问模型的唯一通道。它调用 OpenAI 兼容的
  `/v1/chat/completions`，默认地址为 `http://127.0.0.1:11432`，不在应用内嵌入模型逻辑。
  它是可安装的包（issue #65）：以 `@fusion-office/ai-client` 发布到 npm，
  网关契约见 `packages/ai-client/README.md`；下游包通过 `VITE_FUSION_SHELL_PORTS`
  扩展 shell 托管端口集合。同包的 `createAgent` 提供文档、PDF、项目三个助手共用的工具循环。
  角色内核、执行状态机、技能包、应用提示词组装及 L0/L1/L2 风险门控位于独立的
  [`@fusion/prompt-kernels`](https://github.com/dahai80/fusion-prompt-kernels)
  仓库（issue #139）；五个应用和 `createAgent` 均使用固定的 `v0.1.0` tag。
  `packages/ai-client` 不再保留或转发这些编排层提示词模块。
  当带工具的流式响应结束时没有任何工具调用（部分 Anthropic 协议中转层会丢弃
  工具调用增量），`chatStreamEvents` 会以非流式方式重试一次并恢复工具调用。
- AI 请求由网关 API Key 管控。浏览器构建在编译期读取 `VITE_FUSION_GATEWAY_KEY`。
  PDF 和项目 AI 入口会先检查 `isConfigured()` 并在缺少配置时明确说明，不会发送请求；
  其余应用则把网关错误显示在各自的界面中。

## 环境要求

- Node.js 22.18 及以上，npm 10 及以上。
- 使用 File System Access API 需要现代 Chromium 内核浏览器；Safari 和 Firefox 会回退到 OPFS。
- 可选：本机 `127.0.0.1:11432` 上运行 `fusion-gateway`，并加载对话模型，用于 AI 功能。

## 快速开始

```bash
npm install
npm run build
npm run dev:documents
```

`dev:documents` 可以换成 `dev:spreadsheet`、`dev:presentation`、`dev:pdf` 或 `dev:pm`。
每个开发服务器会打印自己的地址。数据保留在打开该地址的浏览器配置中。

生产构建挂到联合 Shell 的方法见下一节。

## 通过 fusion-gateway 使用 AI

AI 调用统一走 `@fusion-office/ai-client`。启动开发服务器或构建前设置环境变量：

| 变量 | 默认值 | 含义 |
| --- | --- | --- |
| `VITE_FUSION_GATEWAY_URL` | `http://127.0.0.1:11432` | 网关地址 |
| `VITE_FUSION_GATEWAY_KEY` | 空 | 以 `Authorization: Bearer` 发送的 API Key |
| `VITE_FUSION_MODEL` | `mlx-community/Qwen3.8-27B-8bit` | 默认对话模型 |
| `VITE_FUSION_CUSTOMER_MODE` | 未设置 | 设为 `1` 隐藏各应用的模型下拉框（issue #29） |

将 `.env.example` 复制为应用目录下的 `.env.local`（或在 Shell 中导出变量），把网关
API Key 填入 `VITE_FUSION_GATEWAY_KEY`。Key 会被编译进浏览器产物，因此必须使用受限
Key，禁止使用 master key，禁止提交 `.env.local`。当 `VITE_FUSION_GATEWAY_KEY` 与
`FUSION_ADMIN_KEY` 相同时 `npm run build` 会直接拒绝构建（issue #23）：admin key 在
网关 Key 平面上不设限额（`rpm: 0` / `tpm: 0`），编译进产物等于把主凭据交给任何下载
产物的人。在 Union Shell 内完全不需要烘焙 Key——AI 请求走会话门控的
`/api/v1/shell/chat/completions`，自带按用户配额与模型策略。

`npm run dev` 期间，`@fusion-office/ai-client` 请求同源的 `/__fusion_gateway`，由各
Vite 配置把它代理到网关（`dev/gateway-proxy.mjs`）。网关的 CORS 白名单不包含任意本地
开发端口，直连会因预检被拒而表现为 `Failed to fetch`。生产构建仍直接访问
`VITE_FUSION_GATEWAY_URL`。

### 助手面板外观

五个应用的助手面板（documents、spreadsheet、presentation、pdf、pm）遵循
`office-research/prototypes/02-agent-panel.html` 与 `03-spreadsheet-agent.html`
的 agent 面板原型：用户消息在左侧灰色气泡中，回复在着色气泡中，每次工具调用
渲染为独立卡片并带细节行，需要确认的写入以琥珀色确认卡呈现（先说明动作再
允许/跳过）。配色跟随各应用主题，含暗色模式。documents 面板对可见步骤列表做了
展示层过滤（issue #55）：零效果编辑（空 `insert_text`）直接隐藏，连续相同的
读取折叠为一条并带 ×N 计数徽标 —— 完整记录保留在控制台与 agent 步骤日志中，
仅影响展示。

### 选择模型

每个助手面板都有模型下拉框，列出网关提供的模型（`GET /v1/models`，已加载的排在前面）。
选中后按应用保存，未显式指定模型的所有调用都用它，刷新后仍然生效。在联合 Web Shell 内，
应用没有自己的选择时跟随 shell 的模型偏好（`fusion.shell.model` 交接键，调用时读取——
shell 侧修改无需重建即生效）。提供哪些模型、每个 API Key 允许用哪些，由网关侧决定（每个
key 的 `allowed_models`、fusion-gateway 的后端路由），不在本仓库配置。没有网关 Key 时
下拉框不出现，使用 `VITE_FUSION_MODEL`。应用由 shell-serve 固定端口（11485-11489）提供
时，AI 请求经服务端同源 `/__fusion_gateway` 中转，不会被网关 CORS 白名单拦截。在联合
Shell 内，应用没有自己的选择时还会向网关请求平台模型策略的解析结果（shell 会话下的
`GET /api/v1/shell/model-policy`：模块覆盖 > 用户偏好 > 租户默认，同时返回生效的
allowlist 与隐私模式；成功缓存 5 分钟、失败缓存 60 秒，租户默认的修改无需重建即可在
几分钟内生效）。Shell 内的策略平面为 fail-closed，与网关的租户闸门保持一致：策略
读取失败、或策略未配置非空 allowlist 时，不提供任何模型——下拉框清空并隐藏，也不会
发送任何模型名。独立/开发模式没有策略平面，继续使用构建期默认值。非空 allowlist
还会剔除兜底项和列表外的已存选择；可选模型只剩一个时下拉框直接隐藏。网关在推理侧执行同一租户策略，下拉框并非唯一的闸门
（fusion-gateway #511）。构建期设置 `VITE_FUSION_CUSTOMER_MODE=1` 会彻底移除所有面板的模型
下拉框（issue #29）：模型选择属于管理员职责，解析链路——显式指定、已存选择、shell 偏好、
策略、构建期默认值——保持不变。当解析链路没有任何模型可发送时（allowlist 为空的
fail-closed 策略，或没有默认值），请求在离开浏览器前即失败，并提示用户联系管理员
（issue #28），而不是发出 `model: ""` 后收到网关的报错。allowlist 中的模型即使不在网关 `/models` 目录里（例如云目录下的本地
MLX 模型）也会以未加载项的形式钉住下拉框（issue #13）；发送链路会把策略生效前的已存选择或
构建期默认值钳制到策略解析模型，而不是发出去必然 403（issue #14）。在 Shell 内完全不需要网关 Key：AI 请求走会话门控的
`/api/v1/shell/*` 端点，用 HttpOnly 的 shell 会话 Cookie 认证——打包产物里没有可被
提取的密钥，用量按用户归因（配额与模型策略生效）。静态 Key 的 `/v1/*` 路径仅保留给
Shell 之外的独立开发模式，使用时会记录一条警告日志。

各应用的 AI 入口：

- 文档：助手面板通过工具操作当前文档：读取、查找、插入或替换选区、设置格式、插入表格
  或分页符、添加链接。替换选区前会请求确认，每次修改都是一个撤销步骤。语法检查、翻译、
  智能查找、图片提示保持不变。同义词面板会向模型查询词义和同义词（本地 WordNet 静态词表
  作为离线兜底），alt 文本面板可根据图片上下文生成建议描述，工具菜单的"Summarize with
  AI"打开摘要侧栏，一键插入文档顶部（输入上限 20000 字符）。
- 表格：公式生成与解释、数据问答、翻译，以及 `AI`、`TRANSLATE` 等表格函数。错误智能
  标记可让模型解释出错公式（`#DIV/0!` 等，附采样单元格），图表对话框可从选区样本推荐
  图表类型、方向和标题，确认后再插入。助手还有跨会话记忆工具（`grep_rollouts`，
  issue #45/#47）：本地 office-api 服务可达时，可检索历史会话上报的结果
  （"像上周的表格那样"、"之前被拒绝过什么"）；不可达时说明记忆不可用，仅基于
  当前工作簿作答。
- 演示：提示词生成整套幻灯片、助手面板、幻灯片审阅。演讲者备注栏有"Generate with AI"
  按钮（当前页 + 全部页，按 8000 字符负载上限分批，走与备注框相同的编辑/撤销路径）。
- PDF：侧栏 **Ask AI** 是基于当前文件的助手：通过工具读取页面、查找文本、跳转页面、
  调整缩放、添加书签（唯一的修改，可撤销）。两个快捷动作补足剩余场景：**Summarize
  document**（走同样的页数上限做有界读取，输出带页码引用的结构化摘要）和 **Translate
  page**（记住上次目标语言）。扫描件需要先做 OCR。
- 项目：看板标题栏的项目助手可读取并修改项目：新建、更新、移动、归档、删除任务，
  添加检查清单项和评论，添加列。删除任务前会请求确认。任务上的
  **Break down with AI** 仍通过 JSON 回复把任务拆成检查清单。简报面板可从项目状态生成
  **AI 站会摘要**（近期完成、今日到期、逾期与临期风险），快捷添加在已配置时用模型解析
  输入行（标题、列、截止日期），失败回退到机械解析。

文档、PDF、项目三个助手共用 `packages/ai-client/src/agent.js` 的循环：带上工具定义发送
对话，执行模型请求的调用，把结果回传，并在限定轮数内结束。各应用自己维护工具定义与执行器。

### 长上下文纪律

所有助手遵循同一套四条规则，保证长会话在本地模型上保持快速、低成本：

1. 文档内容从不整体发送。首条用户消息只带简短的快照摘要（计数、大纲、选区）；助手
   通过带上限的读取工具按需取区域（文档 `read_document` 区间、表格 `read_range`、
   PDF `read_pages`、项目 `list_tasks`、演示 `read_slide`）。
2. 系统提示词永远是第一条消息，且对话开头保持稳定，让模型的提示词前缀缓存持续命中。
3. 每个读取工具都有返回上限，截断时会说明截断了什么以及如何继续（例如 20000 字符
   选区上限、14000 字符 PDF 页面上限、300 条任务列表上限、100 页幻灯片列举上限）。
4. 被淘汰的旧轮次和旧工具结果由一条滚动变更日志替代：工具上报的每次修改变成一行
   （`- Set the cell (Sheet1!B2)`），最多保留 100 条，紧跟在系统提示词之后注入，助手
   无需重放原始历史也能记住自己做过什么。

### 结果信号（issue #33）

每次确认或失败的助手操作都会上报到训练数据面。`createOutcomeReporter`
（`packages/ai-client/src/outcomes.js`）按 rollout-tap schema v1 形状把每条结果
POST 到 office-api 的 `POST /v1/outcomes`，由其追加到 fusion-trainer
`rollout_ingest` 无需改动即可消费的 JSONL sink。信号与默认奖励和 trainer 的映射
一致：`task_success`/`user_accepted` = 1.0，`user_edited` = 0.5，
`user_rejected`/`error` = 0。共享 agent 循环在确认时上报
`user_accepted`/`user_rejected`，回合结束上报 `task_success`/`error`；
spreadsheet 的 plan-apply 核心上报同样信号，documents 在用户撤销回合改动时上报
`user_edited`。每个 agent 回合铸造一个 rollout id，并随每条 chat 请求以
`X-Fusion-Rollout-Id` 请求头发送，网关的 rollout tap 与应用上报的结果即可按回合
关联。上报为 fire-and-forget（按 rollout
事件幂等，失败只记日志），绝不阻塞用户操作。消息内容默认脱敏为 `[redacted:N]`，
仅当 reporter 以 `contentMode: "raw"` 构建时保留原文。

用真实已加载模型做端到端验证：

```bash
FUSION_GATEWAY_KEY=<受限-key> node scripts/verify-ai.mjs
```

脚本依次检查模型注册、普通对话、流式对话、工具事件流、PDF 与项目 JSON 路径，以及文档、
表格、演示、PDF 助手面板的真实适配器路径。加载浏览器模块时只使用 jsdom，不启动浏览器。
任一步失败都会以非零状态退出。

## 联合 Web Shell 集成

每个应用自带 `web/manifest.json`，通过 `POST /api/v1/shell/manifests` 注册到
`fusion-gateway`。网关把 `/shell/<id>/` 反向代理到应用的上游静态服务器，并要求
Shell 会话令牌，而不是 API Key。

五个清单共用 `"group": "fusion-office"`，组标题为 `Fusion Office`，联合 Shell 因此
显示一个一级菜单，二级按 `sort` 1 到 5 排列：文档、表格、演示、PDF、项目。模块
`id`、`path`、`entry` 保持不变，仍是稳定的接口契约。分组菜单需要支持清单 schema v2
（`group`）的 Shell；旧版 Shell 仍按扁平列表展示。

`scripts/shell-serve.cjs` 会为五个已构建应用各启动一个静态服务器，固定端口
11485-11489（已登记 `architecture/port-registry.yaml`），注册清单、定时心跳，并在
退出时注销。`start.sh` 按fusion-supervisor 生命周期协议封装，admin key 依次从环境
变量、`.env.local`、网关配置解析：

```bash
./start.sh start | stop | restart | status | log
```

启动前会先做"先登记后启动"自检：确认 `architecture/port-registry.yaml` 存在
`fusion-office` 条目，端口未登记则拒绝启动。`FUSION_REGISTRY` 可指向其他注册表
副本，`FUSION_SKIP_REGISTRY_CHECK=1` 跳过检查，注册表文件缺失只告警（独立部署
场景）。

直接运行（同样固定端口）：

```bash
FUSION_ADMIN_KEY=<admin-key> node scripts/shell-serve.cjs
```

fusion-supervisor 在跑时，`fusion-sv up fusion-office` 即可托管：崩溃自动重启、健康
历史、Web 控制台；`fusion-sv down fusion-office` 停止。

一次性路由冒烟检查需要再加 master key，用于派生 Shell 会话密钥：

```bash
FUSION_ADMIN_KEY=<admin-key> \
FUSION_GATEWAY_MASTER_KEY=<master-key> \
node scripts/shell-serve.cjs --smoke
```

冒烟流程会注册每个模块，用短期会话令牌请求 `/shell/fusion-office-<app>/`，校验
HTML 应用根节点和一个带哈希的静态资源，然后注销全部清单并退出。两个 Key 只存在于
环境变量中，不会写入仓库。

### 独立可执行文件

套件同时提供每个平台的单文件可执行程序（linux-x64、win-x64、darwin-arm64、
darwin-x64）。`scripts/build-sea.mjs` 把五个已构建应用及其清单打包为 Node
single-executable-application 资产；`scripts/shell-serve.cjs` 直接从二进制内部
读取这些资产，无需任何其他文件即可在固定端口提供全部五个应用。

```bash
npm run build            # 先构建五个应用
npm run sea:build        # 需要 Node >= 26.7；输出 dist-sea/fusion-office
FUSION_ADMIN_KEY=<key> ./dist-sea/fusion-office
```

union shell 网关不可达时，可执行程序仍在 11485-11489 提供全部应用，并记录
"未注册 shell" 的日志继续运行。推送 `v*` 标签会触发
`.github/workflows/release.yml`，构建四个平台的可执行文件并附到 GitHub
release。网关反代与 AI 调用仍要求可达的 `FUSION_GATEWAY_URL`（默认
`http://127.0.0.1:11432`）。

### 来自其他 Fusion 模块的深链接交接

其他 Fusion 模块（首个调用方是 fusion-design）通过应用自身的 URL 打开生成的文档
或幻灯片。内容放在 URL fragment 里，不经过任何服务器，应用保持纯静态；交接只在
应用打开时生效，保存仍走应用自身流程（先选工作区目录，再写文件）。

文档 — 打开一篇已带有内容的新文档（issue #6）：

```text
#/new?title=<名称>&body=<URL 编码的内容>&format=html|markdown|text&source=<模块>
```

- `format` 默认 `markdown`；`md`、`txt`、`plain` 是同义写法。
- `name` 是 `title` 的同义词。`source` 仅记录在浏览器日志中。
- 内容走与拖入 Markdown、HTML、纯文本文件相同的导入路径。上限 1,000,000 字符，
  超出会报可操作的错误；更大的产物应改用文件方式传递。
- `#/new/<template>` 模板参数与 `body` 同时出现时忽略模板。

演示 — 打开演示库并预填"描述你的演示文稿"输入框：

```text
#/home?prompt=<URL 编码的提示词>&source=<模块>
```

提示词只是预填，不会自动生成：写整份演示要花模型调用，仍由用户按下生成。提示词
上限为输入框的 4,000 字符。

两个应用对缺少参数的深链接不作处理，未知参数不改变行为。

## 静态资源体积（issue #12）

内置字体以 WOFF2 格式发布。TTF 原件保留在 `apps/<app>/public/fonts/`，供字体度量测试和
`PROVENANCE.md` 中的 SHA-256 来源记录使用；Vite 构建会把它们从 `dist` 剔除
（`dev/strip-ttf-dist.mjs`），运行时只加载 `scripts/convert-fonts.py` 生成的 `.woff2`
转换件（fontTools，无损转换——不裁剪字形，度量表不变）。`npm run build` 还会为 `dist`
中所有大于 1 KB 的可压缩文件生成 `.gz` 伴生文件（`scripts/gzip-dist.mjs`），
`scripts/shell-serve.cjs` 在客户端接受 gzip 时直接返回 `.gz` 伴生文件，
窄带宽链路只需传输压缩后的字节，服务端也无需逐请求压缩。重资源
（`fixtures/`、`thesaurus/`、`dictionaries/`、`ocr/`）只在对应功能被使用时才拉取，
不进入首次打开路径。

## 构建与测试

```bash
npm run build            # 顺序构建五个应用
npm test                 # 顺序运行五个 vitest 套件
npm run build -w apps/pdf
npm test -w apps/pdf
npm test -w apps/pdf -- tests/ai-panel.test.js
```

根测试脚本默认把每个 Vitest lane 限制为 4 个 worker，避免大型本地测试套件
过度争用 CPU。可通过 `VITEST_MAX_WORKERS` 覆盖该默认值。在 Node 25 及更高版本上，
脚本还会传递 `--no-experimental-webstorage`，让 Vitest worker 使用 jsdom 的
`localStorage`。

`npm install` 会为演示应用执行 `patch-package`，并链接共享测试依赖。五个应用都有
浏览器端到端套件，需要安装 Playwright 浏览器：

```bash
npx playwright install
npm run test:browser -w apps/documents
npm run test:browser -w apps/spreadsheet
npm run test:e2e -w apps/presentation
npm run test:e2e -w apps/pdf
npm run test:browser -w apps/pm
```

每个应用都有一个 `assistant-tools` 浏览器用例，通过真实界面驱动助手的全部工具。
用例在页面内用模拟网关应答模型的请求，因此不需要 API Key、网关或已加载模型。文档应用
使用自带的开发桩；其余应用把网关的补全端点接到脚本化的流式事件上。

文档能力服务有独立的 Python 测试套件：

```bash
cd services/office-api
python -m pytest tests -q
./start.sh start          # 127.0.0.1:11492
./start.sh stop
```

## 鸿蒙应用（HarmonyOS HAP）

`harmony/` 目录内是原生 HAP 工程（issue #165 第三阶段）：首页列出五个应用，
每个应用由一个 ArkWeb `Web` 组件打开，数据来自仅绑定 `127.0.0.1` 的回环
HTTP 服务器（端口 18480-18489），从 rawfile 提供打包进去的静态构建产物，
不访问云端，也没有任何外部网络请求。

```bash
npm run harmony:build    # 把五个应用构建产物暂存到 harmony rawfile
cd harmony
DEVECO_SDK_HOME=/Applications/DevEco-Studio.app/Contents/sdk \
  /Applications/DevEco-Studio.app/Contents/tools/hvigor/bin/hvigorw \
  assembleHap --mode module -p product=default --no-daemon
./sign_hap.sh            # 用本地调试签名材料在 hvigor 外完成签名
```

签名放在 hvigor 外执行，因为该版本 hvigor 的 `signingConfigs` 只接受
DevEco 加密后的密文口令；完整构建/签名/安装流程与材料布局见
`harmony/README.md`。

## 文档能力服务

`services/office-api` 是一个 FastAPI 小服务，向其他 Fusion 项目提供文件能力（首个
调用方：`dahai80/envipermit`），实现 issue #1 的契约：

- `POST /v1/xlsx/parse` — `multipart` 字段 `file`；返回工作表、表格、展平后的合并
  单元格，以及无法可靠识别表头而进入 `unparsed_regions` 的区块。大表模式
  （issue #45）：`mode=sketch` 只返回结构（每表尺寸加各区块的绝对范围、大小、
  表头，不含单元格数据）；传 `sheet` + `region`（如 `B3:F200`）则只解析一个
  局部区域，上限 200,000 个单元格，超限返回可操作的 `422`，且回答绝对范围名
  以便两阶段衔接。高层动作面保持不变 —— 不拆分为原始单元格操作。
- `POST /v1/docx/fill` — `multipart` 字段 `file` 加 `values` JSON；替换段落、表格
  单元格、页眉页脚中的 `{{placeholder}}`，返回填充后的二进制，并带
  `X-Office-Doc-SHA256` 与 `X-Office-Unfilled` 响应头。
- `POST /v1/pptx/parse` — `multipart` 字段 `file`；按幻灯片返回结构化 JSON
  （`index`、`title`、阅读顺序的 `body` 行、演讲者备注 `notes`），内容口径与
  fusion-rag 的 PPTX 抽取一致（issue #32）。
- `POST /v1/pptx/write` — 可选 `multipart` 字段 `file` 加 `slides` JSON 数组；
  每项 `{index?, title?, body?, notes?}` 就地修改第 `index` 页或追加新页，返回
  更新后的二进制，并带 `X-Office-Doc-SHA256`。母版与版式保持不变。传
  `format=markdown` 时 `slides` 字段改为携带 markdown，生成一份全新演示文稿：
  标题开新页、段落填正文、管道表格渲染为真实 pptx 表格 —— 与
  fusion-artifacts-engine 进程内回写同一契约（issue #36）。
- `POST /v1/docx/parse` — `multipart` 字段 `file`；把文档按顺序解析为块
  （`heading` 带层级、`para`、`table` 行），供编辑器导入（issue #35）。
- `POST /v1/docx/write` — `markdown` 表单字段；返回 .docx 二进制并带
  `X-Office-Doc-SHA256`，标题/段落/表格按 markdown 块映射，与
  `/v1/docx/parse` 精确往返（issue #35）。
- 保真门（issue #65）：write/fill 往返按 office-bench 保真语义
  （fusion-bench#67/#68）做锚点校验——所有锚点字符串原样保留，带样式的
  run 与范围外内容不受影响（`tests/test_markdown.py`、`tests/test_docx.py`）。
  在线 office-bench 回归门（基线 71.9%）依赖本机引擎 `127.0.0.1:11432`，
  发布前在 fusion-bench checkout 下跑 `fusion-bench office-bench`，不进 CI。
- 黄金语料门（issue #66 Leg 2）：120 个真实 OOXML 文件
  （`fixtures/office-corpus/`，来自 apache/poi 与 plutext/docx4j 的
  Apache-2.0 测试语料，文件名带 `poi-`/`docx4j-` 前缀，`SHA256SUMS` 锁哈希，
  LFS 存储）每个都必须无错解析且解析结果确定（`tests/test_golden_corpus.py`）。
  带密码的旧版 OLE 工作簿在构建期排除——它们不是 OOXML 包。语料还揪出
  `parse_deck` 不读 `.ppsx` 放映包的缺口，已修复。重建语料：
  `python scripts/build-office-corpus.py <poi-checkout> <docx4j-checkout>`；
  来源与许可见语料内 `SOURCES.md`。LibreOffice 重序列化 oracle 继续推迟，
  等有引擎可跑的环境再上。
- `POST /v1/outcomes` — 应用上报的结果信号记录（rollout-tap schema v1：
  `rollout_id`、`model`、`messages`、`outcome.signal`），追加到
  fusion-trainer `rollout_ingest` 消费的 JSONL sink（issue #33）。
  `schema_version` 2 记录（#48，fusion-trainer#111）新增两个可选字段：
  `env_state`（对象：可重放/重置任务环境的文件路径/哈希与工作目录）和
  `validator`（带版本的 OOXML 级校验器 `{name, version, status}`，status 取
  `untested`/`passing`/`failing` —— trainer 的 validator 审计门读取）。
  两个版本的记录还可携带可选的 `outcome.task_id`（#59，fusion-trainer#116/#117）
  —— 本次运行所属 office 任务的注册表 id，trainer 的 `from-rollouts` 按它
  分组配对 co-rollout。v1 记录仍然有效，两个版本原样追加。
- `GET /v1/rollouts/grep?q=<正则>&limit=<1-100>` — 对同一 sink 文件的 grep 式
  检索：对 JSONL 行做正则匹配，命中行返回解析后的记录（解析失败的行返回
  `record: null`），带行号与 `truncated` 标记，并附 sink 路径与 `exists`
  标志。零新增存储（issue #45）。
- `GET /v1/graph` — 端点注册表之上的实体-工具图（#50，fusion-trainer#111
  CrossEnv）：节点为各端点及其消费/产出的工件类型，边为"产出→消费"的确定性
  连接（可重跑，不经 LLM），并带课程阶段；trainer 在边上合成跨应用任务。
- 分节摄取（W1，#90）：`POST /v1/ingest/extract-sections` 接收
  docx/xlsx/pptx 上传，返回分节内容——标题层级带确定性 `section_id`
  （`sec_` + 标题路径与序号的 sha256）、完整 markdown 与 `doc_sha256`。
  超过 50 MB 必须带 `stream=true`（NDJSON，每行一节，末行 `done` 汇总）；
  硬上限 2 GB。
- xlsx 回写（W2，#90）：`POST /v1/xlsx/write` 把 markdown 写成工作簿——
  标题成为工作表，管道表成为数据行（数值强制转换），与 docx/pptx 写腿对称。
- PDF 与 MS-Project 回写（issue #103）：`POST /v1/pdf/write` 用 reportlab
  把同一套 markdown 契约（标题、段落、管道表）渲染成真正的 PDF，中文走
  内置 `STSong-Light` CID 字体（无需打包 TTF）；`POST /v1/mppx/write` 把
  任务管道表转成 MS-Project XML 交换格式（MSPDI），可被
  Project/LibreOffice/甘特图工具导入——闭源 `.mpp` 二进制诚实排除在外。
  两者都带 `X-Office-Doc-SHA256`、直写镜像与 `artifact_mode`。
- 确定性奖励打分（issue #91）：`POST /v1/rewards/check` 按规则列表对 xlsx
  候选打分——28 条 `excel_answer_*` 取值规则与 10 条 `excel_cell_formula_*`
  公式规则（规则名沿 OfficeRL 命名，arXiv 2612.13448，Apache-2.0；语义按
  fusion-bench 任务族实现）。只给 pass/fail；完整性先行（打不开 = 0.0）；
  `unsupported_rule`/`runtime_error` 响亮失败，绝不静默放行。bench（评测）
  与 trainer（GRPO 奖励）共用同一打分器，消除测量与训练之间的语义漂移。
- Office 文本提取（issue #93）：`POST /v1/extract` 把 pptx/docx/xlsx 上传转成
  `{name, chars, truncated, outline, text, pages}`，供对话上下文读取——
  能力原在 fusion-site 附件路由里用 JSZip 本地实现，现由站点代理本端点。
  pptx 输出 `## Slide N` 分节加每页一行 outline，docx 输出段落文本，xlsx v1
  只读共享字符串。`pages[]` 为 4,000 字符分页，覆盖整段 text。错误诚实：
  `415` 不支持的格式，`422` 损坏或空文件，`413` 超 10 MB 上传上限，文本
  50k 字符截断时 `truncated` 为 true。
- 基于模板的 pptx 生成（issue #95）：`POST /v1/pptx/build` 接收母版上传
  （`template`，可选——不上传时默认使用内置 Fusion-Master-PPTX 作为风格来源，
  16:9 并携带 Fusion 令牌）加页面清单（`slides[]` = `{layout?, title, body[],
  notes?}`），返回组装后的二进制——页面按清单顺序追加到指定版式（版式名
  精确匹配再大小写不敏感匹配；未知名回退默认版式并记 WARNING），占位符由
  python-pptx 原生填充，母版与版式原样保留。实测场景：上传单位风格母版，
  对话起草各页内容，finalize 回合提交页面清单，拿回真正基于该母版的
  .pptx。
- 内置参考母板：`GET /v1/templates` 列出仓库根目录 `templates/` 下的 Fusion 母板
  文件（`Fusion-Master-{PPTX,DOCX,XLSX,PDF}` 与 `fusion-tokens.json`——名称、类型、
  MIME、大小、sha256），`GET /v1/templates/{name}` 返回文件字节（文件名按允许清单
  精确匹配，无路径穿越）。消费方先在此取母板，再按契约 POST 回 `/v1/pptx/build`
  ——或直接省略上传，由 build 默认落到内置 Fusion-Master-PPTX。目录默认取仓库检出内的 `templates/`，可用
  `FUSION_OFFICE_TEMPLATES_DIR` 挪动；部署缺母板时以 `404` 显性报错并提示环境变量名。
  `tests/test_master_templates.py` 钉住内置母板可被无损解析并能跑通 build_deck。
- 跨仓 wire 契约：`GET /v1/contracts/{name}` 返回 `fusion-contracts` 包内 manifest
  允许清单中的原始 JSON Schema，字节与包内文件完全一致；未列出的名称返回 `404`。
  这些跨仓契约不会替换 `/v1/decks/schema` 中更严格的 Office 本地编译器 DeckAST 模型。
- DeckAST 确定性编译器（issue #143 强制租户隔离）：`/v1/decks/*` 的
  编译、manifest、预览、patch、工件下载，以及有状态的 deck MCP 工具都要求
  服务端签发的 `X-Fusion-Caller`（`tenant_id`、`owner_id`、`role`、`exp`）。
  记录创建时绑定租户、所有者、创建时间和 ACL；仅同租户所有者/ACL 成员可访问，
  显式 admin 可跨租户；缺租户/所有者的旧记录隔离，claim 流程尚未提供。
  issue #141 将 deck 记迁入 SQLite WAL 存储（`decks.db` 为唯一事实源，
  `expected_revision` 在 `BEGIN IMMEDIATE` 事务内做 CAS，并发 worker 冲突时
  返回 `409 E_REVISION_MISMATCH` 而非互相覆盖），每 deck 仅保留最近
  `FUSION_OFFICE_DECK_REVISION_TTL`（默认 `10`）个修订描述符，工件字节按
  内容寻址存放于 `blobs/<xx>/<sha256>`（按摘要去重、引用计数、0600 权限）；
  旧版每 deck `state.json` 工作区在首次读取时导入存储并保持可读。
  缺失或无效身份返回 `401`，跨租户访问返回 `403` 并记录调用方、deck、操作、
  时间戳。`start.sh` 要求至少 32 字节的随机
  `FUSION_OFFICE_IDENTITY_HMAC_KEY`，从环境或已忽略的
  `services/office-api/.env.local` 读取；密钥绝不进入浏览器。上游站点签名
  接线跟踪于 dahai80/fusion-site#258。issue #142 为编译、patch 和 HTTP/MCP
  预览新增不透明 `pptx_artifact_id`/`png_artifact_id`、默认 5 分钟有效的签名
  `pptx_url`/`png_url`、摘要和大小；原 `pptx_uri`/`image_uri` 保留为兼容别名。
  `GET /v1/artifacts/{id}` 支持签名查询参数或 Bearer 凭证，响应带准确 MIME、
  `Content-SHA256`、deck/revision 头及 `Cache-Control: private, no-store`；
  下载方校验摘要，不匹配时重试一次再抛出 `ArtifactIntegrityError`，绝不暴露
  宿主机路径。上游 fusion-site 的 VisualQA 消费方仍需在对应仓库完成迁移。
  issue #144 加固 PNG 预览渲染：一次性 LibreOffice profile 预置禁用宏执行，
  渲染前剥离输入包内的 `Basic/`、`Scripts/`、`vbaProject.bin` 与外部
  http(s)/file 关系（阻断渲染期外联），soffice 以 `--norestore
  --nolockcheck --nofirststartwizard` 运行，Linux 上可用 `unshare` 时套
  user+net 命名空间（不支持则仅靠输入净化，fail-soft），soffice/pdftoppm
  各自独立进程组，超时整组 SIGKILL 不留僵尸，另有 1 GiB 内存地板
  `FUSION_OFFICE_API_RENDER_MEMORY_FLOOR_BYTES`——可用内存不足时渲染排队。
  详见 `docs/deck-compiler.md`。issue #145 增加 OOXML 合规门
  （`pptx_validate`）：对每个产出的 `.pptx` 做 zip 结构 lint（重复条目、
  悬空关系、`[Content_Types].xml` 覆盖、危险路径），并在取得 ECMA-376
  第 5 版 XSD 包后（`scripts/fetch-ecma376-xsds.py` 下载到本地缓存，
  经 `FUSION_OFFICE_ECMA376_XSD_DIR` 指向）用 lxml 逐部件校验
  PresentationML/DrawingML/ChartML；CI 的 `office-api-compliance` job
  在 20 个确定性 golden deck 上跑 zip lint + XSD + LibreOffice 往返，
  PowerPoint / Keynote / WPS 无 CI 主机，按
  `docs/pptx-compliance-manual-gate.md` 的清单在发布前手动验证。
- 直写镜像（W3，#90）：markdown 写出把源 markdown 推入 artifacts-engine
  存储（幂等键 `{fmt}:{sha256}`），响应带 `X-Office-Artifact-Id`；引擎不可达
  时降级为 WARNING——镜像失败从不打断写出本身。
- 计划一致性选择（issue #57，SheetAlign arXiv 2611.26069）：documents、
  spreadsheet 与 pdf 的 agent 循环对写入类回合额外采样 2 次（temperature 0.7），比较
  各候选提出的工具计划（键序与顺序不敏感的签名；签名前先做标量规范化——
  `42` 与 `"42"`、`=A1*2` 与 `A1*2` 属良性漂移而非不一致，#61）。一致或不一致都会发出
  `selection` 事件，不一致时打日志，并折入该回合 `task_success`/`error` 的
  outcome detail，tap jsonl 里可见 `consistency k=3 samples=N agreement=<bool>`；
  贪心计划始终执行（尚无工作区沙箱，候选只比较不执行），只读回合保持单次采样
  延迟。面板测试中采样器关闭（与 puter 桩相同的 `MODE === 'test'` 门）。
- `GET /healthz`（别名 `GET /health`，issue #150）、`GET /readyz`。
- 工件信封（issue #53）：每个文档端点都接受可选的 `artifact_mode` 表单字段。
  默认响应保持上面的二进制/内容形态不变。传 `artifact_mode=index+preview` 时，
  写端点改答 JSON —— `{"ok": true, "artifact": {"kind", "name", "size",
  "sha256", "preview": {"type": "text", "content"}}}`，`preview.content` 为重解析
  后前 500 个归一化字符；解析端点保留原有内容并追加同一 `artifact` 块，描述来源
  上传文件。其他取值一律忽略（保持原始行为）。消费方：fusion-link 把
  `response.artifact` 映射为任务结果的 `artifact_refs`，fusion-ops 上行，fusion-site
  控制台据此渲染工件库。
- 超过 100 MB 的上传返回 `413`，格式错误返回 `422`。服务只监听回环地址，不发起
  外部请求。`/v1/docx/snapshot` 推迟到 v0.2。

详见 `services/office-api/README.md`。

## 目录结构

```text
apps/<app>/src        应用代码
apps/<app>/tests      vitest 套件
apps/<app>/web        Shell 清单
apps/<app>/dist       生产构建产物（已忽略）
packages/ai-client    网关客户端
packages/storage      本地优先存储
scripts/              构建、测试、AI 验证、Shell 托管脚本
dev/                  本地开发辅助和验证日志
```

## 配置

| 文件 | 用途 |
| --- | --- |
| `.env.example` | 网关地址、Key、模型的模板 |
| `.env.local` | 本地覆盖，已被 git 忽略 |
| `apps/<app>/web/manifest.json` | 联合 Shell 使用的模块身份 |

应用没有运行时配置接口。变量在构建期通过 `import.meta.env` 读取，运行时只依赖
浏览器环境。

## 存储模型

- 首次写入时通过 File System Access API 请求工作区目录，句柄在当前会话内复用。
- 目录选择器不可用、用户关闭选择器，或浏览器在无用户手势时中止选择器，都会回退到
  页面源下的 OPFS。
- 文件内容是真实的 `.docx`、`.xlsx`、`.pptx`、`.pdf`、JSON 和图片文件，不写入专有数据库。
- IndexedDB 只保存尽力而为的路径、大小、时间索引。索引丢失不会丢文件。
- 测试只在 `import.meta.env.MODE === 'test'` 时使用桩对象 `globalThis.puter`。
  生产构建不会访问该全局。

## 许可证与来源

- `packages/storage`、`packages/ai-client`、`services/office-api` 和根目录工具：
  Apache-2.0，本项目原创。详见 `LICENSE`。
- `apps/documents`、`apps/presentation`、`apps/pdf`、`apps/pm`：MIT，迁移自
  [HeyPuter/everything](https://github.com/HeyPuter/everything)，各自目录下有
  `LICENSE` 文件。
- `apps/spreadsheet`：AGPL-3.0-only，迁移自 HeyPuter/everything，详见
  `apps/spreadsheet/LICENSE`。根目录 Apache 许可证不覆盖该应用；分发包含它的
  组合二进制或托管服务会就该应用触发 AGPL 义务。

上游问题应提交给上游，不要在本仓库维护分叉补丁。

## 状态

迁移方案 M0 到 M5 已实现：工作区搭建、存储抽取、AI 客户端、五个应用的 AI 接入、
联合 Shell 清单。除实时 AI 验证需要本机网关和已加载模型外，其余套件均可离线运行。
