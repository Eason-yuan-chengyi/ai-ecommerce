# 星选优品 StarMall — Java 电商平台 × Python ReAct 智能导购系统

一套面向生产体验的全栈电商与 AI Agent 融合项目：**Java (Spring Boot + MyBatis)** 负责完整电商核心业务与高可靠 API 网关，**Python (FastAPI + DeepSeek)** 实现基于 **ReAct 推理架构**、**长短期记忆融合**与**多模态工具链**的实时流式智能导购客服。

---

## 核心架构

```text
浏览器前端 (Thymeleaf + 现代丝滑主题 + SSE 流式悬浮客服)
        │  HTTP / SSE (text/event-stream) / Multipart
        ▼
Java Spring Boot 后端 (localhost:28089)
   ├── 电商核心业务：商品/分类/搜索/购物车/订单结算/后台管理
   ├── /api/agent/**           ── 统一客服网关（注入登录态 userId、零缓冲 SSE 透传、7天历史恢复）
   └── /api/internal/agent/**  ── 供 Agent 工具回调的内部业务接口（商品检索/详情/热销/订单追踪/加购）
        │
        ▼
Python ReAct AI Agent 服务 (localhost:8001, ai-agent/)
   ├── ReAct 流式主循环 (react_engine.py)：自主决策工具调用 → 执行并回填 Observation → 逐字流式输出
   ├── 8 大业务与联网工具 (tools.py)：站内商品搜索、详情与库存查询、热销池、历史订单、物流追踪、加购、时间、DeepSeek 联网搜索
   ├── 多模态工具链 (deepseek_tools.py)：DeepSeek OCR 图片识别 / ASR 语音转写 / TTS 语音播报
   └── 长短期记忆引擎 (memory.py, SQLite)：
         ├── 短期记忆：登录态会话留存 7 天，大模型上下文严格保留最近 5 轮
         └── 长期记忆：满 5 轮自动将早期对话 + 历史真实订单异步融合进永久保存的结构化【用户画像】
```

---

## 项目亮点

### 1. 电商业务与工程优化（Java）
- **完整 B2C 闭环**：涵盖首页门户、6 大核心品类 × 15 个真实三级类目（562 款在售商品，0 空页）、商品搜索与排序、购物车、订单结算与支付、个人中心及完整后台管理系统。
- **开箱即用的双数据源设计**：默认内置 H2（MySQL 兼容模式）实现零配置一键启动，同时保留 `application-mysql.properties` 支持无缝切换至 MySQL 8。
- **核心 SQL 缺陷修复**：修复原版开源商城在库存为 0 时取消订单无法恢复库存的 Bug、修复后台商品名模糊搜索单引号转义失效 Bug、将 MySQL 专属 `FIELD()` 排序重构为标准 ANSI SQL `CASE WHEN`。
- **零缓冲 SSE 流式网关**：通过 `StreamingResponseBody` + `HttpURLConnection` 将 Python Agent 生成的 token 实时 flush 到前端。

### 2. ReAct 智能导购 Agent（Python）
- **自主 ReAct 推理循环**：支持最多 5 步自主推理与多工具链式调用，并支持流式拼接 `tool_calls` 与最终答复逐字输出。
- **所推即所买**：Agent 推荐的商品全部来自 Java 后端实时检索，前端自动渲染带图、售价和直达链接的商品购买卡片。
- **长短期记忆 + 订单融合画像**：严格控制上下文窗口为最近 5 轮（降低 Token 成本与上下文噪音），定期异步将早期对话与用户真实历史订单融合进永久保存的结构化用户画像，实现“越聊越懂你”的个性化导购。
- **多模态交互**：支持上传图片 OCR 识别（商品/订单截图）、浏览器 16-bit PCM WAV 录音 ASR 转写、以及随时可启停的 TTS 语音播报。

---

## 目录结构

```text
.
├── newbee-mall-master/         # Java Spring Boot 电商后端与前端模板
│   ├── src/main/java/.../controller/agent/   # Agent 内部业务接口 & SSE 代理网关
│   ├── src/main/resources/static/mall/       # 现代主题样式与流式客服组件
│   └── src/main/resources/newbee_mall_h2.sql # 初始化建表与 562 款商品数据
├── ai-agent/                   # Python FastAPI ReAct Agent 服务
│   ├── app.py                  # FastAPI 服务入口 (8001)
│   ├── react_engine.py         # 流式 ReAct 主循环
│   ├── tools.py                # 8 大业务与联网工具注册表
│   ├── memory.py               # 7天会话持久化 + 5轮滑窗 + 长期用户画像
│   ├── deepseek_tools.py       # DeepSeek Chat / Search / OCR / ASR / TTS 封装
│   ├── .env.example            # 环境变量配置模板
│   └── requirements.txt        # Python 依赖清单
└── start-mall.bat              # Windows 一键启动双服务脚本
```

---

## 快速启动

### 1. 配置 Python Agent 环境变量
```bash
cd ai-agent
cp .env.example .env
# 在 .env 中填入你的 DEEPSEEK_API_KEY
pip install -r requirements.txt
python app.py
```

### 2. 启动 Java 电商后端
```bash
cd newbee-mall-master
mvn clean package -DskipTests
java -jar target/newbee-mall-1.0.0-SNAPSHOT.jar
```

### 3. 访问地址
- **商城前台**：`http://localhost:28089`
- **后台管理**：`http://localhost:28089/admin`（默认账号 `admin` / 密码 `123456`）
- **H2 控制台**：`http://localhost:28089/h2-console`（JDBC URL：`jdbc:h2:mem:newbee_mall`，用户 `sa`，密码空）
