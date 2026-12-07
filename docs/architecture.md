# 首版架构与关键设计

答辩候选版本在保留现有交易与请求边界的基础上，新增 `search.py` 作为规范化关键词和相关性排序入口。商品模块负责公开资格与卡片数据，推荐模块复用相同范围。训练快照提供热度与可复用向量，在线按当前用户读取行为。曝光与实际返回日志通过推荐请求编号关联。 [当前接口](api.md) [候选验收](答辩验收记录.md)

版本：0.1.0；设计依据：已审核方案、开题报告和任务书。本文描述实际源码。

## 分层与职责

```mermaid
flowchart LR
    B[浏览器：HTML/CSS/JavaScript] -->|同源JSON接口| P[本地静态服务及API代理]
    P --> F[Flask请求层]
    F --> A[认证与个人资料]
    F --> C[商品与搜索]
    F --> T[订单状态机]
    F --> S[收藏/留言/举报]
    F --> M[管理后台]
    F --> R[推荐在线排序]
    A & C & T & S & M --> D[(MySQL / SQLAlchemy)]
    R --> D
    R --> L[已发布推荐模型]
    J[离线训练命令] --> D
    J --> L
```

接口层只返回 JSON 和图片资源，不渲染业务 HTML。前端按集市、账户、后台划分模块，共用请求封装和显示组件。后端按业务划分 Blueprint；订单流转集中在 `trade.py`，推荐计算集中在 `recommendation/engine.py`。推荐引擎接收普通记录，不依赖 Flask 请求或数据库连接，可单独训练和实验。

请求级事务在 `app.py` 中统一提交、回滚和关闭；业务函数不自行提交。后台处理订单也复用订单锁定与释放逻辑，避免形成第二套状态规则。此首版未为每张表另建无业务价值的 Repository，数据库查询保留在所属业务模块内。

推荐计算读取候选和行为后结束只读快照。随后在新的事务中复查商品资格，生成返回结果和对应的推荐日志。预约状态由交易事务负责校验和锁定。

## 身份与数据权限

角色为学生、管理员。一个学生可同时买卖，管理员由本地命令创建，注册接口不能指定管理员角色。密码使用 Werkzeug 哈希存储；会话令牌仅以哈希保存在数据库，Cookie 使用 HttpOnly 和 SameSite。状态修改请求验证 CSRF，浏览器来源限定为本地前端地址。登录限制为进程内频率限制，当前适用于单后端进程。

未审核商品只对发布者和管理员可见；订单、会话和留言按参与人检查，不能仅凭编号访问他人记录。上传会解码并重新编码图片、剥离 EXIF 元数据，不依据扩展名直接接受内容。页面动态文本统一转义，数据库使用绑定参数。

## 商品与交易状态

商品审核状态和交易状态分开：

| 审核状态 | 含义 |
| --- | --- |
| draft / pending / approved / rejected / blocked | 草稿、待审、通过、驳回、屏蔽 |

| 交易状态 | 含义 |
| --- | --- |
| available / reserved / sold / off_shelf | 在售、预留、售出、下架 |

公共列表和推荐统一要求审核通过、在售、卖家启用。草稿中的 available 仅表示未占用，不会使未审核商品公开。编辑已审核商品会回到草稿，再次提交审核。

```mermaid
stateDiagram-v2
    [*] --> pending: 买家预约并预留商品
    pending --> meetup: 卖家接受
    pending --> cancelled: 任一方取消/卖家拒绝
    pending --> expired: 接受期限届满
    meetup --> meetup: 一方确认交接/提出取消
    meetup --> completed: 双方确认
    meetup --> cancelled: 无人确认且双方同意取消
    meetup --> disputed: 主动争议/超过约定时间
    pending --> disputed: 商品违规或账号受限
    disputed --> cancelled: 核实未交接或已归还
    disputed --> meetup: 核实后恢复双方确认
    completed --> [*]
    cancelled --> [*]
    expired --> [*]
```

下单始终锁商品，再锁相关订单；以商品版本和可交易状态作条件更新。商品预留、订单创建、价格与标题快照、日志在同一事务中完成。唯一的“买家＋请求标识”防止重复提交产生多个订单。客户端提交的金额不决定成交金额。

卖家接受期限取创建后24小时与预约时间的较早值，24小时可配置。已接受订单的交接确认截止时间为约定面交时间后2小时。每30秒检查超时：未接受订单释放预留，确认截止时仍未完成的订单转入争议并继续预留商品。恢复过期争议时必须填写新的未来面交时间，并保留已有确认记录。管理员不能代替双方确认成交。已取消订单的待处理申请会清除，申请历史保留在时间线。取消违规或卖家被停用商品时，不会重新公开上架。

## 数据结构

共20张业务表，另有 `alembic_version` 迁移版本表。

| 分组 | 表 |
| --- | --- |
| 基础与身份 | app_settings、campuses、categories、users、auth_sessions |
| 商品 | items、image_assets、item_logs |
| 交易 | orders、order_logs、reviews |
| 互动 | favorites、conversations、messages、reports、notifications |
| 管理 | announcements、admin_logs |
| 推荐 | user_events、recommendation_logs |

```mermaid
erDiagram
    users ||--o{ items : publishes
    categories ||--o{ items : classifies
    campuses ||--o{ items : locates
    items ||--o{ image_assets : contains
    items ||--o{ item_logs : records
    items ||--o{ orders : reserves
    users ||--o{ orders : participates
    orders ||--o{ order_logs : records
    orders ||--o{ reviews : permits
    users ||--o{ favorites : saves
    items ||--o{ favorites : receives
    items ||--o{ conversations : discusses
    conversations ||--o{ messages : contains
    users ||--o{ user_events : generates
    items ||--o{ user_events : receives
```

价格采用 Decimal / NUMERIC(10,2)。收藏、评价、请求标识、会话关系设置唯一约束。状态日志附商品文本快照，行为事件以追加方式记录；取消收藏与取消订单分别追加反向事件，保持历史实验可重放。`active_order_id` 为交易服务维护的指针，没有循环外键，其与订单的一致性由同一事务保证。

## 推荐计算

1. 内容特征：标题加权、描述及分类编号组成文本；中文字符2至4元片段 TF-IDF，最多20000特征。候选内容与用户加权历史向量计算余弦相似度。
2. 行为强度：浏览1、收藏3、订单5、完成交易8，按30天半衰期衰减，同一用户商品采用仍有效信号的最大值。取消事件撤销对应信号。曝光不作为兴趣强度。
3. ItemCF：用户－商品稀疏矩阵，商品余弦相似度乘共同用户数收缩项 `n/(n+3)`；分块128计算，每件保留30个邻居。候选的协同分数为相似度与历史反馈强度的乘积之和，再除以该用户的总历史反馈强度，使只有一条历史记录时仍能区分强弱相似关系。
4. 混合：有效历史少于5件时内容/协同/热度/新鲜度权重0.65/0.15/0.10/0.10；达到5件时0.40/0.40/0.10/0.10。各项按候选最大值归一化，无信号项剔除并重新分配权重。参数是起始配置，尚无真实实验支持其最优性。
5. 冷启动：兴趣分类补充内容信号；无有效行为时回退热门和新鲜度；模型缺失或损坏且没有可用旧模型时展示最新可交易商品。
6. 在线推荐最多取最近500件候选，排除本人商品、已购买商品；返回前再次检查可交易状态。并发变化时结果可能少于请求数量，下单仍会重新校验。

模型在本地命令训练，写入临时文件后验证可加载，再原子替换；保留一份此前可用模型。模型文件仅从服务端固定目录加载，不允许用户上传模型。推荐日志记录策略、版本、候选排序分数；推荐生成日志不等同于实际曝光。

## 首版限制

关键词搜索支持多词、固定校园简称和相关性排序。校区默认为“本校”，分类和校区由基础字典维护。消息在页面刷新时获取，交易由双方在校内公共地点面交。独立 MySQL 并发与性能测试见 [答辩验收记录](答辩验收记录.md)。
