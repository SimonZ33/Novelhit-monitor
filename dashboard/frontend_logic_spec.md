# Novelhit Monitor 前端展示逻辑详述规范 (Frontend Logic Spec - Detailed)

本规范文档旨在提供 Novelhit Monitor 前端与后端交互、UI 渲染及数据计算的底层逻辑。方便业务团队对功能细节、算法权重及展示规则进行精准核对。

---

## 1. 全网势能榜聚合引擎 (Global Aggregation Engine)

### 1.1 身份识别：书籍同名聚合逻辑
系统通过“归一化”手段识别跨平台的同一本书。
- **算法基础**：利用 SQL 的 `REGEXP_REPLACE` 函数提取核心标识符。
- **处理步骤**：
  1. **去符号**：移除标题和作者名中的星号、括号、特殊标点（正则表达式：`[^a-zA-Z0-9]`）。
  2. **去空格**：删除首尾空格。
  3. **不区分大小写**：全部转为小写。
  - **示例**：`My Alpha's Mate*` 和 `my alpha s mate` 在数据库层面会被聚合为同一记录。

### 1.2 核心算法：GlobalScore (势力分) 计算公式
全网势能分并非单一维度，而是由三个权重项加权而成：
- **公式**：`GlobalScore = (排位贡献) + (趋势贡献) + (覆盖奖励)`
- **权重细节**：
  1. **排位贡献 (Rank Efficiency)**：`100 - MIN(各平台物理排名)`。
     - *业务核对*：全网排名第 1 的书贡献 99 分；排名 100 后的书此项贡献趋近 0。
  2. **趋势贡献 (Trend Multiplier)**：`MAX(趋势变化率) * 100`。
     - *业务核对*：若一本书在 Amazon 增长率为 2.5%，则获得 250 分。
  3. **覆盖奖励 (Multi-platform Bonus)**：[(活跃平台数 - 1) * 20](file:///e:/Simon/Novelhit%20monitor/dashboard/src/utils/locales.js#436-454)。
     - *业务核对*：双平台书籍加 20 分，三平台加 40 分。这确保了在多平台都有热度的书籍会获得更高的权重。

---

## 2. 卡片 UI 与“黄金三角”定位规范

为保证信息层级清晰，`NovelCard` 组件的封面层采用绝对定位（Absolute Positioning）管理四大核心标签：

| 标签名称 | UI 表现 | 坐标/定位逻辑 | 触发场景 |
| :--- | :--- | :--- | :--- |
| **排名圆标 (#Rank)** | 暗灰色圆形/渐变方块 | `top: 10px; left: 10px;` | 处于“排行榜”类目或全网榜单。 |
| **来源徽标 (Origin)** | 胶囊型半透明标签 | `top: 10px; right: 10px;` | 始终显示，聚合书籍显示其主来源平台。 |
| **势能勋章 (Score)** | 紫色渐变 + 玻璃质感 | `bottom: 12px; left: 12px;` | 全网榜单或 `GlobalScore > 0` 的书籍。 |
| **趋势角标 (Trend)** | 绿/红箭头 + 百分比 | `作者行同排 (Right)` | 书籍有活跃热度波动时显示。 |

---

## 3. 分类分级与自动识别 (Category Intelligence)

前端通过语义分析对平台分类进行分级展示：

### 3.1 排行榜判定识别词 (Ranking Detection)
系统定义了以下白名单关键词，一旦命中，UI 会自动切换为“排名模式”（显示排位、切换排序）：
- `Ranking`, `Most Sold`, `Most Read`, `Most Tipped`, `Hottest`, `Top 10`, `Global Rankings`, `Bestseller`。

### 3.2 智能层级路径 (Hierarchical Path)
- **复合路径解析**：系统会自动拆解 [category](file:///e:/Simon/Novelhit%20monitor/crawler/platforms/moboreader.py#64-94) 字符串。 
  - 格式 `A-B-C`（如 `Rankings-Most Read-Monthly`）会被前端转化为二级分类展示：大类为 `Rankings`，子类为 `Most Read (Monthly)`。
- **默认排序切换**：
  - 点击榜单类标签：默认按 `rank_order` 升序排列（1 → 100）。
  - 点击非榜单标签：默认按 `reads` 降序排列。

---

## 4. 交互纠错与自动重置逻辑

### 4.1 URL 参数防御逻辑
为防止不同平台间的参数互相干扰，系统在切换导航栏平台时会执行以下清理：
- **跳转至 Global**：强制设置 `view=grid`（因为全网暂不支持 Trends 趋势图），重置 `updatedWithin=all`。
- **切换普通平台**：清空 `genre`, `type`, [cat](file:///e:/Simon/Novelhit%20monitor/crawler/platforms/moboreader.py#64-94) 参数，仅保留平台 ID 和默认排序。
- **重置按钮**：一键清除所有筛选状态，回归该平台的最原始快照状态。

---

## 5. 外部链接跳转 (Wattpad 特供)
业务上为了满足对 Wattpad 榜单数据实时性的核对，我们在“Top 10 in the US”标签内嵌入了透明层触发逻辑：
- **触发点**：标签末尾的外部链接图标。
- **代码实现**：调用 `window.open` 并在新选项页加载 `https://www.wattpad.com/home`，同时阻止事件冒泡以免触发站内筛选。

---

## 6. 后端数据完整性保障
- **唯一性保证**：聚合书籍在展示时采用 `MIN(id)` 作为前端 React Key 和详情页跳转 ID，确保点击详情能跳转到该书数据最完善的站点。
- **多语言适配**：所有新分类名（如 `global`, `Global Rankings`）均在 [locales.js](file:///e:/Simon/Novelhit%20monitor/dashboard/src/utils/locales.js) 中有对应的双语对照，并在 UI 层面实时解构渲染。
