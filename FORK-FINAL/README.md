# 岔口 FORK-FINAL｜全新 91 节点决策核心工程

本项目是根据 `FORK_REBUILD_REQUIREMENTS_V4.md` 从零重建的独立耳机消费决策系统，彻底移除旧版四道固定问题、固定 2000 元阈值与本地伪推荐逻辑。

## 目录结构

- `backend/`：Python 零外部依赖 HTTP 服务与决策核心
  - `catalog.py`：79 款真实商品、资料来源、14 条知识卡及保守区间效用适配器
  - `ranking.py`：全市场池硬筛选（`eligible` / `pending` / `excluded`）、回合局部排序（`current_turn_rank`）、阶段累计排序（`stage_rank`）
  - `decision_ops.py`：实质冲突检测（08.01）、中性两两偏好比较（09.01）、最终结算（10.01）
  - `engine.py`：完整 91 节点问题图状态机（含 guard、skip_routes、已知事实复用、历史回放 `step_back`、幂等与 revision 校验、G3 保守值信息跳题开关）
  - `server.py`：同源静态与 `/api/*` 会话服务
- `frontend/`：Vite + 原生 JS 决策控制器
  - `src/services/api.js`：纯后端驱动客户端，无本地推荐兜底
  - `src/main.js`：选款、单品与多品判断、会话记录、卡片重排与结论
  - `src/structure-stage.js`、`src/earbud-model.js`：七种 Three.js 形态、拆解进度和部件聚焦
  - `src/workbench.css`：单品与多品工作台及移动端布局
- `data/`：91 节点 `questions.json`、`normalized_products.json`、`evidence.json`、`knowledge.json`、`module_templates.json`
- `assets/`：真实商品图片与 Material 拆解图
- `tests/`：G1/G3 后端测试、G2/G4 HTTP 集成测试及 5 条完整场景轨迹生成脚本
- `docs/`：`trace_verification_report.json`（G1 未优化与 G3 优化轨迹对比）

## 选款与记录

- 首页可直接进入型号搜索，也可体验索尼 WF-1000XM5 与声阔 AeroClip 的实际对比。简称结果需点击确认。首页的七类结构图来自静态拆解素材，图片读完后可以打开原图。

- 首页「首次选购」与已选型号都进入短流程。答场景、预算、佩戴、首要需求及所需追问后可查看结论。比较仅包含用户已选的 1–3 款。访问 `?flow=classic` 可使用原 91 节点流程，现有会话沿用创建时的流程。
- 硬预算采用 7 天内有来源、同市场同版本、可购并无需优惠条件的人民币报价。多个金额会并列展示，并注明来源、口径和条件。过期、促销和参考价继续可查。短流程结论附原始出处，并说明规格、实测条件与试戴提示。`data/decision_review.json` 记录六款渠道核查、31 条 V1.0 型号匹配补充资料及首批型号级拆解标注。`data/catalog_additions.json` 收录十款新增型号及其资料。
- 多品默认左侧展示前三张候选牌，右侧展示 3D。点「查看更多排名」可展开纵向榜，一次显示五行，滚轮或上滑可继续查看本轮候选。窄屏将牌组和拆解上下排列。
- 逐题回答后，3D 随当前排名首位更新。无候选时可切换七类结构示例。LinkBuds Open 等特殊形态展示真实产品外观。Three.js 模型表现通用形态，型号参数和报价从公开资料查看。
- 记录可从右上角打开。同一标签页刷新可恢复当前判断，后端重启后需开启新会话。备注保留在会话中，不参与排序或普通答题回退。

## 运行方式

### 一键启动（Windows）
双击 `启动岔口.cmd`，或命令行运行：
```bash
cd FORK-FINAL
python3 backend/server.py
```
访问：`http://127.0.0.1:8787`

修改前端源码后，在 `frontend/` 运行 `npm ci` 和 `npm run build`，再从同一地址访问新构建。

### 开发模式（前端 Vite 热更新 + 后端代理）
终端 1：
```bash
cd FORK-FINAL
python3 backend/server.py
```
终端 2：
```bash
cd FORK-FINAL/frontend
npm ci
npm run dev
```
访问：`http://127.0.0.1:5173`

## 环境要求
- Python 3.10+（已验证 Python 3.12.12）
- Node.js 20+ / 24+（已验证 Node v24.13.1）

## Vercel 托管部署

导入私有 Git 仓库，在 Vercel 将 Root Directory 设为 `FORK-FINAL`。`vercel.json` 构建 `frontend/dist`、发布图片和拆解素材，并把 `/api/*` 路由到 Python 函数。

为 Preview 和 Production 连接托管 Upstash Redis。函数读取 `UPSTASH_REDIS_REST_URL` 与 `UPSTASH_REDIS_REST_TOKEN`，也兼容集成注入的 `KV_REST_API_URL` 与 `KV_REST_API_TOKEN`。会话自上次写入保留 24 小时，修改时检查并发版本。将 `ZHIHU_ACCESS_SECRET` 作为可选的服务端变量配置，可调用知乎站内搜索。

先用 Preview 链接实测选款、连续答题、刷新恢复、回退、素材和知乎原文链接，再绑定项目的正式子域名。

## 知乎知识卡

答题工作台按已确认的答案显示相应「知乎怎么说」入口；折叠状态下不发起搜索，展开后才请求后端。当前触发点：

- `04.02` 持续噪声答「是」：通勤轰鸣与 ANC 峰值/频段边界；`04.03` 谈话干扰答「是」：人声场景与被动隔音。
- `02.04` 经常在多台设备切换答「是」：多点连接不等于同时播放，也不保证自动切换；`02.05` 希望无需手动重新配对答「是」：区分手动连接、多点连接和生态自动切换。
- `03.03` 回答是否接受耳塞后：入耳、半入耳与开放形态取舍；`03.04` 入耳不适答「是」：可能影响佩戴的条件。
- `03.09` 常戴眼镜答「是」：镜腿干涉；`03.10` 介意耳夹答「是」：夹持感因人而异；`06.01` 连续使用超过两小时答「是」：长戴条件参考。

降噪及蓝牙接口结果是知乎接口摘要。佩戴体验为个人自述，若来源有导购或疑似推广特征，会在卡片中注明，仅作条件参考，不代表普遍结果。多设备卡不承诺具体型号或跨系统组合的自动切换能力。摘要级材料、观点口径分歧、推广关系与原文待核事项会显示在资料边界中；不将其写成统一参数、医学判断或产品排名。

实时搜索需要在启动 Python 后端的进程环境中设置 `ZHIHU_ACCESS_SECRET`。未配置或搜索暂不可用时，卡片显示带原文链接的留档内容，并标记来源状态。展开入口才会请求相应主题；实时结果仅展示知乎返回的摘要。[知乎搜索 API](https://developer.zhihu.com/docs?key=zhihu_search)

## 运行测试
```bash
python3 -X utf8 FORK-FINAL/tests/test_backend_g1_g3.py
python3 -X utf8 FORK-FINAL/tests/test_http_g2_g4.py
python3 -X utf8 FORK-FINAL/tests/generate_trace_report.py
```
