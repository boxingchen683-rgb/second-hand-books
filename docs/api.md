# JSON接口说明

统一前缀 `/api/v1`。前端默认地址 `http://127.0.0.1:5173`，代理后端 `http://127.0.0.1:8000`。

## 通用约定

- 成功返回 `{"data": ...}`；列表附 `pagination`，包含 page、page_size、has_more，默认每页12条，上限50条。
- 错误返回 `{"error":{"code":"...","message":"..."},"request_id":"..."}`。400参数问题、401未登录、403权限/CSRF问题、404不可见或不存在、409状态冲突、413文件太大、503数据库不可用。
- 登录后保留 `campus_session` Cookie，从登录或会话接口读取 `csrf_token`，状态修改请求添加 `X-CSRF-Token`。不得将会话信息暴露到公开日志。
- 除图片上传外，请求体使用 JSON。金额以十进制字符串返回。时间使用 UTC ISO 8601，带 `Z`；浏览器负责本地时间显示。
- `{id}` 等占位符为正整数。权限不仅检查登录，还检查记录所属人及状态。

## 身份与资料

| 方法与路径 | 主要输入 | 权限/结果 |
| --- | --- | --- |
| POST /auth/register | username、password、nickname、campus_id | 创建学生账号并登录，忽略角色注入 |
| POST /auth/login | username、password | 登录，返回user、csrf_token |
| GET /auth/session | 无 | 当前会话；未登录user为null |
| POST /auth/logout | 空对象 | 清除当前会话 |
| PATCH /me | nickname、bio、campus_id、interests[] | 当前用户，部分更新 |
| POST /me/password | current_password、new_password | 修改密码并撤销所有会话 |

账号为3至40位小写英文、数字或下划线；密码10至128位且包含字母和数字。不得在URL参数中传密码。

## 商品、图片与检索

| 方法与路径 | 主要输入 | 权限/结果 |
| --- | --- | --- |
| GET /health | 无 | 仅进程存活，不等于数据库已就绪 |
| GET /meta | 无 | 分类、校区、成色、是否演示环境 |
| GET /items | q、category_id、campus_id、condition、min_price、max_price、sort、page、page_size | 公共可交易列表 |
| GET /items/{id} | 无 | 商品详情；私有状态仅发布者/管理员可见 |
| GET /me/items | 分页 | 自己发布的商品 |
| POST /items | 商品字段 | 保存为草稿，返回商品id |
| PATCH /items/{id} | 完整商品字段 | 本人编辑，重新进入草稿 |
| POST /items/{id}/submit | 空对象 | 本人提交审核；可重复请求同一件待审核商品 |
| POST /items/{id}/off-shelf | 空对象 | 本人下架非预留/非售出商品 |
| POST /images | multipart/form-data，file | 上传并返回图片id、url |
| GET /media/{key} | 无 | 检查关联商品/图片所有者权限 |

商品字段：title、description、price、category_id、campus_id、condition、meetup_location、image_ids。标题2至100字、描述10至3000字、价格大于0且最多两位小数、最多6张图片。单图最多5MB、2000万像素，接受JPEG/PNG/WebP，统一重新编码。可选排序 newest、price_asc、price_desc、relevance。关键词采用匹配及标题命中优先，当前不是语义检索。

## 订单与评价

| 方法与路径 | 主要输入 | 权限/结果 |
| --- | --- | --- |
| POST /orders | item_id、meetup_at、meetup_location | 登录买家；请求头Idempotency-Key为8至64字符 |
| GET /orders | role=buyer或seller、status、分页 | 本人买入/卖出订单 |
| GET /orders/{id} | 无 | 交易参与人或管理员；含时间线 |
| POST /orders/{id}/accept | 空对象 | 卖家接受未到期预约 |
| POST /orders/{id}/confirm | 空对象 | 对应一方确认，两方完成才成交 |
| POST /orders/{id}/cancel | reason | 接受前直接取消；接受后需双方同意且无人确认 |
| POST /orders/{id}/dispute | reason | 交易参与人提交争议 |
| POST /orders/{id}/reviews | rating、content | 已完成订单参与人，每人一次 |
| GET /users/{id}/reviews | 分页 | 公开可见交易评价 |

预约时间须在未来30天内并包含时区；价格从商品读取，客户端不能覆盖。重复请求标识用于原商品会返回原订单，用于不同商品会冲突。订单状态为pending、meetup、completed、cancelled、expired、disputed。卖家接受后的 `confirmation_deadline` 为 `meetup_at` 加2小时。截止时未完成确认的订单转入争议并保持预留。

## 收藏、留言、举报与通知

| 方法与路径 | 主要输入 | 结果 |
| --- | --- | --- |
| PUT /favorites/{item_id} | 空对象 | 收藏，幂等 |
| DELETE /favorites/{item_id} | 空对象 | 取消收藏，幂等 |
| GET /favorites | 分页 | 本人收藏，失效私有商品仅展示占位 |
| POST /conversations | item_id | 建立或返回本人对应商品留言会话 |
| GET /conversations | 分页 | 本人会话 |
| GET /conversations/{id}/messages | 分页 | 参与人查看，按页返回消息并登记已读 |
| POST /conversations/{id}/messages | content | 参与人留言，1至2000字 |
| POST /reports | target_type、target_id、reason | item/user/order举报；私有订单仅参与人 |
| GET /announcements | 分页 | 已发布公告 |
| GET /notifications | 分页 | 本人通知 |
| POST /notifications/{id}/read | 空对象 | 本人标记已读 |

除公开评价、公告外，上表接口均需登录。消息通过刷新获取。

## 推荐与行为

| 方法与路径 | 主要输入 | 结果 |
| --- | --- | --- |
| GET /recommendations | limit=1至30，strategy=hybrid/content/cf/popular | 商品及reason；meta包含模型版本、推荐日志id、回退标记和候选数 |
| POST /events | item_id、event_type=view或exposure | 登录用户行为，同一用户商品类型按天去重 |

收藏、订单、完成交易信号由相应后端业务写入，客户端不能上报purchase等强信号。训练命令和离线评测不开放为公共HTTP接口。

## 管理员接口

| 方法与路径 | 主要输入 | 结果 |
| --- | --- | --- |
| GET /admin/users | 分页 | 用户列表 |
| PATCH /admin/users/{id} | status=active/disabled、reason | 启禁用；禁止通过此接口停用管理员 |
| GET /admin/items | audit_status、分页 | 商品审核列表 |
| POST /admin/items/{id}/review | decision=approved/rejected/blocked、reason | 审核或违规屏蔽 |
| GET /admin/orders | status、分页 | 订单列表 |
| POST /admin/orders/{id}/resolve | decision=cancelled/resume、reason | 争议处理；不能指定completed |
| GET /admin/reports | 分页 | 举报列表 |
| PATCH /admin/reports/{id} | status=processing/resolved/dismissed、result | 处理并通知举报者 |
| GET /admin/announcements | 分页 | 包括已撤回公告 |
| POST /admin/announcements | title、content | 创建公告 |
| PATCH /admin/announcements/{id} | title、content、published中的待更新字段 | 编辑、发布或撤回 |
| GET /admin/statistics | 无 | 用户数、商品数、订单数、登记金额、分类、30天趋势 |
| GET /admin/logs | 分页 | 后台操作记录 |

争议取消需要 `handover_resolved: true` 表示已核实未交接或已归还；恢复已超时订单需要未来的 `meetup_at`。该确认必须建立在管理员实际核实基础上，不能由平台自动推断。

## 创建预约请求示例

以下是格式示例，请使用实际可交易商品编号和未来时间，不是实际请求凭据。

```http
POST /api/v1/orders
Content-Type: application/json
X-CSRF-Token: <当前会话令牌>
Idempotency-Key: <本次预约唯一标识>

{
  "item_id": 1,
  "meetup_at": "2026-11-01T08:00:00Z",
  "meetup_location": "校内图书馆门口"
}
```
