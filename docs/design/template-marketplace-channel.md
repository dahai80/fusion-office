---
doc_id: fusion-office/guide
product: fusion-office
class: app
entry: developer
doc_type: guide
title: { zh: "插件市场「Office 模板」频道设计方案", en: "Template marketplace Office channel design" }
audience: developer
status: draft
version: 1.1
updated: 2026-12-11
owner: "@dahai"
source_of_truth:
  - apps/documents/src/engine/docx.js
  - services/office-api/src/office_api/pptx.py
---

# 插件市场「Office 模板」频道 — 设计方案 v1.1（已锁定，待开工）

> 状态: **v1.1 已按审核意见锁定**（2026-12-11 五项拍板），下一步按 §9 执行。
> 关联: fusion-office PR #115/#116（母板入库）、issues #112/#113/#237（保存链路修复中）、fusion-site#239（E2E 账号）、office-api issue #95（/v1/pptx/build）

## 0. 审核拍板记录（v1.0 → v1.1 变更）

| # | 问题 | 拍板 | 设计影响 |
|---|---|---|---|
| 1 | 免审直发 vs 审核后公开 | **全 private + 人工审核后公开** | 审核工作流从 P2 提前到 **P0**（状态机加 `pending_review`，管理端审核界面进最小闭环） |
| 2 | 模板目录命名 | **英文** | `Documents/Templates/`、`Spreadsheets/Templates/`、`Presentations/Templates/`（沿用 documents 现有惯例） |
| 3 | 租户默认母板 | **要做** | UserTemplatePrefs 增加租户层：**租户默认 > 用户默认 > 官方默认** 三级回落；gateway 租户面承载，P1 落地 |
| 4 | 上传配额 | **每用户 5 个** | 管线配额闸；删除不返还配额（防刷），下架留档不占坑 |
| 5 | 预览缩略图 | **后端渲染** | 新增渲染依赖：LibreOffice headless → PDF → pdftoppm 出图；**P1 之前必须确认站点后端可装 LibreOffice**（这是唯一的新基础设施项） |

## 0. 一句话

在插件市场新增「Office 模板」频道：**官方精选通道**（随仓库版本化）+ **用户上传通道**（artifacts-engine 作存储真相源），下载落到各应用的用户模板目录，并支持一键「设为默认模板」——新建文件、AI 生成、导出全线吃这个默认值。

## 1. 核心设计决策（三选一的答案）

| 选项 | 评价 | 结论 |
|---|---|---|
| A. 纯仓库目录（fusion-skills 式，上传=提 PR） | 可审计但 UX 太重，"用户上传"变味 | ❌ 仅用于官方精选通道的种子 |
| B. 纯动态（全放 artifacts-engine） | 灵活但没有"官方背书"概念，冷启动内容空 | ❌ 作为用户通道的底座 |
| C. **双通道混合** | 官方通道随 git 版本化（已有 PR #115 的 4 件母板就是种子），用户通道动态上传 | ✅ 采用 |

**存储真相源**：用户模板 = artifacts-engine（沿用 issue #71 的会话鉴权 office-plane 契约，不新增信任面）；官方模板 = `fusion-office/templates/` 仓库文件（经 `GET /v1/templates` 分发，sha256 固定）。

**为什么不用 fusion-skills 放模板本体**：它是 markdown 目录索引仓库（30MB 级 OK，模板二进制不行）；频道页只引用，不承载文件。

## 2. 数据模型

### 2.1 TemplateItem（频道条目，站点索引层）

```jsonc
{
  "id": "tpl_<12hex>",              // 官方: "official:fusion-pptx-master"
  "kind": "pptx|docx|xlsx|pdf",     // 四类
  "name": "Fusion 深蓝演示母板",
  "description": "…",
  "author": "usr_…|official",
  "visibility": "official|public|private",   // v1: 用户上传默认 private
  "version": 1,                     // 同 id 递增; 旧版本保留可下载
  "file": { "size": 46820, "sha256": "…", "mime": "…", "artifact_id": "…" },
  "preview": { "thumb": "<url>", "page1": "<url>" },  // P1
  "tags": ["商务", "深色", "中文"],
  "license": "proprietary|CC0|MIT|…",
  "stats": { "downloads": 0, "set_as_default": 0 },
  "created_at": "…"
}
```

### 2.2 用户默认模板偏好（UserTemplatePrefs）

```jsonc
{
  // 每用户一份, 每应用一个槽位; null = 用官方默认
  "documents": "tpl_…",       // docx
  "sheets": null,             // xlsx
  "slides": "official:fusion-pptx-master",
  "pdf": null,                // pdf 导出水印/版式, P2
  "ai_deck_master": "official:fusion-pptx-master"   // AI 生成用的母板槽
}
```

存储位置：**gateway 会话偏好面**（shell session 下已有的用户级 KV 通道；独立访问时落在站点账号体系），不进 localStorage —— 换设备/换浏览器要跟人走。

## 3. 端到端流程

### 3.1 上传（用户通道）

```
用户在市场「上传模板」→ 表单(name/kind/tags/license) + 文件
  → POST /api/marketplace/templates/upload   (会话鉴权, multipart)
  → 站点后端管线:
     1. 封面检查: 大小 ≤20MB; MIME/魔数白名单 (OOXML zip + PDF)
     2. 完整性: 调 office-api 对应 /v1/{kind}/parse 做无损解析 (复用 office-bench 保真语义)
     3. 归档: POST /api/v1/office/artifacts 存入 artifacts-engine (幂等键 kind:sha256)
     4. 索引: TemplateItem 落站点库 (status=draft)
     5. 响应: {id, warnings[]} —— 解析告警(如含外部链接/宏)如实带回
  → 用户预览后自行 "发布到公开" (visibility: private→public, v1 免人工审, P2 加审核队列)
```

宏（.docm/xlsm）**一律拒绝**；加密文件拒绝（对齐 office-api 的 OLE 加密排除策略）。

### 3.2 浏览/下载

- 频道页 `/marketplace/templates`：kind 四个 tab + 标签过滤 + 搜索；官方通道置顶。
- 条目页：预览图（P1，官方通道直接用生成器产出的截图）、版本历史、下载按钮。
- **下载路径**：`GET /api/marketplace/templates/{id}/file?version=N` → 浏览器拿到字节 → `packages/storage` 的 `writeFile` 落进应用模板目录：
  - documents: `Documents/Templates/`（**已有**，`customtemplates.js` 的 `TEMPLATE_FOLDER` 直接兼容）
  - spreadsheet/slides: 新增同名目录约定 `Spreadsheets/Templates/`、`Presentations/Templates/`（跟随 documents 惯例）
  - 下载后应用后台页的模板画廊立即可见（documents 已有该逻辑，另两个应用照抄接法）

### 3.3 「设为默认模板」（本方案的灵魂）

1. 条目页 & 应用内模板画廊都放「设为默认」按钮 → 写 UserTemplatePrefs 对应槽位
2. 生效点（三处，全部复用现有代码路径）：
   - **新建文件**：`#/new` 路由先查 prefs，命中且有本地缓存 → 走模板种子；未缓存 → 拉一次再缓存
   - **AI 生成**：slides 的 prompt-to-deck / office-api `/v1/pptx/build` 自动带上用户的 `ai_deck_master`（端点契约不变，只是调用方传的 template 换成用户默认母板）—— 与 fusion-site chat finalize 计划天然衔接
   - **导出**：P2 让 docx/pdf 导出吃用户默认的页眉页脚/封面样式
3. 取消默认 = 槽位置 null，回落官方母板

### 3.4 官方通道的发布流

`fusion-office/templates/` 仓库改令牌 → `generators/generate_all.py` 重生成 → PR 合入 main → 站点定时同步 `/v1/templates` 清单 + 从仓库拉预览截图。**官方模板永远 sha256 可验证、可回溯到 commit**。

## 4. API 一览（站点 Next.js 层，全部会话鉴权）

| Method | Path | 说明 |
|---|---|---|
| GET | `/api/marketplace/templates?kind=&tag=&q=&visibility=` | 列表（官方+public+自己的 private） |
| POST | `/api/marketplace/templates/upload` | 上传（管线见 3.1） |
| GET | `/api/marketplace/templates/{id}/file?version=` | 下载（带 `X-Office-Doc-SHA256`） |
| POST | `/api/marketplace/templates/{id}/publish` | private→public |
| DELETE | `/api/marketplace/templates/{id}` | 作者自删（下架已发布版留档） |
| GET/PUT | `/api/marketplace/templates/prefs` | UserTemplatePrefs 读写 |

下游依赖（均已存在，零新契约）：`GET /v1/templates[/{name}]`、`POST /v1/{kind}/parse`、`POST /api/v1/office/artifacts`（#237 修复后）。

## 5. 安全与治理

| 面 | 措施 |
|---|---|
| 恶意文件 | 魔数白名单 + 宏全拒 + office-api 解析闸（解析不过=拒绝入库）+ sha256 完整性 |
| 大小/配额 | 单文件 ≤20MB；**每用户 5 个**（删除不返还，防刷；下架留档不占坑） |
| 路径/名 | 文件名服务端重命名为 `{id}-v{N}.{ext}`，展示名与存储名分离 |
| 隐私 | v1 上传默认 private，发布是显式动作；下载计数聚合展示 |
| 版权 | 上传表单强制选 license + 勾"拥有权利"声明；官方通道 Apache-2.0 |
|濫用| 站点已有的会话鉴权 + gateway 限流面直接复用 |

## 6. 分期（P0 两周内可交付的最小闭环）

| 期 | 内容 | 验收 |
|---|---|---|
| **P0** | 官方通道（4 件母板已在仓库）+ **上传→private→审核→公开全状态机**（含管理端审核页）+ 下载→模板目录 + 设默认（documents + slides） | E2E: 上传 docx→private 可见→审核通过→public→设默认→新建文件吃到模板→导出比对 sha256 |
| **P1** | 后端缩略图渲染（LibreOffice headless，**前置: 确认站点后端可安装**）、**租户默认母板**（管理员面板）、版本历史、spreadsheet 接入、AI 生成吃用户母板、下载计数 | 条目页有渲染图；租户内新建文件吃到租户母板；AI deck 带用户母板主题 |
| **P2** | 评分、pdf 应用槽位、导出样式联动 | — |

## 8.1 状态机（拍板 1 落地）

```
上传 → private ──作者提交审核→ pending_review ──管理员批准→ public
                    ↑拒绝(带理由)│                 │
                    ↓            └──下架(留档)←────┘
                  draft(可改后重提)
```

## 8.2 默认母板三级回落（拍板 3 落地）

```
新建文件/AI 生成取模板: 租户默认(tenant_master, 管理员设) → 用户默认(user prefs) → 官方默认(fusion 母板)
```

## 7. 测试策略（吸收本轮 E2E 的教训）

- **先修 #239**：E2E 测试账号旁路落地，模板频道全流程才能进 CI
- 文件级 oracle 沿用本轮方法：上传→下载→python 库解析回环比对 sha256 + 内容
- office-api 侧新增契约测试：`/v1/templates` 清单 vs `templates/` 目录一致性（防"仓库改了站点没同步"）

## 9. 执行计划（按 PR 切分，每 PR 独立可验收）

| PR | 仓库 | 内容 | 依赖 |
|---|---|---|---|
| PR-1 | fusion-office | 应用侧地基：`Spreadsheets/Templates/`、`Presentations/Templates/` 目录约定 + 两应用 backstage 模板画廊读用户目录（documents 已有，照抄）+ 「设为默认」按钮写偏好（先 localStorage 缓存，P1 切服务端） | 无，可立即开工 |
| PR-2 | fusion-site | 频道页 `/marketplace/templates`（官方通道先上线）+ 4 条 API（列表/下载/prefs 读写）+ artifacts-engine 索引 | #237 修复 |
| PR-3 | fusion-site | 上传管线 + 状态机 + **管理端审核页** + 配额 5 | PR-2、office-api parse 闸 |
| PR-4 | fusion-office | 新建文件/AI 生成读默认母板（含 `/v1/pptx/build` 调用方接线） | PR-2 prefs API |
| PR-5 | fusion-site | 后端缩略图渲染（LibreOffice 前置确认）+ 租户默认母板管理面板 | PR-3、基础设施确认 |

每 PR 合入即跑对应 E2E（模板频道 charter 沿用本轮 e2e-tests 基座，文件级 sha256 回环 oracle）。
