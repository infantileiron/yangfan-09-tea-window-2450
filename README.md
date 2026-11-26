# 月壶试茶 · 冷萃杯评打样窗口

把下一轮盲试席位留给高把握复配和历史覆盖较弱的配方

模拟团队为 月壶试茶的 7 人杯评组维护两间试样室。当前轮次对比 YH-L03 同一茶批的投茶量、冷浸时间和入壶水温。。评审员按盲样码给出目标口感结论，记录员在揭码后与三项工艺字段合并。负责人拿散点图和各自试样笔记决定下一轮打样。

- 单看最受欢迎的一杯，容易漏掉同一片区域已有未通过的配方。
- 投茶量、分钟和温度的单位不同，直接用数值距离会让冷浸时间控制邻域。
- 偏离历史试样的配方缺少证据，往往和已有相邻杯评的配方争点同一类席位。

同一茶批的盲样编号、配方记录和揭码后的杯评结论 下一轮杯评主持人分配复配、补评和对照席位，登记员保管杯评清单

## 业务模块

| 模块 | 工作内容 | 核心实体 |
|---|---|---|
| 杯评试样册 | CSV 校验、预览实测字段、以完整数据内容的 SHA-256 去重、追溯版本和下载原始数据 | 数据版本 |
| 口感窗口试算 | 按版本与领域参数创建计算单，由独立进程计算；从排队、成功或失败状态追溯 | 计算单 |
| 复配与补评单 | 按业务字段查看度量、比较与排序，下载计算结果 | 计算单及其结果 |
| 杯评班次交接 | 对结果样本作签发或暂缓，记录理由，导出选中样本并查看审计时间线 | 交接记录 |

## 算法及口径

**标准化高斯核密度与支持度门槛**。投茶量、冷浸时长和入壶水温按较早 75% 日期的试样标准化。以相同带宽 0.48 的高斯核分别拟合全部试样 p(x) 和目标口感试样 p(x|目标)。支持度取 log p(x) 并减去最近日期全部已杯评密度的第 10 百分位。富集度为密度比 p(x|目标)/p(x)。先筛支持度，负值分去补杯评；其余富集达门槛进复配，低于门槛留对照。按日期独立保留校准数据，待打样无杯评标签且只用于预测。数据日期、样本数或特征变异不足时给出修正提示。

录入参数 **目标口感富集门槛（倍）**，默认 1.3，允许范围 1.0–2.5。富集门槛只影响历史支持充足的候选，支持不足者先补杯评。

演示集 `YH-L03_20261125_盲样支领表.csv` 由 `backend/src/business/demo.py` 用固定数据或固定随机种子生成。工作台保留每次运行使用的输入版本、参数、结果和签审人。业务判断由服务端执行，前端图表直接读取返回的数值。

## 一天的工作剧本

1. 13:00 对清 YH-L03 最近 16 天的 192 条揭码结果，选定 8 个待打样码。
2. 13:10 试样员录入 YH-P01 的 18 g/L、480 分钟和 7°C。
3. 13:20 导入 YH-L03_20261125_盲样支领表.csv，现有杯评结论只填在历史记录。
4. 13:30 使用 1.30 倍富集门槛筛选配方，留意历史支持的对数差。
5. 13:40 翻看 YH-P02 和 YH-P07，确认历史支持偏低时优先补做盲评。
6. 13:50 导出复配与补评单，将 YH-P01 和偏离口感区的 YH-P03 分到不同席位。
7. 14:00 交给下轮主持人依清单设立盲码和回收杯评表。

## 快速启动

```sh
test -f .env || cp .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

前端在 `http://127.0.0.1:18328`，API 文档在 `http://127.0.0.1:19328/docs`，数据库绑定 `127.0.0.1:17828`。重复运行种子命令保留已有账号和版本。测试验收后用 `docker compose down` 停机可保留数据卷。重置本地演示数据可用 `docker compose down -v --remove-orphans`。

| 角色 | 登录邮箱 | 权限 |
|---|---|---|
| 分析员 | analyst@demo.local | 导入数据、提交计算、查看及导出 |
| 复核员 | reviewer@demo.local | 查看及导出、选择样本、签发或暂缓 |
| 观察员 | viewer@demo.local | 查看及导出已有内容 |

三个演示角色密码均为 `Yangfan-demo-2026`。Compose 默认绑定回环地址。自备数据可关闭 `SEED_DEMO`，并为需登录的环境另配账号和密钥。

## 技术与配置

| 服务 | 技术与职责 |
|---|---|
| frontend | HTML/CSS/JS ES 模块，Nginx 静态页面与同源 API |
| backend | Python 3.11、FastAPI、SQLAlchemy、JWT |
| worker | Python 后台进程，使用 DB 的原子认领、租约与重试，输出 CSV |
| db | PostgreSQL 16，存账号、版本、计算单和审计 |
| redis | Redis 7，通知 worker 尽快拾取，任务状态由数据库持久化 |

`FRONTEND_PORT`、`BACKEND_PORT`、`DB_PORT` 管理回环端口，`JWT_SECRET` 为签名密钥，`DB_PASSWORD` 为应用数据库口令，`COMPOSE_PROJECT_NAME` 控制该栈的命名空间。

本地 Python 开发可用 `docker compose up -d db` 启动关系库，并另起一个仅绑定回环的 Redis。Compose 内的 Redis 通过容器网络连接。用 Python 3.11 安装 `backend/requirements.txt` 后，进入 backend 目录，设置 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`、`ARTIFACTS_DIR`、`SEED_DEMO`，分别运行 `uvicorn src.main:app --reload`、`python -m src.worker`。ARTIFACTS_DIR 需已存在且由两进程共享。前端可使用 Compose Nginx 镜像并重建以加载修改，或用已有 Nginx 反向代理本地 Python 端口。

`backend/src/business/` 保存本题字段、生成器和算法，`backend/src/services/` 处理资源生命周期，`backend/migrations/` 是初始关系模式，`frontend/src/` 按页面、API、会话、组件、路由及样式组织。前后端枚举分别在 `backend/src/constants/workflow.py` 和 `frontend/src/constants/enums.js`。角色用于 JWT 路由与表单权限，计算状态用于队列与结果页，签审决定用于交接页、审计和签发导出。

## 许可证

批次交付保留原作者权利。单独使用与再分发条款由项目所有者确定。
