# 接入稳定供应商 v2

SmartFlight 使用独立 travel-supplier-service 的丰富固定样本，支持显式数据集与报价版本。v1 配置默认保持兼容。

## 改动

- simulation.py：传入 dataset、quote_version，校验响应版本，将实际请求编号、数据集与版本记录到公开调用轨迹。
- search_flights.py：使用供应商独立的 arrival_date，避免跨日抵达被写成出发日。
- trip_graph.py：将既有航段的 airline_code、duration_minutes 一起交给主模型观察；没有新增自然语言处理或固定执行步骤。
- TaskReview.tsx：区分固定、自动递增、显式受控版本，显示真实数据集和版本。
- 前置提交独立保存已有的计划/完成依据关联功能，包含状态持久化、引用存在性校验和前端依据展示；不把程序校验当作独立业务验收。

## 配置

```dotenv
SMARTFLIGHT_SIMULATION=success
SMARTFLIGHT_SUPPLIER_URL=http://127.0.0.1:8022/api/v2/success
SMARTFLIGHT_SUPPLIER_REVISION=v2
SMARTFLIGHT_SUPPLIER_DATASET=standard
SMARTFLIGHT_SUPPLIER_QUOTE_VERSION=1
```

启动前准备专用测试MySQL库并配置既有SMARTFLIGHT_MYSQL_*环境变量，避免使用用户业务库。改变报价版本后仅重启相应测试进程。控制台的版本选择仅作用于控制台请求，不全局修改Agent配置。

## 验收与限制

2026-12-08使用独立8019、smartflight_mock_v2_test与供应商8022，Chrome真实操作、真实DeepSeek、HTTP、MySQL和刷新恢复共3会话4轮：

- 广州往返成都只选CA/CZ，排除MU；附加机场距离说明无工具来源，整体部分通过。
- 杭州双床双早4.8分、免费取消，480元/晚、两晚960；旁栏存在错误查航班提示。
- 上海周一室内场馆闭馆时明确无匹配、未编造行程；附加替代建议仍有样本外描述。
- 同会话重查版本2，回答/卡片变为481元/晚、两晚962，MySQL及刷新一致；旁栏比较提示和UTC标注待改。

供应商15项HTTP/MySQL检查通过；前端TypeScript/Vite构建通过。提交前运行既有test_plan_evidence.py，8项协议单元检查通过（含模拟持久化/模型反馈，不能代替真实链路）。本次未重跑64题，也未运行其他Agent比较。

婴儿、房数、钟点房等供应商字段尚未全部暴露到Agent工具入参；订单、支付、改签退订不支持。没有通过修改mock迎合错误模型回答。

完整报告：[travel-supplier-service验收说明](https://github.com/zhenyanlab/travel-supplier-service/blob/main/ACCEPTANCE-V2.md)。HTML报告随供应商仓库保存在docs/mock-v2-acceptance-20261208.html。本机网页：http://127.0.0.1:8022/assets/acceptance-v2.html。
