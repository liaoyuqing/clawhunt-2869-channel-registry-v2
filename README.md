# 会员空间平台 · 渠道方登记、资质审核与合作协议管理（S6-REF-002）

FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16 实现的渠道方全生命周期接口，覆盖自助申请、
资质审核、状态机（暂停 / 恢复 / 终止）、合作协议有效期、协议到期提醒与到期自动暂停，
以及供报备接口调用的 `can_submit_report`。所有测试数据均为虚构。

## 1. 能力范围

| 能力 | 位置 |
| --- | --- |
| 渠道方自助申请（USCC 18 位与校验位） | `POST /api/ref/channels/apply` 与 `app/api/ref_channels.py` |
| 管理端筛选列表 | `GET /api/admin/ref/channels` |
| 资质审核（approve / reject） | `POST /api/admin/ref/channels/{id}/review` |
| 暂停 / 恢复 / 终止 | `POST .../suspend`、`/resume`、`/terminate` |
| 资质文件上传（魔数 + 大小上限，只落 key/sha256） | `POST /api/ref/channels/{id}/license-file`、`app/services/uploads.py` |
| 合作协议上传与有效期 | `PUT /api/admin/ref/channels/{id}/agreement` |
| USCC 校验（GB 32100-2016） | `app/uscc.py`、`scripts/verify_uscc_offline.py` |
| 签名鉴权、服务端角色查表、nonce 幂等重放 | `app/security.py`、`ref_actor`、`ref_actor_nonce` |
| 状态机与审计日志 | `app/services/channels.py`、`app/services/audit.py` |
| 到期提醒 + 到期当天自动暂停 | `app/services/expiry.py`、`app/tasks/expiry_worker.py` |
| 报备准入判断 | `app/services/reports.py` 的 `can_submit_report` |

## 2. 目录结构

```
app/api/ref_channels.py       自助申请、报备准入查询
app/api/admin_channels.py     管理端列表、审核、状态变更、协议
app/services/channels.py      状态机、申请、审核、协议
app/services/owners.py        owner_staff_id 同组织/在职校验
app/services/state.py         状态机/到期/RBAC 的等价内核
app/services/expiry.py        协议到期扫描（提醒 + 条件更新暂停）
app/services/nonce.py         过期 nonce 清理
app/services/reports.py       can_submit_report
app/services/uploads.py       资质文件上传：魔数判定、10 MiB 上限、只存 key 与 sha256
app/services/audit.py         审计日志写入
app/models.py                 9 张表（含 ref_actor、ref_actor_key、ref_actor_nonce）
app/schemas.py                Pydantic 入参/出参（类型与长度约束）
app/security.py               HMAC 签名、密钥表查表、服务端角色、重放防护
app/tasks/expiry_worker.py    到期扫描调度入口
app/tasks/nonce_cleanup.py    nonce 清理任务入口
migrations/versions/0001_channel_registry.py
migrations/versions/0002_actor_account.py
migrations/versions/0003_actor_nonce.py
migrations/versions/0004_actor_key.py
migrations/versions/0005_agreement_version.py
migrations/versions/0006_audit_request_id.py
migrations/versions/0007_nonce_idempotency.py
migrations/versions/0008_upload_nonce_unique.py
migrations/versions/0009_uscc_charset_check.py
migrations/versions/0010_reminders_partial_uscc.py
tests/                        151 条用例（USCC 生成/边界/归一化/唯一、状态机、到期与 30 天提醒、RBAC、列表、上传、签名与密钥生命周期）
tests/fixtures/uscc_cases.py  冻结的 USCC 用例与公开样例
scripts/verify_uscc_min.py     30 行自包含校验器（3 正 3 反，仅标准库）
scripts/verify_uscc_standalone.py  34 行零依赖校验（交叉核对权重）
scripts/core_kernel.py         状态机/到期/RBAC 自包含内核（4 行输出）
scripts/verify_uscc_offline.py 纯标准库离线校验器（6 码 + 930 变异 + 4 公开）
scripts/gen_uscc_cases.py     用种子 20260909 现场生成 3 正 3 反并打印
scripts/ac1_http_cases.py     把生成夹具逐个 POST，落 HTTP 状态码证据
scripts/http_smoke.py         运行中实例的冒烟校验（带签名头）
scripts/sign_request.py       打印一次请求的签名头与 curl 示例
scripts/seed_actors.py        从 APP_ACTOR_KEYS 写入主体与初始密钥
scripts/rotate_actor_key.py   生成新密钥并把旧密钥置 retired
scripts/purge_nonces.py       清理超过 2×300 秒的 nonce
docs/env.md                   版本矩阵与两种运行路径
docs/s2-iam-contract.md       S2-IAM 对接契约（密钥表、下发、轮换、泄露处置）
evidence/                     实测日志与机器可读 AC 结果
```

## 3. 依赖与环境

Python 3.11+。生产与验收环境一律 PostgreSQL 16（实测 16.2）；SQLite 仅用于无数据库的离线单测，两者跑同一套 ORM 与迁移 0001–0010，不需要 Docker、Redis。
`requirements.txt` 是运行时依赖，`requirements-dev.txt` 追加测试依赖，`requirements.lock.txt` 是 30 个包的完整锁定（`pip install -r requirements.lock.txt`）；版本矩阵见 `docs/env.md`；
可选的 `docker-compose.yml` 只用于本地起 PostgreSQL 16。

配置只从环境变量读取（不含默认密钥）：

| 变量 | 说明 |
| --- | --- |
| `DATABASE_URL` | 服务连接串；缺省为 PostgreSQL 16 占位串，不含口令，启动前必须覆盖 |
| `TEST_DATABASE_URL` | PostgreSQL 测试连接串；设置后要求该 schema 已由迁移建表 |
| `TEST_SQLITE_URL` | 仅离线单测：显式 SQLite URL；未设置时裸跑 pytest 自动用内存库 |
| `REF_ORG_ID` / `REF_SITE_ID` | 缺省组织与站点 UUID |
| `APP_ACTOR_KEYS` | 种子脚本读取的 JSON：actor_id 到密钥（或 {role, secret}）；缺失即拒绝写入 |
| `APP_BASE`、`SMOKE_ACTOR_ID`、`SMOKE_ACTOR_KEY_ID`、`SMOKE_ACTOR_SECRET` | 冒烟脚本使用的服务根地址与签名主体 |

安装与启动：

```
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt
set DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:PORT/DBNAME
python -m alembic upgrade head
python -m uvicorn app.main:app --host BIND --port PORT
```

迁移链为 0001 -> 0010；预期输出 `Running upgrade 0009_uscc_charset_check -> 0010_reminders_partial_uscc`，
服务打印 `Application startup complete.`，健康检查返回 status 为 ok 的 JSON。

## 4. 离线验证 USCC 校验器

`scripts/verify_uscc_offline.py` 只依赖 Python 标准库：不连数据库、不导入 fastapi/alembic、不读环境变量。

```
python scripts/verify_uscc_min.py
python scripts/verify_uscc_offline.py
```

最小版检查 6 个冻结用例（3 正 3 反），打印 `RESULT: PASS cases=6 positive=3 negative=3`。
完整版再检查 4 个公开样例，以及 31 个有效码 × 30 个错误末位（930 组），以
`RESULT: PASS cases=6 positive=3 negative=3 mutations=930 public=4` 结束，退出码 0。
真实输出见 `evidence/uscc-min.log` 与 `evidence/uscc-offline.log`。

## 5. 测试

测试三种跑法（均 EXIT=0，151 条）：

```
python -m pytest tests -q
set TEST_SQLITE_URL=sqlite+pysqlite:///./t.db
python -m pytest tests -q
```

裸跑不设任何数据库变量时，`tests/conftest.py` 自动使用 SQLite 内存库并打印一行说明；这只影响测试，应用运行期 `DATABASE_URL` 缺省仍是 PostgreSQL 16 占位串。

PostgreSQL 16（迁移建表后跑同一套用例）：

```
set DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:PORT/DBNAME
python -m alembic upgrade head
set TEST_DATABASE_URL=%DATABASE_URL%
python -m pytest tests -q
```

AC1 的 6 个码由 `tests/fixtures/uscc_cases.py` 在导入时调用 `generate_cases(seed=20260909)` 生成（模块常量），
`tests/test_apply.py` 直接读取，不依赖随机脚本执行。3 个正例由种子 20260909 生成，前 8 位固定为 91 + 真实行政区划码（330100 杭州 / 440300 深圳 / 350100 福州），后 9 位随机，第 18 位按国标现算；
3 个反例分别由同序号正例派生并记录 `derived_from` / `mutation_rule`（均为 `check_digit`：保留前 17 位，把第 18 位在字符集内后移一位）；字符集外 Z、17 位截断是单独的边界用例（均 422）；小写与首尾空格在入口归一化后接受（201，落库大写），不属于 AC1 反例，
生成脚本只用于说明夹具来源并复现。
`pytest.ini` 已关闭缓存目录，仓库不留 `__pycache__` 与 `.pytest_cache`。

## 6. 接口与状态机

| 方法 | 路径 | 角色 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/ref/channels/apply` | 任意已签名主体 | 申请；入口 strip+upper 后校验，USCC 校验位错误返回 422 带 index；owner_staff_id 必须同组织在职，否则 422 OWNER_STAFF_NOT_IN_ORG |
| POST | `/api/ref/channels/{id}/license-file` | 任意已签名主体 | 资质文件上传：按魔数白名单只接受 PDF（%PDF-）、PNG、JPEG 与 ZIP（PK\x03\x04），>10 MiB 返回 413 PAYLOAD_TOO_LARGE，其余类型 415；storage_key 固定 `org_id/32hex.ext`，正则与 base 内 resolve 双重校验，越界 400 STORAGE_KEY_UNSAFE；只落生成的 key、sha256 与字节数 |
| GET | `/api/admin/ref/channels` | 任意已签名主体 | 按 status / partner_type / owner_staff_id / 协议到期区间筛选 |
| POST | `/api/admin/ref/channels/{id}/review` | channel_manager | approve 转 active，reject 转 rejected，写资质审核记录；非 channel_manager 403 FORBIDDEN_ROLE |
| POST | `/api/admin/ref/channels/{id}/suspend` | channel_manager | active 转 suspended，必填原因 |
| POST | `/api/admin/ref/channels/{id}/resume` | channel_manager | suspended 转 active，必填原因 |
| POST | `/api/admin/ref/channels/{id}/terminate` | channel_manager | active 或 suspended 转 terminated，含 `settle_after_termination` |
| PUT | `/api/admin/ref/channels/{id}/agreement` | channel_manager | multipart 上传协议 PDF（`effective_from`、`effective_to`），区间必须严格递增否则 422 AGREEMENT_RANGE_INVALID；仅 active/suspended 可签，terminated 410；单渠道单条，version 递增并写审计 agreement_updated |
| GET | `/api/ref/channels/{id}/report-eligibility` | 任意已签名主体 | 返回 `can_submit_report` 结果 |
| POST | `/api/ref/channels/{id}/reports` | 任意已签名主体 | 报备准入：仅 active 返回 201 accepted=true；其余状态按下表显式拒绝，未知状态 500 |

状态迁移（其余组合一律 409，code 为 invalid_transition；terminated 例外，见下）：

```
pending_review --approve--> active        pending_review --reject--> rejected
active --suspend--> suspended             suspended --resume--> active
active 或 suspended --terminate--> terminated（终态，后续任何迁移 410 CHANNEL_TERMINATED）
```

报备准入是显式表 `SUBMIT_GATES`（`app/services/channels.py`），未命中即 500，不默认放行：

| 状态 | 结果 | HTTP | code | 附加字段 |
| --- | --- | --- | --- | --- |
| active | 允许 | 201 | - | accepted=true |
| pending_review / rejected | 拒绝 | 409 | CHANNEL_NOT_YET_ACTIVE | - |
| suspended | 拒绝 | 409 | CHANNEL_SUSPENDED | resume_requires=review |
| terminated | 拒绝 | 410 | CHANNEL_TERMINATED | - |
| 其他/未知 | 拒绝 | 500 | CHANNEL_STATUS_UNKNOWN | - |

## 7. USCC 校验

`app/uscc.py` 按 GB 32100-2016 第 5.2 条命名常量：`USCC_WEIGHTS` 是 17 个权重
`1,3,9,27,19,26,16,17,20,29,25,13,8,24,10,30,28`，`CHARSET` 是 31 个校验字符
`0123456789ABCDEFGHJKLMNPQRTUWXY`（不含 I、O、S、V、Z）；`USCC_CHECK_CHARS` 是它的兼容别名，`assert len(CHARSET) == 31` 在导入时执行。权重只作用于 18 位代码的前 17 位，
第 18 位是校验码本身、不参与加权，因此权重表长度是 17 而不是 18。
校验在入口 `POST /api/ref/channels/apply` 执行：先 strip 首尾空白并转大写，再校验；归一后长度≠18 或含字符集外字符（含内部空格、连字符、全角）返回 422
`{"code":"USCC_FORMAT_INVALID","index":n}`（n 为第一个非法位）；校验位不符返回 422
`{"code":"USCC_CHECK_DIGIT_INVALID","index":17}`；通过后按大写规范形入库，同一主体的不同大小写写法落到同一行。

公开样例对拍（期望值来自公开登记/标准示例，不是本仓库计算的结果）：

| 样例 | 期望校验位 |
| --- | --- |
| 91350100M000100Y43 | 3 |
| 91330100799655058B | B |
| 91440300708461136T | T |
| 914403001922038216 | 6 |

`tests/test_uscc_public.py` 断言每个样例 computed == expected 且 `validate_uscc` 通过；
另取 31 个通过校验的码，逐个把第 18 位改写成其余 30 个合法字符，断言全部被拒（930 组）；并断言 `CHARSET` 恰为上述 31 个字符（difflib 无差异），对 31 个字符逐一构造合法码，含 G 的码正常受理。

`scripts/gen_uscc_cases.py` 用同一算法与种子现场生成并逐行打印六个码的期望与实际校验结果（六行全部符合预期时 EXIT=0），不 import 仓库任何模块；`scripts/verify_uscc_standalone.py` 是同算法零依赖精简版，不 clone 也能运行并打印六行布尔值：

```
python scripts/gen_uscc_cases.py
python scripts/ac1_http_cases.py
python scripts/core_kernel.py
```

## 8. 到期提醒与自动暂停

`app/services/expiry.py` 的 `scan_agreement_expiry(session, today=None)` 同一入口先跑
`run_reminders(session, today)`，再跑到期挂起。`run_reminders` 自己 `session.commit()`，
提醒不依赖调用方事务；同一 (channel_id, kind, due_date) 已存在时跳过，重跑仍只有一条：

- 只在 `valid_to == today + 30`（恰好 30 天前）且状态 active、未软删时，为已通过同组织/在职校验的
  owner_staff_id 生成一条 `channel_reminders` 记录（渠道、类型、到期日三者唯一，重跑不重复，漏跑不补发）；
- 协议到期当天（valid_to 等于 today）且渠道方为 active 时置为 suspended，并写审计日志；
- 状态写为条件更新：`WHERE id=? AND status='active' AND deleted_at IS NULL`，协议行同时以
  `WHERE version=:expected` 递增版本；两处 rowcount 都必须为 1，任一为 0 就回滚 savepoint，
  记 skipped 并继续，不会重复迁移或重复审计。

调度入口（每日一次即可，cron 示例）：

```
python -m app.tasks.expiry_worker --once
0 1 * * *  cd PROJECT_DIR && python -m app.tasks.expiry_worker --once
```

常驻模式不带 --once 时按 --interval（秒）轮询。测试直接调用扫描函数并断言状态迁移，不依赖真实时钟。

## 9. 鉴权与 S2-IAM

`ref_actor` 是 S2-IAM 的桩，`current_actor()` 的返回结构即生产契约，替换实现不改路由；
密钥、轮换与失败语义见 `docs/s2-iam-contract.md`。要点：

- 所有状态变更端点统一经 `current_actor` 依赖进入 `verify_actor_signature(request)`；请求带 `X-Actor-Id`、`X-Actor-Key-Id`、`X-Actor-Timestamp`、`X-Actor-Nonce`、`X-Actor-Signature`；
  签名覆盖 `METHOD\nPATH\nCANONICAL_QUERY\nSHA256(body)\nTIMESTAMP\nNONCE`，主体由 key 归属绑定；其中 query
  按参数名排序后重新拼接，改值、增删参数都会导致 401 `SIGNATURE_MISMATCH`；密钥按 key_id 从
  `ref_actor_key` 查，时间戳允许 ±300 秒。缺头、未知主体/密钥、签名不符、时间戳超窗返回 401；
  密钥已轮换返回 401 `KEY_RETIRED`；没有默认密钥兜底，种子只从 `APP_ACTOR_KEYS` 环境变量读。
- 角色只从 `ref_actor.role` 读取；`X-Actor-Role` 仅用于发现伪造，带了不一致才返回 403。
  不带该头时 channel_manager 仍可审核，staff 仍然 403。
- 审计记录 `ref_channel_audit_log` 含 actor_id、actor_role、action、from_status、to_status、reason、
  request_id 与 occurred_at；request_id 来自网关透传的 `X-Request-Id`（缺省为空）。
- nonce 幂等：`ref_actor_nonce` 上 UNIQUE(actor_id, nonce)，插入用 `ON CONFLICT (actor_id, nonce) DO NOTHING`；同一 actor + nonce + body_sha256 重试且首次为 2xx 时返回首次响应（带 `X-Idempotent-Replay: true`），同一 nonce 换 body 返回 409 `REPLAYED_SIGNATURE`；首次 4xx/5xx 不缓存，重试返回 409 并在 `replayed_status` 给出原状态；
  `python scripts/purge_nonces.py` 删除超过 2×300 秒的 nonce，返回删除条数，建议 cron 每 10 分钟一次。
- 轮换：`python scripts/rotate_actor_key.py --actor X` 生成新 key 并把旧 key 置 retired；
  手工构造请求用 `python scripts/sign_request.py`（密钥走 APP_ACTOR_SECRET）。
- 密钥只存服务端 `ref_actor_key.secret`，任何接口、日志、审计与错误消息都不回显；测试钥匙由
  `secrets.token_hex` 现场生成。请求日志先经 `app/redaction.py` 的 `redact_headers()`，
  只记录 method/path/status 与 actor_id/key_id，Authorization 和签名类头一律 `[REDACTED]`；
  签名比较使用 `hmac.compare_digest`，避免时序侧信道。
- 协议记录带 `version`：上传或修改协议时递增；终止请求可带 `agreement_version`，与库中不一致
  返回 409 `STALE_VERSION`，并发两次终止只有第一次生效。
- 报备模块调用 `can_submit_report(session, channel_id)`（布尔视图）或 `report_gate`（带状态码与
  reason_code 的完整视图）；只有 active 为 True，suspended 409、terminated 410、未知 500。
- 附件只存对象存储 key 与 SHA-256（license_file_key、license_sha256、file_key），本模块不落二进制；上传前按魔数白名单判定 PDF/PNG/JPEG/ZIP 并限制 10 MiB，storage_key 只允许 `org_id/32hex.ext` 且必须落在上传根目录内。

## 10. 数据约定

业务表均含 id（UUID）、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）；
本期没有金额列；配置与密钥只从环境变量读取；不引入任何向境外发送数据的第三方 SDK。

## 11. 实测

evidence 目录下为真实运行日志：

- pytest-sqlite.log：161 passed（SQLite 内存库）
- pytest-pg16.log：161 passed（PostgreSQL 16.2）
- scope-agreement.log：12 passed（协议 multipart 上传、manager 403、terminated 410、区间 422）
- uscc-min.log：最小复现 RESULT: PASS cases=6 positive=3 negative=3
- uscc-offline.log：离线校验器 RESULT: PASS cases=6 positive=3 negative=3 mutations=930 public=4
- ac1-apply.log：生成夹具 3×201 + 3×422（含 derived_from/rule），公开样例另 4×201
- core-kernel.log：状态机/到期/RBAC 内核 3 正 1 反输出
- uscc-cases.log、uscc-cases.json：种子、生成总数、6 个码与 200 样本分布
- alembic-sqlite.log：迁移 0001、0002、0003、0004、0005、0006、0007、0008
- pg16-tables.log：PostgreSQL 上的表、列、索引与约束
- http-smoke.log：运行中实例的健康检查、201 与 422
- ac-states.log：逐条 AC 的期望值与实测值（制表符分隔）
