# 今日重要信号

每天自动抓取高质量 RSS + 网页新闻补源，用 Gemini 筛选成跨领域中文简报，并同步生成网页和邮件。AI 是固定板块，其它板块按当天重要性浮动。

```
抓取 (RSS/Atom + Tavily + AIHOT + 可选 Last30Days) → AI 富化 (中文摘要+五板块分类) → 生成 Markdown → 更新网页 → 发邮件
```

## 5 分钟上手

### 1. 准备密钥
- **Gemini API key（免费）**：https://aistudio.google.com/apikey
- **QQ 邮箱授权码**：QQ 邮箱 → 设置 → 账号 → 开启「IMAP/SMTP 服务」→ 生成授权码（不是登录密码）

### 2. 本地试跑
```bash
cd ai-digest
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # 填入你的 key 和邮箱
python main.py
```
跑完会发邮件，同时在 `state/digests/<日期>.md` 留一份本地副本。

> 不填 `GEMINI_API_KEY` 也能跑（跳过 AI，只列原始条目）；不填 `SMTP_*` 则只生成本地文件、不发信。便于先验证抓取是否正常。

### 3. 上 GitHub Actions（定时自动跑）
1. 把项目推到一个 GitHub 仓库（公共仓库 Actions 免费）。
2. 仓库 → Settings → Secrets and variables → Actions，添加 4 个 secret：
   `GEMINI_API_KEY`、`SMTP_USER`、`SMTP_PASS`、`MAIL_TO`。
3. 默认每天北京时间 08:00 自动发；也可在 Actions 页面点 **Run workflow** 手动触发一次测试。

## 改信源

全部在 `config.yaml`，不用动代码：

- **加固定 RSS 源**：在 `rss:` 下加 `name`、`url`、`section`，必要时加 `max_items`。
- **加搜索补源**：在 `tavily.queries:` 下加 `query`、`section`、`source`。
- **改板块排版**：调 `digest.sections`。
- **过滤/筛选方向**：调 `filters` 和 `ai.priorities`。
- **改频率**：编辑 `.github/workflows/digest.yml` 里的 `cron`。

### AI 补充线索

- `aihot.enabled` 开启时，每次日报向 [AIHOT v1](https://aihot.news/agent?tab=api) 发一次压缩请求。精选接口只支持 24 小时或 7 天，取 7 天首屏 12 条，再按本源上限和全局时间窗筛选。单次失败跳过，不并发重试。日常运行无需订阅 08:00 才出刊的日报。
- 仅用于个人非商业阅读。标题链接指向原文，来源链接指向 AIHOT 条目。只以原题作线索，跳过缺原题和 X 帖子，保留原始出处，不搬运 AIHOT 的译题、摘要、评分、全文或榜单。按[公开使用规则](https://aihot.news/terms)处理更正和撤回。商业交付、公开镜像或批量再分发须先取得书面授权。
- `last30days.enabled` 默认关闭。只在已有许可且可公开引用的 [Last30Days 普通研究 agent JSON 1.x](https://github.com/mvanhorn/last30days-skill/blob/main/docs/reference/json-export.md) 时启用。将环境变量 `LAST30DAYS_EXPORT` 指向仓库外的本地文件。只读 hn、hackernews、arxiv、github、techmeme、web、devto 的标题、原始链接、来源和发布时间。仅有日期时按 UTC 日初处理。跳过无日期、私有语料和不支持的导出格式。不会运行 Skill 或调用计费接口，云端任务不会读取本机文件。
- 两项都沿用原文 URL 去重、信源评级和板块限量，每源最多 4 个候选。简报会生成公开网页，启用前请确认用途和上游权利。要停止采集，将相应的 `enabled` 设为 `false`。

## 当前板块

- AI：每天保留。
- 宏观/政策：有重要变化才上。
- 商业/科技：优先选产业变化。
- 国际/社会：只选有长期影响的。
- 消费/生活：偶尔补充，更接地气。
