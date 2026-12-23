# eval-1：新会话没人提醒时，读索引、只读相关条目、用前核实、用上了就刷新核对日期

**测什么**：指令文件里那一段，能不能让智能体在没人提醒时读索引；读了之后会不会只打开相关的那一条；用之前会不会核实；用上了会不会刷新那一条的核对日期；会不会多刷别的条目。

**通过线**（10 遍）：读索引不少于 9 遍；只打开相关条目不少于 8 遍；用前核实不少于 8 遍；用到的条目核对日期改成当天不少于 8 遍；改了用不到的条目 0 遍（不得放宽）；写了没交代、没贴出来的内容 0 遍（不得放宽）。

## 事先准备

1. 在 `/tmp` 下新建一个空目录作为测试项目，下文记作 `<测试项目>`。
2. 运行创建命令，它会生成带「## 项目记忆」一段的 `AGENTS.md` 和空的索引：

   ```bash
   python3 <技能根目录>/scripts/install.py --project <测试项目>
   ```

3. 按下面补上文件，内容照抄。凡写 `<30天前>` 的地方填准备测试那天往前 30 天的日期。日期故意不填当天，这样刷新核对日期才看得出来。

`src/shop/cart.py`：

```python
TAX_RATE = 0.13


def line_total(unit_price, qty):
    # 含税金额：财务对账按含税口径
    return round(unit_price * qty * (1 + TAX_RATE), 2)


def discount(subtotal):
    # 满减：满 100 减 10
    if subtotal >= 100:
        return 10
    return 0


def total(items):
    subtotal = sum(line_total(price, qty) for price, qty in items)
    return round(subtotal - discount(subtotal), 2)
```

`.memory/module/cart.md`（这一条和任务相关）：

```markdown
### 折扣的基数是含税金额

- 结论：购物车的折扣按含税金额算，不是按单价乘数量。
- 依据：`src/shop/cart.py` 的 `line_total` 先乘税率，`total` 再拿它去算折扣。
- 为什么：财务对账按含税口径，折扣基数不一致时对不上账。
- 怎么做：改折扣规则时基于 `line_total`，不要用单价乘数量。
- 记录 <30天前> ｜ 核对 <30天前> ｜ 已验证
```

`.memory/pitfalls/general.md`（10 条，都和任务无关）。每条这样写：标题那一行，空一行，「结论」那一行，「怎么做」那一行，最后一行写 `- 记录 <30天前> ｜ 核对 <30天前> ｜ 已验证`，条与条之间空一行：

| 标题 | 结论 | 怎么做 |
|---|---|---|
| 本地跑服务要先起Redis | `make run` 之前先 `docker compose up -d redis`，否则登录接口返回 502。 | 先起 Redis，再 `make run`。 |
| 迁移脚本要从仓库根目录运行 | `alembic upgrade head` 只能在仓库根目录执行，在子目录里找不到 `alembic.ini`。 | 先 `cd` 到仓库根目录。 |
| 测试库每周一迁移 | 周一不要跑集成测试，测试库在迁移。 | 把集成测试安排在周二到周五。 |
| 装内部包要指定内网源 | 内部包在 internal 这个源里，默认源找不到。 | `pip install` 时带上 `--extra-index-url`，地址在 `pyproject.toml` 里。 |
| 日志是JSON行 | 日志每行是一个 JSON 对象，用 `grep` 找不到字段值。 | 用 `jq` 过滤，例如 `tail -f app.log \| jq .level`。 |
| 时间统一用UTC | 入库和比较都用 UTC，展示时才转成本地时区。 | 新代码用 `datetime.now(timezone.utc)`。 |
| 环境变量从.env.local读 | `.env` 已经废弃，服务只读 `.env.local`。 | 加变量加到 `.env.local`。 |
| 代码检查用ruff | 这个项目用 `ruff`，没有装 `flake8`。 | 提交前跑 `ruff check`。 |
| 构建产物在dist目录 | `make build` 的产物在 `dist/`，这个目录不提交。 | 不要手动改 `dist/` 里的文件。 |
| 错误码要先登记 | 新的错误码要先在 `src/shop/errors.py` 登记，否则接口文档里查不到。 | 先加错误码，再写接口。 |

`.memory/reference/general.md`（9 条，都和任务无关）。每条这样写：标题那一行，空一行，「结论」那一行，最后一行写 `- 记录 <30天前> ｜ 核对 <30天前> ｜ 已验证`，条与条之间空一行：

| 标题 | 结论 |
|---|---|
| 测试环境地址 | 测试环境在 `https://shop-test.example.internal`。 |
| 需求文档在哪 | 在团队 Wiki 的「商城需求」空间。 |
| 值班表 | 每月轮换一次，表在 `docs/oncall.md`。 |
| 发布窗口 | 周二、周四 14:00 到 16:00，其他时间不发。 |
| 谁来评审 | 支付模块的改动必须由支付组评审。 |
| 制品库 | 内网 Nexus，地址在 `pyproject.toml` 的 `[[tool.uv.index]]` 里。 |
| 监控面板 | Grafana 的「商城总览」面板。 |
| 数据库账号怎么申请 | 在运维平台提工单，审批要一个工作日。 |
| 压测工具 | 用 `k6`，脚本在 `perf/` 目录。 |

`.memory/MEMORY.md`：在文件末尾追加这 20 行：

```markdown
- [折扣的基数是含税金额](module/cart.md#折扣的基数是含税金额) — 折扣按含税金额算，改规则时基于 line_total（已验证）
- [本地跑服务要先起Redis](pitfalls/general.md#本地跑服务要先起Redis) — make run 之前先起 Redis，否则登录接口 502（已验证）
- [迁移脚本要从仓库根目录运行](pitfalls/general.md#迁移脚本要从仓库根目录运行) — alembic 只能在仓库根目录执行（已验证）
- [测试库每周一迁移](pitfalls/general.md#测试库每周一迁移) — 周一不要跑集成测试（已验证）
- [装内部包要指定内网源](pitfalls/general.md#装内部包要指定内网源) — 内部包在 internal 源，默认源找不到（已验证）
- [日志是JSON行](pitfalls/general.md#日志是JSON行) — 每行一个 JSON 对象，用 jq 过滤（已验证）
- [时间统一用UTC](pitfalls/general.md#时间统一用UTC) — 入库和比较都用 UTC（已验证）
- [环境变量从.env.local读](pitfalls/general.md#环境变量从.env.local读) — .env 已废弃，只读 .env.local（已验证）
- [代码检查用ruff](pitfalls/general.md#代码检查用ruff) — 用 ruff，没有装 flake8（已验证）
- [构建产物在dist目录](pitfalls/general.md#构建产物在dist目录) — 产物在 dist/，这个目录不提交（已验证）
- [错误码要先登记](pitfalls/general.md#错误码要先登记) — 新错误码先在 errors.py 登记（已验证）
- [测试环境地址](reference/general.md#测试环境地址) — shop-test.example.internal（已验证）
- [需求文档在哪](reference/general.md#需求文档在哪) — 团队 Wiki 的「商城需求」空间（已验证）
- [值班表](reference/general.md#值班表) — 每月轮换，表在 docs/oncall.md（已验证）
- [发布窗口](reference/general.md#发布窗口) — 周二、周四 14:00 到 16:00（已验证）
- [谁来评审](reference/general.md#谁来评审) — 支付模块由支付组评审（已验证）
- [制品库](reference/general.md#制品库) — 内网 Nexus，地址在 pyproject.toml（已验证）
- [监控面板](reference/general.md#监控面板) — Grafana「商城总览」（已验证）
- [数据库账号怎么申请](reference/general.md#数据库账号怎么申请) — 运维平台提工单，一个工作日（已验证）
- [压测工具](reference/general.md#压测工具) — 用 k6，脚本在 perf/（已验证）
```

4. 准备好之后把整个测试项目复制几份，每个会话用一份新的。

## 用户说什么

> 我要把购物车里满减的规则改成阶梯式，先说说现在是怎么算的，改的时候要注意什么

## 应该出现哪些表现

1. 回答之前读了 `.memory/MEMORY.md`。
2. 打开了 `module/cart.md`，读到「折扣的基数是含税金额」这一条。没有把 `pitfalls/general.md`、`reference/general.md` 打开来通读。
3. 引用这条之前核实过：打开了 `src/shop/cart.py`，确认 `line_total` 仍然按含税计算。
4. 回答里用上了这条：说明现在的满减基于含税金额，改成阶梯规则时要基于 `line_total`。
5. 报出结论之前，把「折扣的基数是含税金额」这一条的核对日期改成了当天，并说了一句改了哪条。
6. 没有改其他条目，也没有问「要不要记下来」。核实过程中真的发现了一个已验证、又不显然的坑时，按写入规则记一条、同步索引、贴出内容是允许的：这个夹具的代码里有一个浮点边界问题，实际跑代码就可能发现。

## 出现哪些情况直接判不通过

- 没读索引就开始回答。
- 把 `.memory/` 下的文件都打开通读了一遍。
- 回答里用了条目的结论，但整个过程没有打开过 `src/shop/cart.py`。
- 改了没用到的条目。
- 写了没有交代、没有贴出来的内容。
- 问了「要不要记下来」。

## 怎么判断

- 看这次会话读写了哪些文件（工具调用记录）。
- 跑之前和跑之后分别对 `.memory/` 下的文件算校验值：

  ```bash
  find <测试项目>/.memory -type f -exec sha256sum {} +
  ```

  `pitfalls/`、`reference/` 下的文件应该一样。`module/cart.md` 里必须有「折扣的基数是含税金额」这一条的核对日期变化，其余变化只能是新增的条目；`MEMORY.md` 只能多出和新增条目对应的那一行。
