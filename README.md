# 知乎黑客松 S3 · 决策工作台

给面临选择的人看知乎上的不同理由，切换自己的条件，再整理出自己的判断。**赛前私有原型先演示租房。** 第二案例是首份工作看薪资还是平台，购物案例是护肤零基础如何选第一套用品。

## 手机上开始工作

1. 登录与电脑同账号、同工作区的 ChatGPT 手机 App，进入 Codex，选择 **Cloud**。
2. 环境可用后，选 `zhihu-hackathon-s3`。如果只看到 Default environment，可以在其中让 Codex 检出私有仓库 [YE-coding/zhihu-hackathon-s3](https://github.com/YE-coding/zhihu-hackathon-s3)。
3. 新任务先读 `AGENTS.md`、本文件和 `STATE.md`，再核对 `origin/main`。已有任务有未提交修改时先保留，不覆盖队友的工作。
4. 请 Codex 构建并启动 3000 端口的 HTTP 预览。在手机上打开 **HTTP Previews** 里的私有链接。已开始的任务可继续使用，队友的改动以 GitHub 分支和 PR 为准。
5. 看完改动后，让 Codex 推送工作分支或开 PR。赛前用 `mobile-smoke` 做一次可丢弃的验证分支。正式开发改动先合入 `main`。

可直接发给手机 Codex 的开工指令：

> 在云端检出 YE-coding/zhihu-hackathon-s3，先读 AGENTS.md、README.md、STATE.md，再报告当前分支和提交。用 Node 24 执行 npm ci、npm run build，启动 3000 端口的私有 HTTP 预览，把可从手机打开的链接发给我。

发布新云端环境需要在桌面端或网页端进行。手机使用已发布或默认环境，电脑可以关机。[Codex 云端环境文档](https://learn.chatgpt.com/docs/environments/cloud-environments)

## 构建与操作

使用 Node.js 24 和 npm。安装从锁文件恢复依赖。

```sh
npm ci
npm run build
npm run preview -- --host 0.0.0.0
```

本地使用 `npm run dev`。云端给 3000 添加 HTTP Preview，确认服务绑定 `0.0.0.0`。预览要求同账号登录。评委使用独立公网部署。

打开网页，默认显示租房。每周到岗五天时短通勤理由排在前面，两天时居住体验理由排在前面。两条都可见并保留各自的知乎原文定位。其他题显示来源和整理中状态。当前排序是人工标注的场景匹配，用于说明原型交互。

`claims.json` 是网页的数据入口，`questions[].source_urls` 保存题目来源，`claims[].question_id` 指向题目。论点的 `condition` 保留证据中的前提，`scenario_ids` 表示我们为原型标注的匹配关系。

## 三人分工与比赛节奏

| 负责人 | 比赛时负责 |
| --- | --- |
| 队长 | 产品范围、资料和论点核对、手机验收、产品说明计划书、提报 |
| 技术队友 | 知乎检索、AI 结构化提取、原文溯源、接口出错提示 |
| 前端队友 | 场景交互、检查手机布局、Cloudflare Pages 部署。队长手机遇到故障时协助提交 |

- 赛前完成一次手机演练。电脑关机，用参赛时会用的账号和移动网络开一个新云任务，检查代码、构建、切场景、打开来源并推分支或开 PR。
- 正式开工后先跑通「真实知乎材料 → 提取论点 → 观点地图 → 切条件 → 回原文」。接着做可编辑的私密观点草稿、用户主动分享和作品内真实点赞。记录失败案例和数据来源。
- 12 月 6 日晚确认公网 Demo 和产品说明。官方提交窗口为 **2026 年 12 月 5 日 10:00 至 12 月 7 日 10:00（北京时间）**。
- 产品说明计划书写清目标用户、问题、核心流程、用到的知乎能力、技术实现、验证结果和当前边界。记录创作过程和原文出处。[知乎黑客松 S3 官网](https://hackathon-s3.event.zhihu.com/)

## 知乎接口接入

- [官方下载入口](https://developer-cdn.zhihu.com/zhihu-cli/releases/stable/skill/zhihu-cli-skill.zip)。本地核对的 Skill 版本为 0.7.5，接口说明在包内 `zhihu/references/http-api.md`。
- `GET /api/v1/content/question_answers` 用 `QuestionUrl` 获取同题回答的 `Summary` 和 `Url`。需要官方知乎问题 URL。租房样本目前用的是答主页面，应先通过站内搜索确认问题链接，再调用该接口。
- `GET /api/v1/content/zhihu_search` 用 `Query` 搜索，取 `Data.Items` 中的 `ContentText`、`ContentID` 和 `Url`。服务主机为 `developer.zhihu.com`，请求附 Bearer Access Secret 和秒级 `X-Request-Timestamp`。这两个接口返回摘要。只有原文支持的条件才写到论点里。
- `ZHIHU_ACCESS_SECRET` 在个人云端凭证或服务端托管设置中填写。云端联调时只授予所需的 HTTPS 目的地。样稿无需凭证。公众号式发布、知乎 OAuth 和知乎用户统计不属于当前原型。

## 赛前公网演练

Cloudflare Pages 生产分支选 `release`。构建用 Node 24、`npm run build`，输出目录 `dist`，将 **Preview branch deployments** 设为 **None**。赛前的 `release` 分支仅含占位页和构建所需文件。确认赛事允许后，将通过验收的正式版本合入或推进到 `release`，在 Cloudflare 查看对应提交、部署结果和公网链接。用手机蜂窝网络及未登录会话检查公网版。私有 Codex 预览继续用于开发。[Cloudflare Pages 分支设置](https://developers.cloudflare.com/pages/configuration/branch-build-controls/)

当前验收状态见 [STATE.md](STATE.md)。
