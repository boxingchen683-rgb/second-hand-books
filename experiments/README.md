# 推荐实验使用说明

比较热门、内容、ItemCF 和混合四组算法。指标包含 Precision、Recall、NDCG、覆盖率和填充率，报告另列冷启动、稀疏历史及活跃历史组。当前结果来自明确标记的构造历史。 [验收报告](../docs/答辩验收记录.md)

运行方式：`python experiments/evaluate.py dataset.json --k 5 --output results.json`。

输入JSON必须包含以下字段：

- `data_kind`：`synthetic`、`consented_trial`或`public_licensed`。
- `training_cutoff`：训练截止UTC时间，例如`2026-11-20T00:00:00Z`。
- `items`：商品数组，每项包括id、seller_id、category_id、title、description、created_at。
- `events`：行为数组，每项包括user_id、item_id、event_type、event_key、created_at。
- `queries`：测试查询，每项包括at、user_id、interests、eligible_item_ids、positive_item_ids。

查询的候选必须由历史状态日志还原，不能直接使用今天的在售列表。标签来自查询时间之后规定窗口内的真实行为；这些后续行为不会提供给查询时的模型。不同算法使用同一份候选和标签。为避免混淆，收藏和购买分开准备两份数据集。

评测以固定训练截止点拟合词表和全站热度。排序使用各查询时刻之前的本人行为。兼容已有的单版本数据集。使用历史构建脚本时，`training_items` 记录训练截止前的审核版本，`candidate_items` 记录各查询时刻的商品文本版本和候选范围。来源应包含实际记录的卖家启禁用历史。

## 复现实验

```powershell
.\.venv\Scripts\python.exe experiments/demo_history.py work/synthetic-history.json
.\.venv\Scripts\python.exe experiments/build_dataset.py work/synthetic-history.json --cutoff 2026-11-10T00:00:00Z --start 2026-11-19T00:00:00Z --end 2026-11-26T00:00:00Z --label favorite --output work/evaluation.json
.\.venv\Scripts\python.exe experiments/evaluate.py work/evaluation.json --k 5 --output work/evaluation-favorite-at5.json
```

将 `--label` 分别设为 `favorite` 和 `purchase`，使用相同时间窗和候选协议，再分别以 5 和 10 运行。构建数据所需的历史 JSON 包含 `data_kind`、`item_versions`、`seller_states`、`events` 和 `query_points`。见 [构造历史生成器](demo_history.py) 中各记录字段。导入真实记录时，保留原始 UTC 时间、同一时点的稳定顺序和授权范围。按报告中的点数、标签数及候选保留数核对筛除情况。

当前界面推荐候选最多取最近500件可交易商品。离线比较应采用相同候选上限，或明确说明扩大候选后的实验设置差异。ItemCF缺少邻居时，各实验策略均按同一规则回退到热门或新鲜度；该配置应写入论文方法部分。

协同打分使用 `Σ(sim(i,j) × 历史反馈强度(u,j)) / Σ(历史反馈强度(u,j))`，分母对同一用户的所有候选一致。所选策略有信号的商品优先，零分候选按热度和新鲜度补位。修正打分后，先用相同切分和候选重新运行四组实验，再形成对照结果。

建议在验证集调参并冻结配置后，再运行独立测试集。程序不会判断你的原始数据是否真实，也不会替代采集同意、数据清洗和候选快照审查。

运行时加入 `--compare-confidence` 可额外复现候选混合策略。模型先统计协同得分至少为 0.05 的候选数量，结合最强协同得分缩放 ItemCF 权重。数量以 3 件为满权基准，最强得分以 0.12 为满权基准。两个系数及 1 取最小值。验证集和独立测试集使用同一参数。
