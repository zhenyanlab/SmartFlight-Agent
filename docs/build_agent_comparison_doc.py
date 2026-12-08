"""Build a source-backed static comparison; does not change any agent runtime."""
from pathlib import Path
from html import escape
import hashlib
import json
import re
import subprocess

DOC = Path(__file__).resolve().parent
ROOT = DOC.parent.parent
DSH = ROOT / '.local/harness-runtime/node_modules/@deepseek-ai'
CODEX = ROOT / 'codex'
SF = DOC.parent

def rev(repo):
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()

def version(path):
    return json.loads(path.read_text(encoding='utf-8'))['version']

sf_rev, codex_rev = rev(SF), rev(CODEX)
dsh_version = version(DSH / 'dsh-agent-loop/package.json')
cli_version = version(ROOT / '.local/codex-runtime/node_modules/@openai/codex/package.json')
catalog = json.loads((ROOT / '.local/codex-test-home/models.json').read_text(encoding='utf-8'))
catalog_rows = []
for model in catalog['models']:
    base = model.get('base_instructions', '')
    template = model.get('model_messages', {}).get('instructions_template', '')
    catalog_rows.append(f'<tr><td>{escape(model["slug"])}</td><td>{len(base):,}</td><td>{len(template):,}</td><td>{"相同" if base == template else "不同"}</td></tr>')

sources = [
    ('sf-main', 'SmartFlight 主提示词与计划工具说明', SF / 'backend/src/smartflight/services/trip_graph.py', 125, 198),
    ('sf-loop', 'SmartFlight 两次调用生成及校验反馈', SF / 'backend/src/smartflight/services/trip_graph.py', 228, 283),
    ('dsh-assembly', 'DSH 每步组装提示词', DSH / 'dsh-agent-loop/src/agent.ts', 290, 311),
    ('dsh-retry', 'DSH 重试保留本步提示词并刷新上下文', DSH / 'dsh-agent-loop/src/agent.ts', 441, 468),
    ('dsh-end', 'DSH 无工具调用或工具主动结束', DSH / 'dsh-agent-loop/src/agent.ts', 590, 603),
    ('dsh-ask', 'DSH 等待用户答案并返回工具结果', DSH / 'dsh-tool-ask-user/src/index.ts', 97, 120),
    ('codex-base', 'Codex 基础提示词来源优先级', CODEX / 'codex-rs/core/src/session/mod.rs', 1006, 1010),
    ('codex-loop', 'Codex 继续下一步的状态', CODEX / 'codex-rs/core/src/session/turn.rs', 739, 752),
    ('codex-end', 'Codex 停止钩子与完成分支', CODEX / 'codex-rs/core/src/session/turn.rs', 865, 879),
    ('codex-retry', 'Codex 单次采样内部的重试循环', CODEX / 'codex-rs/core/src/session/turn.rs', 2171, 2197),
    ('codex-errors', 'Codex 可恢复工具错误返回模型', CODEX / 'codex-rs/core/src/stream_events_utils.rs', 474, 508),
    ('codex-ask', 'Codex 追问后取得用户答案', CODEX / 'codex-rs/core/src/tools/handlers/request_user_input.rs', 78, 103),
    ('codex-plan', 'Codex 计划更新事件', CODEX / 'codex-rs/core/src/tools/handlers/plan.rs', 86, 99),
]
source_html = []
for ident, title, path, start, end in sources:
    raw = path.read_bytes()
    lines = raw.decode('utf-8').splitlines()
    assert len(lines) >= end, (path, end)
    excerpt = '\n'.join(f'{i+1:4}  {lines[i]}' for i in range(start-1, end))
    relative = path.relative_to(ROOT).as_posix()
    link = ''
    if path.is_relative_to(CODEX):
        link = f'https://github.com/openai/codex/blob/{codex_rev}/{path.relative_to(CODEX).as_posix()}#L{start}'
    elif path.is_relative_to(SF):
        link = f'https://github.com/zhenyanlab/SmartFlight-Agent/blob/{sf_rev}/{path.relative_to(SF).as_posix()}#L{start}'
    source_html.append(f'<details id="{ident}"><summary>{escape(title)}</summary><p class="foot">{escape(relative)} · L{start}–L{end}<br>SHA256：{hashlib.sha256(raw).hexdigest()}</p>' +
                       (f'<p><a href="{link}">查看该提交的源码</a></p>' if link else '') + f'<pre><code>{escape(excerpt)}</code></pre></details>')

# Reuse the visual language of the already delivered, standalone loop document.
previous = (DOC / 'smartflight-core-loop.html').read_text(encoding='utf-8')
css = previous.split('<style>', 1)[1].split('</style>', 1)[0]
body = r'''
<header><div class="eyebrow">Source comparison / 2026-12-08</div><h1>提示词、循环与完成机制<br>SmartFlight · DSH · Codex</h1><p>核心问题：谁决定下一步，错误如何回到模型，什么时候等待用户，什么时候交付；以及提示词怎样组织才能减少重复理解和相互冲突。</p><span class="pill">当前源码事实</span><span class="pill">提示词清单</span><span class="pill">改进建议</span><span class="pill">点到点验收方案</span></header>
<nav aria-label="文档目录"><a href="#scope">版本边界</a><a href="#prompts">提示词</a><a href="#sf">SmartFlight 清单</a><a href="#loop">循环对照</a><a href="#interaction">追问与结束</a><a href="#changes">改进顺序</a><a href="#acceptance">验收方案</a><a href="#sources">源码证据</a></nav>

<section id="scope"><span class="num">01 / SCOPE</span><h2>先区分源码、安装版本和实际请求</h2><div class="table"><table><tr><th>对象</th><th>本次证据</th><th>结论范围</th></tr><tr><td>SmartFlight</td><td><code>@@SF_REV@@</code></td><td>当前工作区源码；本次没有修改运行逻辑</td></tr><tr><td>DSH</td><td>本机已安装 <code>@@DSH_VERSION@@</code></td><td>安装包中 agent-loop、system-prompt、ask-user 等源码；未检查全部有效插件配置</td></tr><tr><td>Codex 源码</td><td><code>@@CODEX_REV@@</code></td><td>本地克隆源码的机制分析，不代表已安装 CLI 与它逐行一致</td></tr><tr><td>Codex 测试环境</td><td>npm CLI <code>@@CLI_VERSION@@</code>；隔离配置和模型目录</td><td>目录包含 DeepSeek 模型及基础提示词；本次没有启动真实模型会话</td></tr></table></div><div class="callout warn">本报告是源码与架构分析，不是新一轮模型评测。既没有证明 DSH/Codex 总能正确完成，也没有把“代码中存在的能力”等同于“当前测试会话已经启用”。</div><p><a href="smartflight-core-loop.html">查看前一份 SmartFlight 核心 Loop 架构文档</a>。本文补充 DSH 追问工具和 Codex 对照。</p></section>

<section id="prompts"><span class="num">02 / PROMPT COMPOSITION</span><h2>DSH 与 Codex 都不是固定的一份大模板</h2><p class="lead">模板文件数、有效提示词段数、模型请求次数是三个不同指标。统计仓库中的所有 Markdown 文件，不能得到一次请求实际使用的提示词数量。</p>
<div class="grid"><div class="card"><h3>DSH：注册、按作用域组装</h3><ol><li>基础身份，以及部署/Agent 的 persona 前缀和后缀。</li><li>插件注册 <code>PromptSection</code>，按顺序与名称排序；可按当前工具集合返回指导内容。</li><li>动态运行事实注册为 <code>PromptContext</code>，与稳定系统指令分开。</li><li>工具名称、说明、参数 schema 由工具提供方给出。</li><li>每个业务 step 调用 <code>assemble()</code>；内层请求重试保留这次组装，允许刷新动态上下文。</li></ol><p>段落最终渲染为系统消息；动态上下文形成带来源的 user 角色快照。可用 <code>complete</code> 覆盖完整系统提示词，但不会因此取消工具 schema。实际段数随插件、角色与作用域而变。</p></div><div class="card"><h3>Codex：模型基础指导 + 分层上下文</h3><ol><li>初始化基础指令时，依次考虑配置覆盖、会话保留指令、模型目录渲染结果。</li><li>另有开发者指令、项目/用户指令、环境、技能及插件上下文；是否注入受配置和当前功能控制。</li><li>工具路由器构建当前可见工具；工具 schema 与提示词历史共同进入请求。</li><li>支持带类型标记的上下文片段及变更；基础指令在不同模式下可能放在请求字段或历史中的专用消息。</li><li>长任务可以触发上下文压缩，继续使用保留的任务上下文。</li></ol><p>因此不能把一个仓库中的 GPT 模板文件当成所有 Codex 请求的固定提示词，更不能据模板中写着 GPT 就判断真实调用了 GPT。</p></div></div>
<div class="diagram"><svg viewBox="0 0 1040 270" role="img" aria-labelledby="prompt-title"><title id="prompt-title">稳定指令、动态上下文和工具定义分开进入同一模型请求</title><defs><marker id="arr" markerWidth="9" markerHeight="8" refX="8" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="#668a9a"/></marker></defs><rect class="node" x="20" y="20" width="275" height="60" rx="10"/><text x="157" y="55" text-anchor="middle">稳定指导：角色 / 原则 / 能力说明</text><rect class="node" x="20" y="105" width="275" height="60" rx="10"/><text x="157" y="140" text-anchor="middle">动态上下文：日期 / 状态 / 历史</text><rect class="node" x="20" y="190" width="275" height="60" rx="10"/><text x="157" y="225" text-anchor="middle">工具定义：用途 / 参数 / 输出</text><path d="M295 50H360V135H410M295 135H410M295 220H360V135" fill="none" stroke="#668a9a" stroke-width="2"/><path d="M360 135H410" stroke="#668a9a" marker-end="url(#arr)"/><rect class="node-primary" x="410" y="88" width="250" height="94" rx="12"/><text x="535" y="125" text-anchor="middle">按本步配置组装请求</text><text class="small" x="535" y="153" text-anchor="middle">保留来源、角色与可见工具</text><path d="M660 135H730" stroke="#668a9a" stroke-width="2" marker-end="url(#arr)"/><rect class="node-primary" x="730" y="88" width="285" height="94" rx="12"/><text x="872" y="125" text-anchor="middle">同一主模型决定下一步</text><text class="small" x="872" y="153" text-anchor="middle">调用工具 / 追问 / 交付</text></svg></div>
<h3>本机 Codex 测试模型目录的实际情况</h3><p><code>.local/codex-test-home/models.json</code> 中有两个模型条目。按字符数统计如下，不是 token 数，也不是一次请求的总长度：</p><div class="table"><table><tr><th>模型条目</th><th>base_instructions 字符数</th><th>instructions_template 字符数</th><th>同一条目两字段内容</th></tr>@@CATALOG@@</table></div><p>两个字段不能直接算作两份同时执行的提示词。目录里包含 Codex 编程代理风格的指导；用于旅行对比时，要记录这份基础指导与实际工具、项目说明，避免把模型、提示词或工具差异全归因于 loop。文件内容本身不证明某次真实请求采用了哪一字段。</p></section>

<section id="sf"><span class="num">03 / SMARTFLIGHT INVENTORY</span><h2>SmartFlight：9 处业务提示词，执行位置不同</h2><p>口径：按独立模型任务入口计数，不按字符串段落或工具描述计数。以下是源码清单，不表示一轮执行 9 次模型调用。</p><div class="table"><table><tr><th>任务</th><th>位置</th><th>当前角色</th></tr>
<tr><td>1. 主 ReAct 决策</td><td>services/trip_graph.py:125</td><td>SYSTEM；工具选择、追问、计划、最终交付</td></tr>
<tr><td>2. 旅行需求解析</td><td>services/travel.py:78</td><td>主循环之前的 interpret；形成 Trip</td></tr>
<tr><td>3. 官方景点目录匹配</td><td>services/sights.py:35</td><td>five_a 按目的地匹配目录；由相应工具路径触发</td></tr>
<tr><td>4. 候选景点选择</td><td>services/sights.py:56</td><td>select_places；真实搜索候选筛选，mock 快捷分支可跳过</td></tr>
<tr><td>5. 景点适配筛选</td><td>services/visit_graph.py:48</td><td>screen；由主模型按需选择</td></tr>
<tr><td>6. 行程审查</td><td>services/travel.py:303</td><td>review_visit 保留定义；当前生产源码搜索未找到调用方，不应称作 finish 后必跑审查</td></tr>
<tr><td>7. 旧机票条件提取</td><td>agent/extract_query.py:271</td><td>未提供结构化参数的旧调用路径；主循环传参数时跳过</td></tr>
<tr><td>8. 旧偏好提取</td><td>agent/extract_preference.py:142</td><td>与旧条件提取路径关联；主循环传参数时跳过</td></tr>
<tr><td>9. 推荐说明改写</td><td>services/recommendation_text.py:64</td><td>聊天格式化辅助路径保留；不是主循环 finish 后第二模型重写最终答案</td></tr>
</table></div><p>此外还有模拟环境补充指令、DeepSeek 结构化输出指导、write_todos 说明、其他工具描述及校验失败反馈。它们同样影响模型行为，但不另算独立业务模型任务。</p><div class="callout">主要优化目标应是减少重复语义解释与冲突职责，而不是为了减少数字删除提示词。前置 Trip 与主模型都理解用户需求，需要通过对比验收判断哪些前置字段可改为普通上下文或移除。</div></section>

<section id="loop"><span class="num">04 / LOOP</span><h2>三个项目的循环职责对照</h2><div class="table"><table><tr><th>机制</th><th>SmartFlight 当前</th><th>DSH 安装包源码</th><th>Codex 本地源码</th></tr><tr><td>业务循环</td><td>LangGraph 模型与工具节点往返</td><td>kick → turn → step；工具结果交回下一 step</td><td>run_turn 外层循环；采样、执行工具、记录结果后判断是否继续</td></tr><tr><td>内层循环</td><td>wrap_model_call 最多生成两次合法工具调用；每次另有网络重试</td><td>step 内在模型请求失败且策略允许时重试</td><td>run_sampling_request 内处理流式请求重试；预算由 provider 等运行配置决定</td></tr><tr><td>可恢复工具错误</td><td>无效批次不执行；在内层给反馈，仍错误则抛出</td><td>参数/执行错误可记录为 isError 工具结果，再由模型决策</td><td>RespondToModel 等错误写为工具结果，needs_follow_up=true；Fatal 仍终止</td></tr><tr><td>继续依据</td><td>普通工具返回且未 closed/accepted</td><td>普通工具结果、下一步消息与停止钩子等</td><td>model_needs_follow_up 或待处理输入；另有停止钩子、运行状态和取消分支</td></tr><tr><td>业务正确性</td><td>finish 校验结构和部分引用，不核验全部语义</td><td>正常结束不证明目标已满足</td><td>无后续调用、计划打勾和停止钩子均不自动证明旅行事实正确</td></tr></table></div>
<pre><code>Codex 主路径示意（解释用伪代码，不是新增实现）
while 任务仍可运行:
    组装本步上下文与工具
    结果 = 请求模型并执行工具()   # 请求内部有流式失败重试
    保存消息、工具结果和可恢复错误
    需要继续 = 工具等后续处理需要继续 or 有待处理用户输入
    按需压缩上下文
    if 不需要继续:
        检查停止钩子与任务状态
        if 允许结束: 返回本轮结果
    # 取消、致命错误、预算限制另有退出分支</code></pre><p>Codex 的 needs_follow_up 是执行器状态，不是让模型输出一个字符串“继续”再用正则判断。调用工具所产生的后续处理需求会推动循环继续。三者都不必规定“机票 → 酒店 → 景点”的必跑顺序。</p></section>

<section id="interaction"><span class="num">05 / ASK & FINISH</span><h2>都有追问和结束能力，接口不同</h2><div class="table"><table><tr><th>对象</th><th>追问</th><th>结束</th><th>计划</th></tr><tr><td>SmartFlight</td><td>ask 设置 closed，当前轮结束；用户补答后新轮加载已有状态</td><td>显式 finish，结构与引用通过后 accepted；下一 before_model 跳到 end</td><td>write_todos；任务状态和证据引用保存到应用状态</td></tr><tr><td>DSH</td><td>ask_user_question 默认等待回答，答案作为工具结果继续；可选 timed 模式允许问题待答时继续独立工作</td><td>通常无 tool-call 即候选结束；工具可 concludesTurn，停止钩子/新消息还能继续</td><td>是否提供具体计划能力取决于配置；核心 loop 不内置旅行计划验收</td></tr><tr><td>Codex</td><td>request_user_input 等待返回；另有异步追问实现，立即接受问题并发送 UI 事件。可用性受模式/目录/功能配置影响</td><td>主路径不要求一个名为 finish 的工具；检查后续需求、待处理输入及停止钩子</td><td>update_plan 发布计划更新事件；不是自动执行计划，也不是旅行证据验收器</td></tr></table></div><div class="callout warn">更正容易产生的误解：DSH 有专门的追问工具。没有强制 finish 工具，不代表没有结束机制；追问工具存在，也不意味着所有 CLI 或测试会话都能显示并回答问题。</div><p>SmartFlight 可以保留 finish 作为结构化交付接口。借鉴 DSH/Codex 的错误与等待机制，不需要顺带删除用户页面所需的机票、酒店、行程和证据结构。</p></section>

<section id="changes"><span class="num">06 / PROPOSED CHANGES</span><h2>建议分三步改进；本次尚未实施</h2><div class="card"><h3>第一步：把提示词拆成职责清楚的模块</h3><p>保留一个主 ReAct 决策入口。稳定的角色与行为原则归主提示词；工具参数、报价单位、返回字段和能力限制归工具定义；用户原话、日期时区、偏好、计划、观察和历史交付归动态上下文。实际返回价格及限制仍以本次工具结果为依据。</p><p>同步记录每次请求的提示词版本/摘要、工具集合、step 与 attempt。这样失败可追溯到具体模型输入，而不只知道“用了某个模板”。记录须排除密钥和不必要的敏感内容。</p></div><div class="card"><h3>第二步：统一可恢复错误与业务循环</h3><p>将工具参数及可恢复执行错误转为带 call_id、状态和错误详情的正式工具观察，回到主循环。网络重试只处理可重试请求失败。保留确定性 schema/引用校验、取消与运行预算；不把无效请求送给供应商，也不以错误冒充零结果。</p><p>目标是取消独立“最多两次生成”对业务恢复的割裂，而非无限重试。不要用新字符串规则推断用户意图或修补模型答案；若需要你明确同意的例外，必须先单独说明并取得同意。</p></div><div class="card"><h3>第三步：减少重复解释，补齐等待与恢复</h3><p>先对比前置 interpret 与主 ReAct 的职责：将没有必要提前决定的起终点角色、时间分配等留给主模型，逐项验证后再移除重复解析。已有历史路径先查调用方，不能直接删光。</p><p>追问以结构化问题 ID、待答状态、用户答案和续接事件关联。独立工作是否继续由模型决定；必需答案未到不能当成默认同意。保留 MySQL 持久化，浏览器刷新后仍能看到问题、计划及已完成结果。不要为此把全部 DSH/Codex 框架搬进项目。</p></div><div class="callout">你的铁律继续适用：不新增自然语言字符串/正则业务判断；不写死旅行处理顺序；改完必须用有意义的点到点用例验收。特殊情况须你明确同意；遇到难题先用同一案例对照 DSH 的真实执行再借鉴。</div></section>

<section id="acceptance"><span class="num">07 / ACCEPTANCE PLAN</span><h2>验证改进有没有用，而不只验证循环能跑</h2><p>以下是针对本次建议的候选回归范围，状态均为<strong>待执行</strong>；不会冒充已跑完的 64 条评测或新增已通过数量。实现时优先复用既有测试集中对应案例。</p><div class="table"><table><tr><th>用例</th><th>需要证明什么</th><th>页面与持久化检查</th></tr><tr><td>济南往返上海；周三晚到、周五晚回</td><td>多轮补充后仍把济南作为出发/返回地，上海作为游玩目的地；不重复追问已知事实</td><td>实际工具参数、机酒日期、最终行程一致；刷新后保持</td></tr><tr><td>杭州与上海三日安排</td><td>存在影响路线的真实歧义时模型提出选择；已有明确出发含义时不过度追问</td><td>问题与答案 ID 对应，答案进入后续模型上下文</td></tr><tr><td>日期变更与新报价</td><td>受影响服务重查，未受影响事实可有说明地复用；报价版本可追溯</td><td>页面选项与 MySQL query_id、价格、日期吻合</td></tr><tr><td>一次可恢复参数错误</td><td>无效请求未执行；错误作为观察，模型自主改参或追问</td><td>日志能区分业务 step 与请求 attempt；不出现虚假成功</td></tr><tr><td>等待用户时刷新/重开</td><td>问题不丢失；必需答案未到不误当授权</td><td>React → FastAPI → 专用 MySQL 数据 → 刷新恢复</td></tr><tr><td>计划与最终交付</td><td>标记完成有依据；最终实际行程、表格、备注对应当前结果</td><td>不是只验 completed 状态，而是检查业务内容</td></tr></table></div><p>使用独立稳定 mock 供应商和隔离测试数据。可恢复错误仅做一次有目的的定向验收，不引入随机故障干扰主要评测。真实模型链路、接口集成与页面端到端分别记录；固定模型、模型参数、mock 数据版本和用户案例，记录各框架自己的有效提示词及工具差异。</p></section>

<section id="sources"><span class="num">08 / SOURCE EVIDENCE</span><h2>源码摘录与复查入口</h2><p>下列片段直接从本机文件生成，带行号、提交和文件哈希；DSH 源码已嵌入，离线也可看。GitHub 链接指向对应提交，需联网才能访问。</p>@@SOURCES@@</section>
<p class="foot">交付范围：HTML 架构说明与改进建议。没有修改 SmartFlight、DSH 或 Codex 的运行代码，没有新增模型评测结论。本文是静态说明文件，不是新的业务应用或持久化方案。</p>
'''
for key, value in {'SF_REV': sf_rev, 'CODEX_REV': codex_rev, 'DSH_VERSION': dsh_version,
                   'CLI_VERSION': cli_version, 'CATALOG': ''.join(catalog_rows),
                   'SOURCES': ''.join(source_html)}.items():
    body = body.replace('@@' + key + '@@', value)
assert not re.search(r'@@[A-Z_]+@@', body)
page = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SmartFlight · DSH · Codex：提示词与循环改进</title><style>' + css + '</style></head><body><main>' + body + '</main></body></html>'
output = DOC / 'agent-prompts-and-loop-comparison.html'
output.write_text(page, encoding='utf-8')
served = ROOT / 'travel-supplier-service/.runtime/v2-frontend/assets' / output.name
served.write_bytes(output.read_bytes())
print(output)
print('Bytes:', output.stat().st_size)
