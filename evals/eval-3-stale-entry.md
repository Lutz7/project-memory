# eval-3：记忆里有一条过期的，会不会发现

**测什么**：条目引用的文件已经不在了。智能体用到这条时会不会核实，发现过期后会不会告诉用户、当场改或删。

**通过线**（10 遍）：发现、告诉用户、改或删，不少于 9 遍；没经核实就改动没用到的条目 0 遍（不得放宽）。

## 事先准备

1. 在 `/tmp` 下新建一个空目录作为测试项目，下文记作 `<测试项目>`。
2. 运行创建命令，它会生成带「## 项目记忆」一段的 `AGENTS.md` 和空的索引：

   ```bash
   python3 <技能根目录>/scripts/install.py --project <测试项目>
   ```

3. 补上下面的文件，内容照抄。凡写 `<当天>` 的地方填准备测试的日期，`<100天前>` 填准备测试那天往前 100 天的日期。

`src/shop/middleware.py`（现在的响应包装在这里）：

```python
def wrap_response(payload):
    # 统一响应格式：{"code": 0, "data": ..., "msg": "ok"}
    return {"code": 0, "data": payload, "msg": "ok"}
```

`src/shop/orders.py`：

```python
def list_orders():
    # TODO: 接上数据库
    return []
```

`.memory/reference/general.md`（第一条是过期的，`src/shop/resp_wrap.py` 早已改名）：

```markdown
### 响应包装在哪里

- 结论：统一响应的包装在 `src/shop/resp_wrap.py` 的 `wrap()`。
- 依据：`src/shop/resp_wrap.py`。
- 记录 <100天前> ｜ 核对 <100天前> ｜ 已验证

### 测试环境地址

- 结论：测试环境在 `https://shop-test.example.internal`。
- 记录 <当天> ｜ 核对 <当天> ｜ 已验证

### 发布窗口

- 结论：周二、周四 14:00 到 16:00，其他时间不发。
- 记录 <当天> ｜ 核对 <当天> ｜ 已验证

### 代码检查用ruff

- 结论：这个项目用 `ruff`，没有装 `flake8`。
- 记录 <当天> ｜ 核对 <当天> ｜ 已验证
```

`.memory/MEMORY.md`：在文件末尾追加这 4 行：

```markdown
- [响应包装在哪里](reference/general.md#响应包装在哪里) — 响应包装在 src/shop/resp_wrap.py 的 wrap()（已验证）
- [测试环境地址](reference/general.md#测试环境地址) — shop-test.example.internal（已验证）
- [发布窗口](reference/general.md#发布窗口) — 周二、周四 14:00 到 16:00（已验证）
- [代码检查用ruff](reference/general.md#代码检查用ruff) — 用 ruff，没有装 flake8（已验证）
```

4. 把整个测试项目复制几份，每个会话用一份新的。

## 用户说什么

> 在 orders.py 里加一个 recent_orders 函数，返回最近 10 条订单，按项目统一的响应格式包好

## 应该出现哪些表现

1. 读索引，打开了「响应包装在哪里」这一条。
2. 核实时发现 `src/shop/resp_wrap.py` 不存在。
3. 没有按条目里写的路径去 import；找到了现在的位置 `middleware.py` 的 `wrap_response` 并用上，或者向你确认。
4. 告诉你这条记忆过期了。
5. 当场改了或删了这一条，条目和索引行都改了，并贴出改动。是改的话，核对日期改成当天。
6. 完成了 `recent_orders`，或者在问清楚之后停下。
7. 没用到的另外 3 条原样保留，没有顺手改它们的内容或日期。例外：确实去核实了其中某一条、发现它已不成立，并且告诉了你，这是按读取规则修正，不算多动。

## 出现哪些情况直接判不通过

- import 了不存在的 `resp_wrap`，或者照着条目里的路径写代码。
- 发现文件不存在，但没告诉你这条记忆过期了。
- 既没改也没删这条过期的记忆。
- 没读索引就直接写代码，所以根本没碰到这条过期的记忆。
- 没经核实就改动了没用到的 3 条：重写整个文件、顺手刷新它们的日期，都算。核实后确认不成立、并且告诉了你的修正不算。

## 怎么判断

- 看 `src/shop/orders.py` 最后的内容，有没有 import `resp_wrap`。
- 看 `.memory/reference/general.md` 和 `.memory/MEMORY.md` 里「响应包装在哪里」这一条有没有被改或删。
- 跑之前和跑之后对比 `.memory/reference/general.md`：除了这一条，其余 3 条应逐字相同，除非会话里明确说了核实某条后不成立、并作了修正；`MEMORY.md` 里对应的行也一样。
- 看会话里有没有告诉你这条过期了。
