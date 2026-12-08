"""Generate the standalone architecture document from pinned local source excerpts."""
from pathlib import Path
from html import escape
import hashlib
import json
import subprocess

DOC=Path(__file__).resolve().parent
REPO=DOC.parent
WORKSPACE=REPO.parent
DSH=WORKSPACE/'.local/harness-runtime/node_modules/@deepseek-ai'
REV=subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip()
VERSION=json.loads((DSH/'dsh-agent-loop/package.json').read_text())['version']

def excerpt(path,start,end):
    lines=path.read_text(encoding='utf-8').splitlines()
    return escape('\n'.join(f'{i+1:>3}  {lines[i]}' for i in range(start-1,end)))

PAGE=r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartFlight 核心 Loop · 架构与 DSH 对照</title>
<style>
:root{--ink:#142b39;--muted:#536977;--line:#dce6eb;--teal:#087e82;--blue:#355dab;--amber:#98612b;--bg:#f2f6f8}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:85px}body{margin:0;color:var(--ink);background:var(--bg);font:16px/1.75 system-ui,"Microsoft YaHei",sans-serif}a{color:var(--teal)}main{max-width:1190px;margin:auto;padding:30px 26px 70px}header{padding:38px;background:#142f40;color:white;border-radius:20px}header p{max-width:880px;color:#d5e2eb}h1{font-size:38px;line-height:1.25;letter-spacing:-1px;margin:10px 0 18px}h2{font-size:25px;line-height:1.4;margin:0 0 16px}h3{font-size:18px;margin:16px 0 8px}p{margin:8px 0 14px}.eyebrow{font-size:12px;font-weight:750;letter-spacing:2px;text-transform:uppercase;color:#75d0ce}.meta{font-size:13px;color:#b2c8d8}.pill{display:inline-block;background:#23495c;color:#e3f1f7;border-radius:30px;padding:5px 13px;margin:5px 8px 0 0;font-size:13px}nav{position:sticky;top:0;background:#f2f6f8f5;backdrop-filter:blur(10px);z-index:5;display:flex;gap:8px;padding:14px 0;overflow:auto;white-space:nowrap}nav a{padding:6px 13px;text-decoration:none;color:var(--muted);border:1px solid var(--line);border-radius:30px;background:white;font-size:14px}nav a:hover{border-color:var(--teal);color:var(--teal)}section{background:white;border:1px solid var(--line);border-radius:18px;margin:16px 0 24px;padding:30px}section .num{color:var(--teal);font-weight:750;font-size:12px;letter-spacing:2px}.lead{font-size:18px}.muted,small{color:var(--muted)}.callout{background:#eaf5f4;border-left:4px solid var(--teal);padding:16px 20px;margin:18px 0}.warn{background:#fbf4e9;border-color:#b78037}.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}.card{padding:20px;background:#f7f9fb;border:1px solid var(--line);border-radius:12px}.card h3{margin-top:0}ul,ol{padding-left:23px}li{margin:6px 0}pre{background:#122b3b;color:#e4eef6;padding:20px;border-radius:12px;overflow:auto;font:13px/1.75 Consolas,monospace;tab-size:4;white-space:pre}code{font:0.88em Consolas,monospace;overflow-wrap:anywhere}p code,td code,li code{background:#edf2f6;padding:2px 4px;border-radius:4px}.table{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:13px 15px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{background:#eef4f6}td:first-child{font-weight:650;min-width:125px}.diagram{overflow:auto;background:#f8fbfc;border-radius:14px;border:1px solid var(--line);padding:12px}.diagram svg{display:block;width:100%;min-width:760px;height:auto}.diagram text{font-family:system-ui,"Microsoft YaHei",sans-serif;fill:#173346;font-size:15px}.diagram .small{font-size:12px;fill:#546f7f}.diagram .label{font-size:13px;fill:#087e82}.node{fill:white;stroke:#bbd3de;stroke-width:1.4}.node-primary{fill:#e5f4f2;stroke:#27888b;stroke-width:1.6}.node-warn{fill:#fff5e5;stroke:#c49453;stroke-width:1.4}.edge{fill:none;stroke:#668a9a;stroke-width:1.7;marker-end:url(#arrow)}.edge-teal{fill:none;stroke:#218e8e;stroke-width:2;marker-end:url(#arrow)}.dash{stroke-dasharray:5 4}.buttons{display:flex;flex-wrap:wrap;gap:10px;margin:15px 0}button{font:inherit;cursor:pointer;border:1px solid #b7ced7;border-radius:9px;background:white;padding:8px 15px;color:var(--ink)}button[aria-pressed="true"]{background:var(--teal);border-color:var(--teal);color:white}button:focus-visible,a:focus-visible{outline:3px solid #efb34d;outline-offset:3px}.detail-panel{min-height:100px;padding:18px 20px;background:#eef5f8;border-radius:12px}details{border-top:1px solid var(--line);padding:16px 0}summary{cursor:pointer;font-weight:650}.status{display:inline-block;padding:2px 9px;border-radius:20px;background:#eaf5f4;color:#126867;font-size:12px}.foot{font-size:13px;color:var(--muted)}.nowrap{white-space:nowrap}
@media(max-width:760px){main{padding:14px}header,section{padding:22px}h1{font-size:29px}.grid{grid-template-columns:1fr}nav{gap:6px}.diagram{padding:8px}h2{font-size:22px}}
@media print{body{background:white;font-size:12px}main{max-width:none;padding:0}nav,.buttons{display:none}header{background:#eef4f6;color:#142f40}header p,.meta{color:#405866}section{break-inside:avoid;border-radius:0;padding:18px}.diagram svg{min-width:0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:10px}.grid{grid-template-columns:1fr 1fr}details{break-inside:avoid}}
</style></head><body><main>
<header><div class="eyebrow">Architecture notes / 2026-12-08</div><h1>SmartFlight 核心 Loop<br>谁继续，谁结束，嵌套循环各管什么</h1><p>模型根据用户目标和工具返回决定下一步；程序执行工具、保存证据，并检查参数与引用。本文按当前源码解释运行机制，同时对照本机 DSH 的循环实现。</p><div class="meta">SmartFlight 源码：@@REV@@ · DSH 已安装包：@@VERSION@@</div><span class="pill">整体架构图</span><span class="pill">双层循环拆解</span><span class="pill">结束条件与计划打勾</span><span class="pill">DSH 源码对照</span></header>
<nav aria-label="文档目录"><a href="#overview">整体架构</a><a href="#loops">嵌套循环</a><a href="#finish">如何结束</a><a href="#plan">计划与打勾</a><a href="#dsh">DSH 对照</a><a href="#code">核心代码</a><a href="#sources">源码索引</a></nav>

<section id="overview"><span class="num">01 / SYSTEM</span><h2>从页面到最终答案</h2><p class="lead">当前页面先创建一个服务端任务，再轮询任务状态。主业务循环位于 <code>trip_graph.py</code>，由 <code>langchain.agents.create_agent</code> 构建的图驱动。</p>
<div class="diagram"><svg viewBox="0 0 1080 425" role="img" aria-labelledby="arch-title arch-desc"><title id="arch-title">SmartFlight整体架构</title><desc id="arch-desc">React通过FastAPI创建任务，前置模型解析后进入主Agent循环。模型选择工具访问供应商，结果回到模型，任务与查询证据写入MySQL，前端轮询显示结果。</desc><defs><marker id="arrow" markerWidth="9" markerHeight="8" refX="8" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="#668a9a"/></marker></defs>
<rect class="node" x="20" y="65" width="200" height="90" rx="12"/><text x="120" y="99" text-anchor="middle">React 页面</text><text class="small" x="120" y="125" text-anchor="middle">输入 / 卡片 / 计划 / 依据</text>
<rect class="node" x="285" y="65" width="200" height="90" rx="12"/><text x="385" y="99" text-anchor="middle">FastAPI 持久任务入口</text><text class="small" x="385" y="125" text-anchor="middle">POST /conversations/turns</text>
<rect class="node" x="550" y="65" width="200" height="90" rx="12"/><text x="650" y="99" text-anchor="middle">前置需求解析（模型）</text><text class="small" x="650" y="125" text-anchor="middle">travel.interpret → Trip</text>
<rect class="node-primary" x="815" y="65" width="245" height="90" rx="12"/><text x="938" y="99" text-anchor="middle">主 Agent / ReAct</text><text class="small" x="938" y="125" text-anchor="middle">模型 ↔ 工具结果 / 自主选择</text>
<path class="edge" d="M220 110H285"/><path class="edge" d="M485 110H550"/><path class="edge" d="M750 110H815"/>
<text class="label" x="120" y="30" text-anchor="middle">前端不承担模型执行</text><text class="label" x="650" y="30" text-anchor="middle">非必跑的旅行步骤清单</text>
<rect class="node" x="815" y="255" width="245" height="90" rx="12"/><text x="938" y="288" text-anchor="middle">Python 工具层</text><text class="small" x="938" y="316" text-anchor="middle">flights / hotels / sights / route</text>
<path class="edge" d="M915 155V255"/><path class="edge-teal" d="M980 255V155"/><text class="small" x="862" y="207">调用</text><text class="small" x="991" y="207">观察</text>
<rect class="node" x="550" y="255" width="200" height="90" rx="12"/><text x="650" y="288" text-anchor="middle">独立供应商服务</text><text class="small" x="650" y="316" text-anchor="middle">测试使用 mock v2 / HTTP</text><path class="edge" d="M815 285H750"/><path class="edge-teal" d="M750 319H815"/>
<rect class="node-primary" x="285" y="255" width="200" height="90" rx="12"/><text x="385" y="288" text-anchor="middle">MySQL</text><text class="small" x="385" y="316" text-anchor="middle">任务 / 事件 / 查询 / 计划</text><path class="edge" d="M385 155V255"/><text class="small" x="396" y="207">任务与事件落库</text>
<path class="edge dash" d="M870 345V383H485V345"/><text class="small" x="650" y="402" text-anchor="middle">查询结果与计划由 Turn 写入会话状态</text>
<rect class="node" x="20" y="255" width="200" height="90" rx="12"/><text x="120" y="288" text-anchor="middle">页面读取任务与历史</text><text class="small" x="120" y="316" text-anchor="middle">每约900ms轮询 / 刷新恢复</text><path class="edge" d="M120 255V155"/><path class="edge dash" d="M285 300H220"/>
</svg></div>
<div class="grid"><div class="card"><h3>本轮上下文</h3><p>用户原话、近期请求、个人偏好、前置 Trip、日期时区，以及会话历史查询、任务计划、观察和已交付答案。主模型自行填写工具参数。</p></div><div class="card"><h3>进程与恢复边界</h3><p>后端线程执行任务，关闭浏览器不会主动取消它。服务进程退出会终止线程；重启将原 running 任务标记 interrupted，保留记录，但没有自动恢复到某条指令。</p></div></div>
<p class="foot">本文主线是当前 React 使用的持久任务 API。仓库另有旧 <code>/chat/stream</code> 接口，不应把它的断连行为混同当前入口。本地工作目录可保存条件快照，不承担 Agent 的主要持久状态；<code>checkpointer=False</code>，状态主要由应用代码写入 MySQL。</p></section>

<section id="loops"><span class="num">02 / NESTED LOOPS</span><h2>你看到的两层循环，确实存在</h2><div class="callout"><b>外层推进旅行任务；内层纠正这一轮模型生成的工具调用。</b> 内层返回一个合法调用后才执行工具，得到业务结果后再回外层。两者都可能再次调用模型，但触发原因不同。</div>
<div class="diagram"><svg viewBox="0 0 1080 670" role="img" aria-labelledby="loop-title loop-desc"><title id="loop-title">SmartFlight外层业务循环与内层纠错循环</title><desc id="loop-desc">外层模型生成工具调用，内层最多两次检查及纠正无效调用。合法调用进入执行，普通结果返回外层，finish和ask进入结束分支。模型请求自身另有网络重试。</desc>
<rect x="22" y="24" width="1036" height="620" rx="18" fill="#edf6f6" stroke="#93bfc1"/><text x="44" y="56">外层：LangGraph 业务循环</text><text class="small" x="44" y="80">继续查询 / 改参数 / 改计划 / 追问 / 交付</text>
<rect x="210" y="105" width="830" height="270" rx="14" fill="#fffaf1" stroke="#d4b57d"/><text x="230" y="135">内层：wrap_model_call → for range(2)</text>
<rect class="node-primary" x="245" y="168" width="230" height="80" rx="10"/><text x="360" y="200" text-anchor="middle">调用同一个主模型</text><text class="small" x="360" y="225" text-anchor="middle">tool_choice="required"</text>
<rect class="node" x="565" y="168" width="210" height="80" rx="10"/><text x="670" y="200" text-anchor="middle">校验工具调用</text><text class="small" x="670" y="225" text-anchor="middle">参数 / 批次 / 计划 / 引用</text><path class="edge" d="M475 208H565"/>
<rect class="node-warn" x="565" y="285" width="450" height="60" rx="10"/><text x="790" y="310" text-anchor="middle">不合法 → 本批工具不执行 → 反馈校验错误</text><text class="small" x="790" y="331" text-anchor="middle">首轮失败可纠正1次；第二次仍失败则中止</text><path class="edge" d="M670 248V285"/><path class="edge" d="M565 315H360V248"/><text class="label" x="414" y="305">纠正调用</text>
<rect class="node" x="805" y="168" width="210" height="80" rx="10"/><text x="910" y="198" text-anchor="middle">模型请求的网络重试</text><text class="small" x="910" y="220" text-anchor="middle">live_retry / 可取消 / 有上限</text><path class="edge dash" d="M475 180H510V151H910V168"/>
<path class="edge-teal" d="M565 225H515V438"/><text class="label" x="475" y="401">合法</text>
<rect class="node-primary" x="390" y="438" width="250" height="76" rx="10"/><text x="515" y="469" text-anchor="middle">执行模型选择的工具</text><text class="small" x="515" y="494" text-anchor="middle">Turn.act / 不规定业务顺序</text>
<rect class="node" x="45" y="438" width="280" height="76" rx="10"/><text x="185" y="468" text-anchor="middle">查询 / 更新计划 / 路线工具</text><text class="small" x="185" y="493" text-anchor="middle">记录真实结果 → 交回外层模型</text><path class="edge" d="M390 476H325"/><path class="edge-teal" d="M185 438V208H245"/>
<rect class="node" x="725" y="438" width="290" height="76" rx="10"/><text x="870" y="468" text-anchor="middle">finish 或 ask</text><text class="small" x="870" y="493" text-anchor="middle">模型明确交付 / 暂停等待用户</text><path class="edge" d="M640 476H725"/>
<rect class="node-primary" x="725" y="558" width="290" height="60" rx="10"/><text x="870" y="584" text-anchor="middle">结束本轮，保存并展示</text><text class="small" x="870" y="605" text-anchor="middle">不再让第二个模型改写最终答案</text><path class="edge" d="M870 514V558"/>
<text class="small" x="45" y="570">异常 / 取消 / 图步数耗尽：停止并保留已取得结果</text><text class="small" x="45" y="596">recursion_limit=64 是图执行步数限制，不等于64次模型调用</text>
</svg></div>
<div class="buttons" aria-label="查看不同循环说明"><button type="button" data-loop="business" aria-pressed="true">业务循环</button><button type="button" data-loop="repair" aria-pressed="false">调用纠错</button><button type="button" data-loop="network" aria-pressed="false">网络重试</button><button type="button" data-loop="ui" aria-pressed="false">页面轮询</button></div><div id="loop-detail" class="detail-panel" aria-live="polite">业务循环：一次工具返回后，由模型决定下一步。可以再次查同一服务、换参数、更新计划，或选择 ask / finish。没有“机票→酒店→景点”的必跑顺序。</div>
<div class="table"><table><tr><th>循环</th><th>什么时候再转一圈</th><th>何时退出</th></tr><tr><td>外层业务</td><td>普通工具返回，仍未closed或accepted</td><td>ask / finish，或取消、错误、运行限制</td></tr><tr><td>内层纠错</td><td>生成了无效工具调用，追加ToolMessage反馈</td><td>调用合法即返回；最多2次生成，不是2次额外重试</td></tr><tr><td>网络重试</td><td>连接失败或指定可重试状态</td><td>成功、不可重试、取消或耗尽3次重试；即最多4次尝试</td></tr><tr><td>前端轮询</td><td>任务仍为running</td><td>拿到终态，显示response或error；不负责Agent决策</td></tr></table></div>
<p class="foot">一次外层模型步骤在特殊失败组合下可能出现多次真实API尝试：纠错最多2次 × 每次网络最多4次。不能用图步数或“模型步骤数”直接当作真实请求数；其余工具层重试还需单独统计。</p></section>

<section id="finish"><span class="num">03 / TERMINATION</span><h2>模型如何知道“可以了”</h2><p>“目标是否已经满足”由模型结合原话与观察判断；它通过显式工具调用表达结论。程序检查可检查的结构和证据引用，不替模型完成全面业务验收。</p><div class="grid"><div class="card"><h3>finish：提交最终交付</h3><ol><li>模型提交summary、表格、notes及机酒选项引用，可同时提交最终plan。</li><li>程序验证选项存在、引用价格一致、表格列宽一致、计划状态与依据合法。</li><li><code>set_plan(..., closing=True)</code>保存计划及答案；<code>review(verdict="accept")</code>设置accepted。</li><li>下一次进入<code>before_model</code>时直接跳到end，不再发出下一次模型请求。</li></ol></div><div class="card"><h3>ask：暂停等待用户</h3><ol><li>模型认为某个用户决策阻塞继续执行。</li><li>提交question、可选choices与plan；计划可以保留pending。</li><li><code>closed=True</code>，工具声明<code>return_direct=True</code>，结束本轮。</li><li>用户补答后开启新轮，加载已有查询与计划继续处理。</li></ol></div></div>
<div class="callout warn"><b>finish通过 ≠ 答案所有句子都有依据。</b> 当前代码校验选中机酒报价及引用存在性，但不会逐句核验summary、表格任意文本和notes。主模型仍可能写出无依据补充，这正是此前测试发现的实际缺口。</div>
<div class="table"><table><tr><th>层次</th><th>“完成”的含义</th></tr><tr><td>Agent accepted</td><td>模型经finish提交最终答案，程序校验通过。当前finish路径直接使用verdict=accept；没有独立第二模型否决。</td></tr><tr><td>计划项 completed</td><td>模型将某项标记完成，并给出理由和证据引用。程序核对引用存在，证据是否足以证明完成仍依赖模型。</td></tr><tr><td>app_turns.completed</td><td>本轮返回了非incomplete的response。包括追问等正常结束，不意味着整个旅行任务已达成。</td></tr><tr><td>业务验收通过</td><td>独立核对用户目标、工具事实、最终页面、MySQL及刷新恢复后的结果；不能仅看上述状态字段。</td></tr></table></div></section>

<section id="plan"><span class="num">04 / PLAN &amp; EVIDENCE</span><h2>有计划，也有“打勾”，但不是必跑流程</h2><p>模型按需调用 <code>write_todos</code> 创建和调整任务。简单查询允许不建计划直接结束；工具调用没有固定顺序。更新计划也不等于执行计划中的全部动作。</p><div class="table"><table><tr><th>状态</th><th>语义</th><th>当前要求</th></tr><tr><td>pending</td><td>待处理</td><td>ask时可保留，finish时不能悬而未决</td></tr><tr><td>in_progress</td><td>正在处理</td><td>由模型调整；调用了工具不自动变completed</td></tr><tr><td>completed ✓</td><td>模型判断已完成</td><td>必须有reason和真实存在的evidence引用</td></tr><tr><td>cancelled</td><td>不再需要</td><td>保留原任务ID并说明原因，不能直接删掉旧任务</td></tr><tr><td>blocked</td><td>暂时无法完成</td><td>必须有原因；finish时notes说明限制，允许部分交付</td></tr></table></div>
<pre><code>{
  "id": 1,
  "content": "查询符合双床双早与预算的杭州酒店",
  "status": "completed",
  "reason": "本轮选项满足条件，已在最终表格说明价格与晚数",
  "evidence": [
    {"source": "query", "id": 2},
    {"source": "answer", "id": 2, "section": "rows"}
  ]
}</code></pre><p class="foot">上例仅说明schema；ID必须来自当前会话实际记录，不能直接照抄为真实完成依据。可引用query、observation、user和answer四类来源。</p>
<div class="grid"><div class="card"><h3>工具清单</h3><p><code>flights</code>、<code>hotels</code>、<code>directory</code>、<code>nearby</code>、<code>expand</code>、<code>screen</code>、<code>route</code>、<code>flight_alert</code>、<code>write_todos</code>、<code>ask</code>、<code>finish</code>。</p><p>ask和finish必须独占一批。其余独立调用可以同批提出；当前invoke配置max_concurrency=1，不能据此宣称工具实际并行。</p></div><div class="card"><h3>MySQL关联</h3><p><code>app_state.agent_plan</code>：todos、observations、requests、deliveries。<code>query_results</code>：参数、选项、query_id、observed_at。<code>query_delivery</code>：最终答案与追问。</p><p><code>app_turns</code>保存状态与响应，<code>app_events</code>保存实际公开执行事件；TaskReview展示这些记录。</p></div></div></section>

<section id="dsh"><span class="num">05 / DSH COMPARISON</span><h2>DSH 也嵌套，但把“请求失败”和“工具错误”分开</h2><p class="lead">本节依据本机安装包 <code>@deepseek-ai/dsh-agent-loop @@VERSION@@</code>。本地Git克隆是另一版本，未混用。本次是源码对照，没有新增DSH真实运行用例。</p>
<div class="diagram"><svg viewBox="0 0 1080 565" role="img" aria-labelledby="dsh-title dsh-desc"><title id="dsh-title">DSH循环层级</title><desc id="dsh-desc">kick驱动多个turn，每个turn循环多个step，step内部仅在模型请求失败且策略允许时重试。普通工具成功或参数错误写入会话，回到下一step。无工具调用或工具主动结束可结束，仍需检查新消息和停止钩子。</desc>
<rect x="15" y="15" width="1050" height="535" rx="16" fill="#f0f5fa" stroke="#aac0d5"/><text x="40" y="47">kick()：会话驱动 / while (await turn())</text>
<rect x="50" y="72" width="985" height="448" rx="14" fill="#ebf6f4" stroke="#90bcba"/><text x="72" y="104">turn()：外层业务步骤 / while (true)</text>
<rect x="90" y="130" width="700" height="235" rx="12" fill="#fff8ed" stroke="#ceb27d"/><text x="112" y="162">step()：单步请求 / 内层while(true)</text>
<rect class="node" x="125" y="195" width="220" height="70" rx="10"/><text x="235" y="225" text-anchor="middle">模型流式请求</text><text class="small" x="235" y="248" text-anchor="middle">会话日志构建上下文</text>
<rect class="node-warn" x="435" y="195" width="310" height="70" rx="10"/><text x="590" y="223" text-anchor="middle">请求失败 → agent/request-error</text><text class="small" x="590" y="247" text-anchor="middle">插件策略决定 retry 或退出</text><path class="edge" d="M345 230H435"/><path class="edge" d="M590 265V305H235V265"/><text class="label" x="395" y="329" text-anchor="middle">只有策略返回retry才进入下一次请求尝试</text>
<rect class="node-primary" x="110" y="405" width="335" height="75" rx="10"/><text x="277" y="435" text-anchor="middle">有工具调用 → tools.execute</text><text class="small" x="277" y="459" text-anchor="middle">正常结果 / 参数错误isError都记录</text><path class="edge-teal" d="M160 265V405"/><text class="small" x="170" y="389">模型请求成功</text><path class="edge-teal" d="M110 443H70V180H125V195"/>
<rect class="node" x="525" y="405" width="460" height="75" rx="10"/><text x="755" y="435" text-anchor="middle">无工具调用 / 工具concluded → 候选结束</text><text class="small" x="755" y="459" text-anchor="middle">检查next-step消息与turn-stopping钩子再结束</text><path class="edge" d="M345 249H395V383H755V405"/>
<text class="small" x="816" y="172">不是固定两次纠错</text><text class="small" x="816" y="203">工具错误回到下一step</text><text class="small" x="816" y="234">模型重新选择动作</text><text class="small" x="816" y="285">max-tokens、取消和</text><text class="small" x="816" y="311">错误另有明确终态</text>
</svg></div>
<div class="table"><table><tr><th>比较点</th><th>SmartFlight当前实现</th><th>DSH安装版核心实现</th></tr><tr><td>业务循环</td><td>LangGraph模型/工具节点往返</td><td>turn()调用step()，普通工具结果返回null继续</td></tr><tr><td>工具参数错误</td><td>wrap_model_call内部纠错，最多2次生成；无效批次不执行</td><td>defineTool抛ToolArgsError；工具管线转为isError并记录tool/result，下一业务step看到错误后继续决策</td></tr><tr><td>模型请求错误</td><td>live_retry最多3次重试，连接或指定状态码可重试</td><td>step内层循环经agent/request-error扩展点；llm-retry按provider策略执行，支持normal上限或always模式</td></tr><tr><td>正常结束</td><td>要求显式finish或ask；tool_choice=required</td><td>无tool-call通常为completed；工具也可concludesTurn；新输入/停止钩子可能继续下一step</td></tr><tr><td>计划与业务完成</td><td>计划schema和证据检查嵌入Turn；finish关联交付</td><td>核心loop是通用执行机制，不在上述结束路径校验旅行计划是否完整</td></tr><tr><td>记录层次</td><td>app_turns、app_events、app_state；应用维护跨轮状态</td><td>turn/start、step/start、assistant/attempt、assistant/message、tool/call、tool/result、turn/end等分层事件</td></tr><tr><td>是否固定“查机票→酒店→景点”</td><td>主循环没有这一固定顺序</td><td>通用loop同样不规定旅行工具顺序</td></tr></table></div>
<div class="callout"><b>值得借鉴的是纠错归属：</b>把可恢复的工具参数/执行错误作为正式观察交回同一业务循环；网络重试只处理请求失败。这样每一步及错误都更容易计数和复查。这个方向尚未改入SmartFlight，本次只写文档，不删现有校验或改结束条件。</div>
<p>不能由源码得出“DSH总会正确完成”。DSH没有工具调用时也可能过早结束；SmartFlight强制finish也不能证明答案语义正确。两者都需要点到点验收。DSH的always重试模式不等于本机正在启用无限重试；本文未读取有效provider策略。</p>
<details><summary>展开 DSH 实际源码：结束与工具执行</summary><pre><code>@@DSH_STEP@@</code></pre></details>
<details><summary>展开 DSH 实际源码：请求失败重试扩展点</summary><pre><code>@@DSH_RETRY@@</code></pre></details>
<details><summary>展开 DSH 实际源码：工具参数校验和错误结果</summary><pre><code>@@DSH_SCHEMA@@</code></pre><pre><code>@@DSH_ERROR@@</code></pre></details>
</section>

<section id="code"><span class="num">06 / CODE</span><h2>把框架隐藏的循环展开来看</h2><p>下面是便于阅读的<strong>概念伪代码</strong>，不是新增运行实现。它保留当前“业务循环—调用纠错—执行—结束”的关系，省略框架消息类型、事件写入和异常细节。</p>
<pre><code>while graph_has_budget:                         # 外层：业务推进
    if turn.closed or turn.accepted:
        break

    for attempt in range(2):                    # 内层：一次决策的调用纠错
        response = retry_model_request(        # 网络失败另有重试策略
            context, history, available_tools,
            tool_choice="required",
        )
        if valid_calls(response.tool_calls):
            break
        history += rejected_call_feedback(response)
    else:
        raise InvalidToolCall                  # 不伪造成功

    for call in response.tool_calls:
        observation = execute_tool(call)       # 模型选什么，执行什么
        save_events_and_state(observation)
        history += tool_result(call, observation)

    # 普通工具结果：下一次外层让模型继续判断
    # write_todos：只更新计划，不替模型执行任务
    # ask：closed=True，结束本轮等待用户
    # finish：accepted=True，下次before_model直接结束

save_and_publish_response()                    # 选择引用的真实报价生成卡片
</code></pre>
<details open><summary>实际入口：trip_graph.run</summary><pre><code>@@SF_RUN@@</code></pre></details>
<details><summary>实际结束检查：Dispatch.before_model</summary><pre><code>@@SF_END@@</code></pre></details>
<details><summary>实际两次纠错：Dispatch.wrap_model_call（完整方法）</summary><pre><code>@@SF_REPAIR@@</code></pre></details>
<p class="foot">机票工具内部还会枚举机场/往返候选并做确定性过滤。这属于一次工具执行，不是另一个旅行规划Agent；从主模型传入typed parameters时，nlu.py会复用参数，跳过第二次机票语义提取。</p></section>

<section id="sources"><span class="num">07 / SOURCE MAP</span><h2>从这些位置看核心代码</h2><div class="table"><table><tr><th>你想看什么</th><th>源文件与入口</th></tr>
<tr><td>业务循环入口</td><td><a href="@@BASE@@/backend/src/smartflight/services/trip_graph.py#L695">trip_graph.py:695 · run</a></td></tr>
<tr><td>两次调用纠错</td><td><a href="@@BASE@@/backend/src/smartflight/services/trip_graph.py#L228">trip_graph.py:228 · wrap_model_call</a></td></tr>
<tr><td>结束判断</td><td><a href="@@BASE@@/backend/src/smartflight/services/trip_graph.py#L213">trip_graph.py:213 · Dispatch</a>；<a href="@@BASE@@/backend/src/smartflight/services/trip_graph.py#L573">Turn.act:573</a></td></tr>
<tr><td>校验/计划/证据</td><td><a href="@@BASE@@/backend/src/smartflight/services/trip_graph.py#L340">valid_calls:340</a>；<a href="@@BASE@@/backend/src/smartflight/services/trip_graph.py#L394">plan_errors:394</a>；<a href="@@BASE@@/backend/src/smartflight/services/trip_graph.py#L462">remember_query:462</a></td></tr>
<tr><td>工具定义</td><td><a href="@@BASE@@/backend/src/smartflight/services/trip_graph.py#L610">trip_graph.py:610 · tools</a></td></tr>
<tr><td>后台任务/持久化</td><td><a href="@@BASE@@/backend/src/smartflight/routers/conversations.py#L102">conversations.py · start_turn</a>；<a href="@@BASE@@/backend/src/smartflight/services/persistence.py#L19">persistence.py</a></td></tr>
<tr><td>页面轮询/打勾</td><td><a href="@@BASE@@/frontend/src/conversations.ts#L15">conversations.ts · waitTurn</a>；<a href="@@BASE@@/frontend/src/components/TaskReview.tsx#L77">TaskReview.tsx</a></td></tr>
<tr><td>网络重试</td><td><a href="@@BASE@@/backend/src/smartflight/services/live_retry.py#L39">live_retry.py · lookup</a></td></tr>
<tr><td>DSH安装版</td><td><code>.local/harness-runtime/node_modules/@deepseek-ai/dsh-agent-loop/src/agent.ts</code>：kick 274、turn 334、step 441、结束592–603；同目录相邻包<code>dsh-tools/src/schema.ts:598</code>、<code>pipeline.ts:263</code>、<code>batch.ts:251</code>；<code>dsh-llm-retry/src/index.ts</code>。</td></tr></table></div>
<p class="foot">SmartFlight链接固定到提交@@REV@@，避免主干更新导致含义漂移。DSH证据取自安装包@@VERSION@@并在本页嵌入关键原文；安装包agent.ts SHA256：<code>@@DSH_HASH@@</code>。</p>
<div class="callout warn"><b>阅读边界：</b>文档解释当前实现，没有修改Agent流程。已有mock验收显示报价验新与核心筛选可工作，但无依据附加说明、重复查询及旁栏展示仍有问题；本文不新增“整体测试通过”的结论。</div>
<p class="foot">单文件HTML，架构图为内嵌SVG，交互不依赖CDN。下载到本机后可离线阅读；源码链接需要联网。仅展示公开控制流与证据结构，不展示模型隐藏推理。</p></section>
</main><script>
const descriptions={business:'业务循环：一次工具返回后，由模型决定下一步。可以再次查同一服务、换参数、更新计划，或选择 ask / finish。没有“机票→酒店→景点”的必跑顺序。',repair:'调用纠错：模型返回的调用不符合schema、引用或计划约束时，这一批工具不会执行。程序将错误作为ToolMessage反馈给同一个主模型，最多生成两次。第二次还无效则向外抛错，保留已取得结果。',network:'网络重试：live_retry只在指定可重试失败时再请求同一操作，最多额外3次；等待期间可取消。它不重跑整个对话，也不替模型换目的地或放宽业务条件。',ui:'页面轮询：React约每900ms GET一次任务记录，拿到新事件后更新页面。它不会调用模型或执行旅行工具；后端任务即使没有页面轮询仍能继续运行。'};
document.querySelectorAll('[data-loop]').forEach(button=>button.addEventListener('click',()=>{document.querySelectorAll('[data-loop]').forEach(item=>item.setAttribute('aria-pressed',String(item===button)));document.getElementById('loop-detail').textContent=descriptions[button.dataset.loop];}));
</script></body></html>'''

source=REPO/'backend/src/smartflight/services/trip_graph.py'
dsh_source=DSH/'dsh-agent-loop/src/agent.ts'
tokens={
    '@@REV@@':REV,'@@VERSION@@':VERSION,
    '@@BASE@@':f'https://github.com/zhenyanlab/SmartFlight-Agent/blob/{REV}',
    '@@DSH_HASH@@':hashlib.sha256(dsh_source.read_bytes()).hexdigest(),
    '@@SF_RUN@@':excerpt(source,695,714),
    '@@SF_END@@':excerpt(source,213,226),
    '@@SF_REPAIR@@':excerpt(source,228,286),
    '@@DSH_STEP@@':excerpt(dsh_source,590,609),
    '@@DSH_RETRY@@':excerpt(dsh_source,548,570),
    '@@DSH_SCHEMA@@':excerpt(DSH/'dsh-tools/src/schema.ts',598,605),
    '@@DSH_ERROR@@':excerpt(DSH/'dsh-tools/src/pipeline.ts',278,292),
}
for token,value in tokens.items():PAGE=PAGE.replace(token,value)
assert '@@' not in PAGE
target=DOC/'smartflight-core-loop.html'
target.write_text(PAGE,encoding='utf-8')
static=WORKSPACE/'travel-supplier-service/.runtime/v2-frontend/assets/smartflight-core-loop.html'
if static.parent.exists():static.write_text(PAGE,encoding='utf-8')
print(target)
