"""Render a verified local teaching-workflow transcript; no scripts or external assets."""
from html import escape
from urllib.parse import quote

CSS = """
:root{color-scheme:light;--ink:#20352f;--muted:#45615a;--line:#ced8cd;--paper:#f6f7ed;--white:#fcfff7;
--green:#1b634f;--amber:#874519;--bad:#fbecdf;--good:#e6f4e7}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);
font:16px/1.65 system-ui,"Microsoft YaHei","PingFang SC",sans-serif}
main{max-width:1005px;margin:0 auto;padding:24px 23px 38px}
header{border-top:4px solid var(--ink);padding:14px 0 6px}
h1,h2,h3{line-height:1.18;letter-spacing:-.02em}
h1{font-size:clamp(29px,5.3vw,57px);margin:.37rem 0 .62rem}
h2{font-size:clamp(24px,4vw,34px);margin:0 0 .6rem}h3{font-size:1.13rem;margin:.5rem 0}
p{margin:.43rem 0 .7rem}.lead{color:var(--muted);max-width:42rem}
.overline,.tag{font-size:.78rem;letter-spacing:.08em;font-weight:800;margin:0;color:var(--muted)}
.overline{font-family:ui-monospace,Consolas,monospace}.tag{color:var(--green);display:block;margin-bottom:.6rem}
.result{background:var(--good);border:1px solid #89a997;border-left:5px solid var(--green);
margin:13px 0;padding:10px 16px;border-radius:5px}
.result b{display:block;font-size:1.24rem;line-height:1.45}.result p{margin:.4rem 0 0;color:var(--muted)}
nav{display:flex;gap:8px 18px;flex-wrap:wrap;font-size:.9rem;font-weight:700;margin:11px 0 1.4rem}
a{color:var(--green);text-decoration:underline;text-underline-offset:.17em}
a:hover{text-decoration-thickness:2px}
a:focus-visible,summary:focus-visible{outline:3px solid var(--amber);outline-offset:4px;border-radius:2px}
section{border-top:1px solid var(--line);padding-top:1.08rem;margin:1.08rem 0 1.6rem}
.duo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:.8rem 0}
article{background:var(--white);border:1px solid var(--line);border-top:3px solid var(--green);
border-radius:4px;padding:11px 16px;overflow-wrap:anywhere}.paper{border-top-color:var(--ink)}
.paper pre{margin:.46rem 0 .6rem;font:inherit;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere}
.note{font-size:.91rem;color:var(--muted);margin:.48rem 0}
.halt{border-top-color:var(--amber);background:var(--bad)}.halt .tag{color:var(--amber)}
ul{padding-left:1.3rem;margin:.4rem 0}li{margin:.31rem 0}
details{border:1px solid var(--line);background:var(--white);border-radius:4px;
padding:8px 14px;margin:.75rem 0}
summary{cursor:pointer;min-height:37px;padding:5px 0;font-weight:780}
code{font-family:ui-monospace,Consolas,monospace;overflow-wrap:anywhere}
footer{border-top:1px solid var(--line);padding-top:.67rem;color:var(--muted);font-size:.9rem}
@media(max-width:620px){main{padding:15px 16px 27px}.duo{grid-template-columns:1fr;gap:8px}nav{margin-bottom:1.1rem}}
@media print{body{background:white}main{max-width:none;padding:0}article,section{break-inside:avoid}nav{display:none}}
"""


def e(x):
    return escape(str(x), quote=True)


def link(label, rel):
    return f'<a href="{e(quote(rel))}">{e(label)}</a>'


def summary(p):
    return (f'<article><span class="tag">{e(p["role"])}</span><h3>{e(p["title"])}</h3>'
            f'<p>{e(p["note"])}</p><p>{link(p["link_label"],p["path"])}</p></article>')


def out(p):
    return (f'<article class="paper"><span class="tag">{e(p["role"])}</span><h3>{e(p["title"])}</h3>'
            f'<pre>{e(p["excerpt"])}</pre><p>{link(p["link_label"],p["path"])}</p></article>')


def page(d):
    ready = "".join(out(x) for x in d["outputs"])
    audit = "".join(f'<li>{link(label, rel)}</li>' for label, rel in d["evidence"])
    change = "".join(summary(p) for p in d["changes"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{e(d["title"])} | {e(d["app"])}</title><style>{CSS}</style></head>
<body><main><header><p class="overline">{e(d["app"])} · 离线作者走查</p>
<h1>{e(d["title"])}</h1><p class="lead">{e(d["why"])}</p></header>
<div class="result"><b>{e(d["outcome"])}</b><p>{e(d["what_next"])}</p></div>
<nav aria-label="本页目录"><a href="#outputs">看生成稿</a><a href="#rejected">看哪里停住</a><a href="#versions">看升级与恢复</a></nav>
<section id="outputs"><span class="tag">01 / 照同一约定处理</span><h2>{e(d["outputs_heading"])}</h2>
<div class="duo">{ready}</div><p class="note">{e(d["review_note"])}</p></section>
<section id="rejected"><span class="tag">02 / 发现约定外的输入</span><h2>这份没有继续生成</h2>
<article class="halt"><span class="tag">{e(d["reject_status"])}</span><h3>{e(d["reject_title"])}</h3>
<p>{e(d["reject_reason"])}</p><p>{e(d["reject_recovery"])}</p><p>{link("看停止回执", d["reject_path"])}</p></article></section>
<section id="versions"><span class="tag">03 / 升级与恢复</span><h2>新版本验证，原件仍可取回</h2>
<div class="duo">{change}</div><p class="note">{e(d["migration_note"])}</p></section>
<section id="replay"><span class="tag">04 / 交付证据</span><h2>不要凭文件名判断通过</h2><ul>{audit}</ul>
<details><summary>如何在离线环境复跑</summary><p>可信源码目录运行 <code>python -B examples/demo.py DAEDALUS_DEMO</code>，
打开新目录中的 <code>00-start.html</code>。它回放已约定的操作，所有例题均为原创虚构记录。</p>
<p>{e(d["private_note"])}</p></details></section>
<footer>{e(d["limit_note"])}</footer></main></body></html>"""
