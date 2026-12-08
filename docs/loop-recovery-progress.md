# 主循环错误恢复改进 · 2026-12-08

范围：先完成方案第一项，不同时改写提示词或前置需求解析。基线 ee5758b。

完成条件：可恢复调用错误进入正式图状态；无效批次不执行；模型自主修正或追问；取消与有限运行保留。真实 DeepSeek + 独立稳定供应商，通过 React 页面执行多轮历史案例，核对 MySQL 和刷新恢复。只将实际通过的路径记为通过。

实现：wrap_model_call 保留单次模型请求及网络重试；新增 after_model 图节点复用既有参数/引用/计划校验，错误作为 ToolMessage 及持久观察返回主循环，jump_to=model。不新增自然语言字符串判断，不固定业务工具顺序。

已验证：改前图级回归在两次错误后抛 No valid tool call；改后13项协议检查通过，包括连续三次无效调用后交付、运行预算耗尽、空调用、未知工具及缺参数。这些是脚本模型测试，不能证明真实模型业务质量。

环境：新端口8023，专用数据库 smartflight_loop_test_20261208；稳定供应商8022/v2/success/standard，quote_version=1。既有8018/8019/8022服务不重启。前端复用已构建的mock-v2验收页面，本次没有前端代码变更。

## 实际验收完成

- 3个会话、6轮真实DeepSeek任务，全部正常结束；4项验收目标中2项部分通过，2项通过相应的恢复/承接检查。没有将completed当作业务全通过。
- 上海会话092b0555-f7aa-4141-aca9-0bbb1e0c4837：补答“济南往返”后目的地仍为上海，最终行程和机酒卡片可刷新恢复；仍有未经确认推断常驻地及晚到酒店冲突，部分通过。
- 酒店会话a89f8117-5e76-4100-b9f6-5a9e33c20f8e：简单查询没有强制计划或额外机票/景点；备注错误泛化晚到属性，部分通过。
- 同酒店会话第2轮5fdef529-82b3-4dc9-a9d4-76e33e150ae8：改为12/17–19、500元预算、双床双早，模型先write_todos+hotels，再finish。第一次finish引用不存在的答案ID 3，被after_model记录validation observation 4，未执行交付；模型随后改为实际查询/用户依据，成功finish。只查询一次酒店，选项480元/晚、两晚960元，3项任务完成并有实际引用；答案和计划刷新一致。这是自然触发的真实模型恢复，没有人为注入错误。
- 追问会话1d59455a-bf8e-45fb-ae9b-ea4d6f115858：缺参数ask、刷新问题保留；补答济南12/10单程直飞后正确交付TNA→SYX，刷新一致。没有真实预订或扣款。
- 15项图/协议检查通过（脚本模型），14项数据库报价/引用审计通过。错误执行期分类、全量64题、长任务容量和网络故障专项未覆盖。
- 报告：docs/loop-recovery-acceptance.html，服务副本http://127.0.0.1:8022/assets/loop-recovery-acceptance.html。
- 证据：deployment/test-data/loop-20261208/results.json、audit.json、protocol-tests.xml。启动：deployment/start-smartflight-loop.py；读库导出：deployment/check-loop-recovery.py；报告/审计：deployment/report-loop-recovery.py。
- 业务修改仅trip_graph.py；未实施后续提示词模块化、前置解析整理、新等待状态设计。未提交git。既有共享测试服务未重启。
