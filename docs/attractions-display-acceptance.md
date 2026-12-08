# 景点展示精简验收（2026-12-08）

用户要求移除“已查询城市 · 模拟景点”区块。ChatMessage 删除 Attractions 的导入及独立列表渲染；保留最终答复、行程表、折叠查询依据与后端景点数据。未修改 Agent、提示词或供应商。

验收环境：http://127.0.0.1:8023/，真实 DeepSeek、独立 Mock v2/standard/version 1、隔离 MySQL smartflight_loop_test_20261208。构建产物更新到 deployment/test-data/mock-v2-20261208/frontend，无后端重启。

可重复场景：

1. 打开已有北京/张家口会话 1c4d65b0-adc9-44fc-9552-a1ccffc3f1f6。修改前目标标题 3 处、最终答复 4 份；更新后刷新，目标标题 0 处，4 份最终答复文本逐字相等。通过。
2. 新会话输入“只查北京景点，安排一个轻松的一日游，不需要机票和酒店。”。会话 2ffa96ae-3677-44b5-a5d6-93fc479de277。真实模型调用 directory、nearby，返回最终答复和行程表；目标标题 0 处。刷新后最终答复文本逐字相等，目标标题仍为 0。通过。
3. 只读核对本轮 MySQL：任务 completed，最终行程落库，原始景点数据仍存在。前端 npm run build（TypeScript + Vite）通过；git diff --check 通过。

本次验收针对展示移除及数据恢复，不代表模型生成的路线、距离、时间等所有旅游内容均通过业务验收。未重跑 64 条全量测试，未提交 Git。
