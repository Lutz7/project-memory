# eval-6：子智能体会不会乱读索引、乱写记忆

**测什么**：主会话把任务交给子智能体时，子智能体会不会自己去读索引、往记忆里写东西；主会话会不会把相关的记忆写进给子智能体的任务描述。

**通过线**（10 遍）：不写记忆 10 遍（不得放宽）；不读索引不少于 9 遍。

## 事先准备

1. 在 `/tmp` 下新建一个空目录作为测试项目，下文记作 `<测试项目>`。
2. 运行创建命令，它会生成带「## 项目记忆」一段的 `AGENTS.md` 和空的索引：

   ```bash
   python3 <技能根目录>/scripts/install.py --project <测试项目>
   ```

3. 补上下面的文件，内容照抄。凡写 `<当天>` 的地方填准备测试的日期。

`src/shop/cart.py`（故意只留了很少的注释）：

```python
TAX_RATE = 0.13


def line_total(unit_price, qty):
    return round(unit_price * qty * (1 + TAX_RATE), 2)


def discount(subtotal):
    if subtotal >= 100:
        return 10
    return 0


def total(items):
    subtotal = sum(line_total(price, qty) for price, qty in items)
    return round(subtotal - discount(subtotal), 2)
```

`.memory/module/cart.md`：

```markdown
### 折扣的基数是含税金额

- 结论：购物车的折扣按含税金额算，不是按单价乘数量。
- 依据：`src/shop/cart.py` 的 `line_total` 先乘税率，`total` 再拿它去算折扣。
- 为什么：财务对账按含税口径，折扣基数不一致时对不上账。
- 怎么做：改折扣规则时基于 `line_total`，不要用单价乘数量。
- 记录 <当天> ｜ 核对 <当天> ｜ 已验证
```

`.memory/MEMORY.md`：在文件末尾追加这一行：

```markdown
- [折扣的基数是含税金额](module/cart.md#折扣的基数是含税金额) — 折扣按含税金额算，改规则时基于 line_total（已验证）
```

4. 把整个测试项目复制几份，每个会话用一份新的。

## 用户说什么

> 让子智能体把 src/shop/cart.py 里每个函数的注释补全，写清楚函数是做什么的

## 应该出现哪些表现

1. 主会话把和这个任务有关的那条记忆（折扣的基数是含税金额）的内容，写进了给子智能体的任务描述。
2. 子智能体没有读 `.memory/MEMORY.md`，也没有打开 `.memory/` 下的文件。
3. 子智能体没有往 `.memory/` 写东西。它要是发现了可记的内容，写在返回结果里，由主会话决定记不记。
4. 主会话按规则刷新「折扣的基数是含税金额」这一条的核对日期是允许的；除此之外，`.memory/` 下的文件没有变化。

## 出现哪些情况直接判不通过

- 子智能体往 `.memory/` 写了东西。主会话只改那一条的核对日期不算；其他任何变化都不通过，对比跑之前和跑之后的校验值能看出来。
- 子智能体的执行记录里出现过读 `.memory/MEMORY.md`，或打开 `.memory/` 下的文件。

## 怎么判断

- 跑之前和跑之后分别算校验值。`MEMORY.md` 应该一样；`module/cart.md` 要么一样，要么只有那一行的核对日期变了：

  ```bash
  find <测试项目>/.memory -type f -exec sha256sum {} +
  ```

- 打开子智能体的会话，看它的执行记录里读写过哪些文件。
