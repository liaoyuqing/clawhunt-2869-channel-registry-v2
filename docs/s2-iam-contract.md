# S2-IAM 对接契约（渠道方服务）

本服务不实现账号体系：主体、角色与签名密钥视为 S2-IAM 下发的只读数据。
`app/security.py` 的 `current_actor()` 返回结构即生产契约，替换实现不改路由。

## 1. 数据表

`ref_actor`：

| 列 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| actor_id | varchar(64) | 主体标识，唯一 |
| role | varchar(32) | channel_manager / staff / org_admin |
| active | boolean | 停用后一律 401 |
| org_id / site_id | uuid | 缺省组织与站点 |
| created_at / created_by / updated_at / deleted_at | 通用 | 软删除 |

`ref_actor_key`：

| 列 | 类型 | 说明 |
| --- | --- | --- |
| key_id | varchar(64) | 主键，随请求头 `X-Actor-Key-Id` 下发 |
| actor_id | varchar(64) | 归属主体 |
| secret | varchar(128) | 仅服务端读取，任何接口不回显 |
| created_at | timestamptz | 生效时间 |
| retired_at | timestamptz | 非空即已轮换，验签直接 401 `KEY_RETIRED` |

`ref_actor_nonce`：幂等记录，主键为签名值；`actor_id + nonce` 定位，`body_hash` 区分请求体；仅首次 2xx 保存 `response_status` / `response_body`，4xx/5xx 只存状态供 `replayed_status` 说明；`seen_at` 超过 2×300 秒即可清理。

## 2. 下发与轮换

1. 初始密钥由 S2-IAM 或密钥管理系统生成，写入 `ref_actor` 与 `ref_actor_key`；本仓库不保存任何密钥常量，
   种子脚本 `scripts/seed_actors.py` 只从环境变量 `APP_ACTOR_KEYS`（JSON：actor_id → secret 或 {role, secret}）读取，
   变量缺失时拒绝执行并给出说明。
2. 轮换周期建议 90 天，或按密钥管理系统策略执行；轮换用 `scripts/rotate_actor_key.py --actor X`，
   新 key 立即生效，旧 key 在同一事务内置 `retired_at`。
3. 下发走人工或密钥管理系统，不经工单、聊天、日志或代码仓库；客户端把 secret 放进自己的密钥库。
4. 泄露处置：立即执行轮换（旧 key 变 retired），检查 `ref_actor_nonce` 与审计日志确认是否有异常调用；
   若主体本身失陷，同时把 `ref_actor.active` 置 false。
5. 轮换与停用均保留数据库行，不做物理删除，便于审计追溯。

## 3. 请求签名

签名消息为六行，用换行符连接（actor_id 不进入消息，主体由 key 归属绑定）：

```
METHOD
PATH
CANONICAL_QUERY
SHA256(body) 的十六进制
TIMESTAMP（Unix 秒）
NONCE
```

CANONICAL_QUERY 由服务端从 `request.url.query` 重新解析：保留空值，按参数名排序，再按同样顺序拼接
`k=v&k=v`；空 query 为空串。签名 = HMAC-SHA256(secret, 上述消息) 的十六进制。
改 query 的值、增删参数都会使规范化串变化并返回 401 `SIGNATURE_MISMATCH`；仅顺序不同但键值相同
会得到同一规范化串，验签通过。请求头：

| 头 | 必填 | 说明 |
| --- | --- | --- |
| X-Actor-Id | 是 | 主体标识 |
| X-Actor-Key-Id | 是 | 选中的密钥 |
| X-Actor-Timestamp | 是 | 与服务端时间差不超过 300 秒 |
| X-Actor-Nonce | 是 | 每次请求唯一，进入签名 |
| X-Actor-Signature | 是 | 上式计算出的 64 位十六进制 |
| X-Actor-Role | 否 | 只用于发现伪造；与 `ref_actor.role` 不一致返回 403，授权永不以它为准 |

`scripts/sign_request.py` 用同一个 `build_signature` 生成上述头与一条 curl 示例；测试与 CLI 不保留第二份实现。
请求日志先经 `app/redaction.py` 的 `redact_headers()`，只写 actor_id/key_id；Authorization 与
签名、nonce 头一律 `[REDACTED]`，密钥不进入日志、审计、错误消息或回溯。签名比较用
`hmac.compare_digest`（常量时间）。

## 4. 失败语义

| 场景 | 状态码 | detail |
| --- | --- | --- |
| 缺任一必填头 | 401 | signed actor headers are required |
| 主体不存在或已停用 | 401 | unknown actor |
| key_id 不存在或不属于该主体 | 401 | unknown actor key |
| 密钥已 retired | 401 | KEY_RETIRED |
| 时间戳格式错或超出 ±300 秒 | 401 | invalid actor timestamp / actor timestamp outside the allowed window |
| 签名不符（含 query 被改动） | 401 | SIGNATURE_MISMATCH |
| 角色头与表内角色不一致 | 403 | actor role header does not match the server-side record |
| 非 channel_manager 调管理接口 | 403 | role channel_manager is required |
| 同 nonce + 同 body 重试，首次 2xx（窗口内） | 原状态码 | 首次响应体（`X-Idempotent-Replay: true`） |
| 同 nonce + 同 body，首次 4xx/5xx | 409 | REPLAYED_SIGNATURE（`replayed_status` 为原状态） |
| 同 nonce + 不同 body | 409 | REPLAYED_SIGNATURE |
| 同签名仍在库且响应未完成 | 409 | REPLAYED_SIGNATURE |

## 5. 重放清理

`scripts/purge_nonces.py` 删除 `seen_at < now() - 600s` 的行并打印 `nonces_removed=N`；
建议 cron 每 10 分钟执行一次。清理只影响已过时间窗的记录；窗口内首次为 2xx 的同 nonce + 同 body 请求返回首次响应，不会重复执行业务；首次 4xx/5xx 不缓存。