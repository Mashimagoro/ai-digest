"""把简报渲染成静态 HTML，供 GitHub Pages 展示（输出到 docs/）。

- docs/digests/<日期>.html  每日一页（历史靠提交累积）
- docs/index.html           首页：最新一期内容 + 历史列表
"""
from __future__ import annotations

import html
from pathlib import Path

from ai.digest import _section_heading, sectionize

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"
DIGEST_DIR = DOCS / "digests"


def _score_class(score: int) -> str:
    if score >= 85:
        return "s-high"
    if score >= 70:
        return "s-mid"
    if score >= 50:
        return "s-ok"
    return "s-low"


def _card(it: dict, compact: bool = False) -> str:
    score = int(it.get("ai_score", 0))
    title = html.escape(it.get("title", ""))
    url = html.escape(it.get("url", ""), quote=True)
    source = html.escape(it.get("source", ""))
    if it.get("source_url"):
        source_url = html.escape(it["source_url"], quote=True)
        source = f'<a href="{source_url}" target="_blank" rel="noopener">{source}</a>'
    domain = html.escape(it.get("source_domain", ""))
    tier = html.escape(it.get("source_tier_label", ""))
    credibility = html.escape(it.get("ai_credibility") or it.get("source_credibility", ""))
    topic = html.escape(it.get("ai_topic", "其它"))
    summary = html.escape(it.get("ai_summary", ""))
    reason = html.escape(it.get("ai_reason", ""))
    qa_notes = [html.escape(str(note)) for note in it.get("qa_notes", []) or []]
    quality = _quality_label(tier, credibility)
    show_domain = domain and (it.get("source_tier") == "low" or "Tavily" in it.get("source", "") or "网络搜索" in it.get("source", ""))
    chips = [
        f'<span class="chip chip--src">{source}</span>',
        f'<span class="chip chip--topic">{topic}</span>',
    ]
    if quality:
        chips.append(f'<span class="chip chip--quality">{quality}</span>')
    if show_domain:
        chips.append(f'<span class="chip chip--domain">{domain}</span>')
    chip_html = "\n      ".join(chips)
    reason_html = ""
    if reason and not compact and reason != "未启用 AI 富化":
        reason_html = f'\n  <p class="reason"><strong>为什么重要：</strong>{reason}</p>'
    qa_html = ""
    if qa_notes:
        qa_html = f'\n  <p class="qa"><strong>质检：</strong>{"；".join(qa_notes)}</p>'
    cls = "card card--compact" if compact else "card"
    band = "high" if score >= 85 else "mid" if score >= 70 else "watch"
    tier_raw = it.get("source_tier", "")
    cred_raw = it.get("ai_credibility") or it.get("source_credibility", "")
    if tier_raw == "official":
        conf = "official"
    elif tier_raw == "high" or cred_raw == "高":
        conf = "verified"
    else:
        conf = "pending"
    return f"""<article class="{cls}" data-band="{band}" data-conf="{conf}">
  <div class="card-head">
    <div class="meta">
      {chip_html}
    </div>
  </div>
  <h3 class="title"><a href="{url}" target="_blank" rel="noopener">{title}</a></h3>
  <p class="summary">{summary}</p>{reason_html}{qa_html}
</article>"""


def _digest_body(items: list[dict], cfg: dict, intro: str, top_n: int) -> str:
    parts: list[str] = []
    fallback = _is_fallback_run(items)
    sections = sectionize(items, cfg)

    if intro:
        bullets = "".join(f"<li>{html.escape(line.lstrip('- ').strip())}</li>" for line in intro.splitlines() if line.strip())
        parts.append(f'<section class="overview"><h2>今日判断</h2><ul>{bullets}</ul></section>')
    elif fallback:
        parts.append(
            '<section class="overview overview--muted"><h2>本地预览</h2>'
            '<p>当前页面由无 AI 密钥的本地试跑生成，仅用于检查版式；正式运行会恢复评分、摘要和今日要点。</p></section>'
        )

    for section in sections:
        parts.append(f'<section><h2>{html.escape(_section_heading(section))}</h2>')
        parts += [_card(it) for it in section["items"]]
        parts.append("</section>")
    return "\n".join(parts)


def _quality_label(tier: str, credibility: str) -> str:
    if tier == "官方/一手":
        return "官方/一手"
    if credibility == "待核":
        return "待核来源"
    if tier == "低置信/转载":
        return "低置信来源"
    if tier == "高可信":
        return "高可信来源"
    if tier == "普通来源":
        return "普通来源"
    return credibility


def _is_fallback_run(items: list[dict]) -> bool:
    return bool(items) and all(it.get("ai_reason") == "未启用 AI 富化" for it in items)


def _page(title: str, body: str, home_href: str | None, history: list[str] | None, digest_href) -> str:
    nav = "" if home_href is None else f'<a class="home" href="{home_href}">← 返回首页</a>'
    hist_html = ""
    if history:
        links = "".join(
            f'<li><a href="{digest_href(d)}">{d}</a></li>' for d in history[:60]
        )
        hist_html = f'<aside class="history" id="history"><h2>历史简报</h2><ol>{links}</ol></aside>'
    title_text = html.escape(title)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title_text}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="stage">
  <header class="site-head">
    <div class="nav-pill">
      <a class="nav-mark" href="#top">信号</a>
      <a href="#top">本期</a>
      <a href="#sections">板块</a>
      <a href="#history">历史</a>
    </div>
    <div class="hero-panel hero-panel--left" id="sections">
      <span>固定板块</span>
      <p>AI 每天保留</p>
      <p>宏观/政策 有变化才上</p>
      <p>商业/科技 看产业变化</p>
    </div>
    <div class="hero-panel hero-panel--right">
      <span>入选原则</span>
      <p>官方与高质量媒体优先</p>
      <p>不硬凑板块</p>
      <p>每条只保留一句影响</p>
    </div>
    <div class="beam" aria-hidden="true"></div>
    <p class="eyebrow">AI-curated Daily Brief</p>
    <h1 class="hero-title">今日重要信号</h1>
    <p class="hero-subtitle">{title_text} · AI 筛选整理 · 高质量信源优先</p>
  </header>
  <main id="top">
    {nav}
    <div class="layout">
      <div class="content">{body}</div>
      {hist_html}
    </div>
  </main>
</div>
<footer class="site-foot">由「今日重要信号」自动生成 · 信源配置见仓库 config.yaml</footer>
</body>
</html>"""


def build(items: list[dict], cfg: dict, intro: str, date_str: str) -> None:
    DIGEST_DIR.mkdir(parents=True, exist_ok=True)
    top_n = cfg.get("digest", {}).get("top_n", 8)
    body = _digest_body(items, cfg, intro, top_n)

    # 当日页（在 docs/digests/ 下，历史链接同目录、首页在上一级）
    dates_now = sorted({p.stem for p in DIGEST_DIR.glob("*.html")} | {date_str}, reverse=True)
    page = _page(
        f"{cfg.get('digest', {}).get('subject_prefix', '今日重要信号')} · {date_str}",
        body,
        home_href="../index.html",
        history=dates_now,
        digest_href=lambda d: f"{d}.html",
    )
    (DIGEST_DIR / f"{date_str}.html").write_text(page, encoding="utf-8")

    # 首页：展示最新一期 + 历史（链接在 digests/ 子目录）
    index = _page(
        f"{cfg.get('digest', {}).get('subject_prefix', '今日重要信号')} · {date_str}",
        body,
        home_href=None,
        history=dates_now,
        digest_href=lambda d: f"digests/{d}.html",
    )
    (DOCS / "index.html").write_text(index, encoding="utf-8")
    print(f"[site] 已生成 docs/index.html 与 docs/digests/{date_str}.html")


_CSS = """
:root{
  --bg:#030712; --panel:rgba(8,15,30,.72); --panel-strong:rgba(9,16,31,.92);
  --ink:#f8fbff; --muted:#a7b4c8; --soft:#d9f7ff;
  --accent:#57e5ff; --signal:#22f2b5; --violet:#8fb2ff; --warm:#f5b84b;
  --line:rgba(147,197,253,.22); --line-strong:rgba(103,232,249,.42);
  --radius:18px; --shadow:0 22px 70px rgba(0,0,0,.45),0 0 44px rgba(34,211,238,.09);
  --maxw:1120px;
}
*{box-sizing:border-box}
body{margin:0;background:
    radial-gradient(circle at 50% 0%,rgba(34,211,238,.22),transparent 28rem),
    radial-gradient(circle at 12% 85%,rgba(45,212,191,.22),transparent 22rem),
    radial-gradient(circle at 88% 88%,rgba(96,165,250,.22),transparent 24rem),
    #020611;
  color:var(--ink);
  font-family:-apple-system,"PingFang SC","Microsoft YaHei",Segoe UI,sans-serif;
  line-height:1.65;-webkit-font-smoothing:antialiased}
body::before{content:"";position:fixed;inset:0;z-index:-2;pointer-events:none;
  background:
    linear-gradient(rgba(87,229,255,.055) 1px,transparent 1px),
    linear-gradient(90deg,rgba(87,229,255,.04) 1px,transparent 1px);
  background-size:38px 38px;
  mask-image:linear-gradient(180deg,#000,rgba(0,0,0,.65) 42%,transparent)}
.stage{max-width:1180px;margin:28px auto 0;border:1px solid rgba(186,230,253,.22);
  border-radius:32px;overflow:hidden;background:linear-gradient(180deg,rgba(5,10,23,.94),rgba(3,7,18,.76));
  box-shadow:0 42px 120px rgba(0,0,0,.58),0 0 0 1px rgba(103,232,249,.08) inset}
.site-head{position:relative;overflow:hidden;min-height:560px;padding:28px 24px 42px;text-align:center;
  border-bottom:1px solid rgba(103,232,249,.18)}
.site-head::before{content:"";position:absolute;inset:0;pointer-events:none;opacity:.55;
  background:
    linear-gradient(180deg,rgba(34,211,238,.12),transparent 42%),
    repeating-linear-gradient(90deg,transparent 0 28px,rgba(34,211,238,.08) 28px 29px),
    repeating-linear-gradient(0deg,transparent 0 28px,rgba(96,165,250,.055) 28px 29px);
  mask-image:linear-gradient(180deg,#000,rgba(0,0,0,.85),transparent)}
.site-head::after{content:"";position:absolute;left:50%;top:-90px;width:360px;height:570px;transform:translateX(-50%);
  pointer-events:none;background:
    linear-gradient(180deg,rgba(87,229,255,.02),rgba(87,229,255,.56) 45%,rgba(34,242,181,.16) 68%,transparent),
    repeating-linear-gradient(90deg,transparent 0 18px,rgba(190,242,255,.44) 18px 20px,transparent 20px 32px);
  filter:blur(.2px);opacity:.86;clip-path:polygon(40% 0,60% 0,100% 78%,50% 100%,0 78%)}
.beam{position:absolute;left:50%;top:155px;width:min(760px,76vw);height:260px;transform:translateX(-50%);
  pointer-events:none;border-radius:50%;
  background:radial-gradient(ellipse at center,rgba(87,229,255,.52),rgba(37,99,235,.16) 42%,transparent 70%);
  filter:blur(22px);opacity:.72}
.nav-pill{position:relative;z-index:2;display:inline-flex;align-items:center;gap:8px;padding:8px;
  border:1px solid rgba(226,246,255,.22);border-radius:16px;background:rgba(12,20,35,.66);
  box-shadow:0 8px 36px rgba(0,0,0,.35),0 0 24px rgba(34,211,238,.12) inset;backdrop-filter:blur(18px)}
.nav-pill span,.nav-pill a{display:inline-flex;align-items:center;min-height:28px;padding:4px 12px;border-radius:10px;
  color:#d7eaff;font-size:.74rem;border:1px solid rgba(255,255,255,.08);background:rgba(255,255,255,.035);
  text-decoration:none;transition:color .15s,border-color .15s}
.nav-pill a:hover{color:var(--accent);border-color:var(--line-strong)}
.nav-pill .nav-mark{font-weight:900;color:#061018;background:linear-gradient(135deg,var(--accent),var(--signal));
  box-shadow:0 0 18px rgba(34,242,181,.3)}
.eyebrow{position:relative;z-index:2;margin:86px 0 6px;color:var(--accent);font-size:.78rem;
  text-transform:uppercase;letter-spacing:.16em;font-weight:800}
.hero-title{position:relative;z-index:2;margin:0;font-size:5.8rem;line-height:1.02;
  letter-spacing:0;font-weight:950;color:#fff;text-shadow:0 0 28px rgba(87,229,255,.28),0 8px 32px rgba(0,0,0,.8)}
.hero-subtitle{position:relative;z-index:2;max-width:620px;margin:24px auto 0;color:#d8ebff;font-size:.92rem;
  text-shadow:0 0 16px rgba(87,229,255,.28)}
.hero-panel{position:absolute;z-index:2;width:170px;padding:14px;border:1px solid rgba(186,230,253,.18);
  border-radius:16px;background:rgba(6,13,28,.48);box-shadow:0 14px 38px rgba(0,0,0,.36),0 0 34px rgba(34,211,238,.1) inset;
  backdrop-filter:blur(16px);text-align:left;color:var(--muted)}
.hero-panel span{display:block;margin-bottom:14px;color:#dff7ff;font-size:.76rem}
.hero-panel p{margin:7px 0;color:#d8e6f7;font-size:.7rem;line-height:1.45}
.hero-panel .filt{display:block;width:100%;margin:7px 0;padding:6px 8px;border-radius:8px;
  border:1px solid rgba(186,230,253,.16);color:#d8e6f7;font-size:.68rem;font-weight:600;
  background:rgba(255,255,255,.035);text-align:left;cursor:pointer;font-family:inherit;
  transition:border-color .15s,background .15s,color .15s}
.hero-panel .filt:hover{border-color:var(--line-strong);color:#fff}
.hero-panel .filt.active{border-color:var(--accent);color:#061018;
  background:linear-gradient(135deg,var(--accent),var(--signal));font-weight:800}
.hero-panel--left{left:7%;top:295px}
.hero-panel--right{right:7%;top:350px}
main{max-width:var(--maxw);margin:0 auto;padding:34px 26px 64px}
.home{display:inline-block;color:var(--accent);text-decoration:none;font-size:.9rem;margin-bottom:8px}
.home:hover{text-decoration:underline}
.layout{display:grid;grid-template-columns:1fr 220px;gap:34px;align-items:start}
@media(max-width:760px){.layout{grid-template-columns:1fr}}
h2{font-size:1.02rem;font-weight:850;color:#e7fbff;margin:1.8em 0 .8em;
  text-transform:uppercase;letter-spacing:.08em}
section:first-child h2{margin-top:0}
.overview{background:linear-gradient(135deg,rgba(12,25,48,.84),rgba(14,36,56,.62));border:1px solid rgba(103,232,249,.36);
  border-radius:var(--radius);padding:10px 24px 18px;box-shadow:0 0 45px rgba(34,211,238,.09),inset 3px 0 0 var(--accent)}
.overview--muted{background:rgba(12,20,35,.72);border-color:var(--line)}
.overview h2{color:var(--accent)}
.overview ul{margin:0;padding-left:18px}
.overview li{margin:6px 0;font-weight:600}
.overview p{margin:0;color:var(--muted)}
.card{position:relative;background:linear-gradient(135deg,rgba(11,20,38,.88),rgba(8,14,28,.72));border:1px solid var(--line);
  border-radius:var(--radius);
  padding:16px 18px;margin:12px 0;box-shadow:var(--shadow);backdrop-filter:blur(12px);
  transition:transform .15s ease,box-shadow .15s ease,border-color .15s ease}
.card::before{content:"";position:absolute;left:-1px;top:14px;bottom:14px;width:3px;border-radius:3px;background:var(--signal);opacity:.68}
.card:hover{transform:translateY(-2px);border-color:var(--line-strong);box-shadow:0 18px 52px rgba(0,0,0,.42),0 0 36px rgba(34,211,238,.12)}
.card--compact{padding:11px 16px;box-shadow:none}
.card--compact::before{top:12px;bottom:12px;background:#a5b4fc;opacity:.55}
.card--compact .summary{font-size:.9rem;color:var(--muted)}
.card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:7px}
.meta{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:7px}
.card-head .meta{margin-bottom:0}
.badge{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-weight:850;font-size:.78rem;
  padding:1px 9px;border-radius:999px;color:#fff;min-width:30px;text-align:center}
.s-high{background:var(--accent)}.s-mid{background:var(--signal)}.s-ok{background:var(--warm)}.s-low{background:#8f969d}
.chip{font-size:.74rem;padding:1px 9px;border-radius:999px;border:1px solid rgba(186,230,253,.18);color:#b7c7d9;background:rgba(255,255,255,.045)}
.chip--topic{background:rgba(96,165,250,.12);color:#d7e9ff}
.chip--quality{background:rgba(34,242,181,.11);color:#bfffee;border-color:rgba(34,242,181,.26)}
.chip--domain{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.title{font-size:1.06rem;font-weight:760;margin:.1em 0 .35em;line-height:1.4}
.card--compact .title{font-size:.96rem;margin-bottom:.2em}
.title a{color:#f7fbff;text-decoration:none;background-image:linear-gradient(var(--accent),var(--accent));
  background-size:0 2px;background-repeat:no-repeat;background-position:0 100%;transition:background-size .2s}
.title a:hover{background-size:100% 2px;color:var(--accent)}
.summary{margin:0;color:#c7d4e6}
.reason,.qa{margin:.45em 0 0;color:var(--muted);font-size:.88rem}
.reason strong,.qa strong{color:#e5f7ff}
.qa{border-left:3px solid var(--warm);padding-left:10px;background:rgba(245,184,75,.08)}
.topic-h{font-size:.82rem;font-weight:700;color:var(--muted);margin:1.4em 0 .2em;
  text-transform:uppercase;letter-spacing:.08em}
.history{position:sticky;top:20px;background:rgba(9,16,31,.68);border:1px solid var(--line);
  border-radius:var(--radius);padding:6px 18px 14px;backdrop-filter:blur(12px)}
.history h2{font-size:.82rem;color:#e7fbff;text-transform:uppercase;letter-spacing:.06em}
.history ol{list-style:none;margin:0;padding:0}
.history li{margin:4px 0}
.history a{color:#c8d7eb;text-decoration:none;font-size:.9rem;font-variant-numeric:tabular-nums;
  font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.history a:hover{color:var(--accent)}
.site-foot{max-width:var(--maxw);margin:0 auto;padding:24px;color:var(--muted);
  font-size:.8rem}
@media(max-width:900px){
  .stage{margin:0;border-radius:0;border-left:0;border-right:0}
  .site-head{min-height:430px}
  .hero-panel{display:none}
  .eyebrow{margin-top:62px}
  .hero-title{font-size:3.4rem}
}
@media(max-width:520px){
  .nav-pill{max-width:100%;overflow:auto;scrollbar-width:none}
  .nav-pill::-webkit-scrollbar{display:none}
  .nav-pill span{white-space:nowrap}
  .site-head{min-height:380px;padding:22px 16px 30px}
  .hero-title{font-size:2.7rem}
  .hero-subtitle{font-size:.82rem}
  main{padding:22px 16px 52px}
  .card{padding:14px}
  .card-head{display:block}
  .badge{display:inline-block;margin-top:7px}
}
"""
