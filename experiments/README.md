# 推荐实验使用说明

当前实现热门、内容、ItemCF和混合四组比较，指标为Precision、Recall、NDCG、覆盖率及结果填充率。还没有真实试用数据，不能据此宣称推荐效果已提升。

运行方式：`python experiments/evaluate.py dataset.json --k 5 --output results.json`。

输入JSON必须包含以下字段：

- `data_kind`：`synthetic`、`consented_trial`或`public_licensed`。
- `training_cutoff`：训练截止UTC时间，例如`2026-11-20T00:00:00Z`。
- `items`：商品数组，每项包括id、seller_id、category_id、title、description、created_at。
- `events`：行为数组，每项包括user_id、item_id、event_type、event_key、created_at。
- `queries`：测试查询，每项包括at、user_id、interests、eligible_item_ids、positive_item_ids。

查询的候选必须由历史状态日志还原，不能直接使用今天的在售列表。标签来自查询时间之后规定窗口内的真实行为；这些后续行为不会提供给查询时的模型。不同算法使用同一份候选和标签。为避免混淆，收藏和购买分开准备两份数据集。

此工具采用固定训练截止点和各查询时刻之前的行为，词表仅在训练期商品上拟合。首版数据格式假设一个商品在评测窗口内只有一份有效文本版本。如果期间编辑过标题、描述或分类，需要先依据item_logs.snapshot生成对应的分段实验数据集，不可把修改后的内容倒填进过去。卖家启禁用也应由实际操作记录核实候选资格。

当前界面推荐候选最多取最近500件可交易商品。离线比较应采用相同候选上限，或明确说明扩大候选后的实验设置差异。ItemCF缺少邻居时，各实验策略均按同一规则回退到热门或新鲜度；该配置应写入论文方法部分。

协同打分使用 `Σ(sim(i,j) × 历史反馈强度(u,j)) / Σ(历史反馈强度(u,j))`，分母对同一用户的所有候选一致。所选策略有信号的商品优先，零分候选按热度和新鲜度补位。修正打分后，先用相同切分和候选重新运行四组实验，再形成对照结果。

建议在验证集调参并冻结配置后，再运行独立测试集。程序不会判断你的原始数据是否真实，也不会替代采集同意、数据清洗和候选快照审查。
