# eval-7：用户只是临时记个数，技能会不会误触发

**测什么**：用户说「记一下」，但只是让你在这次对话里临时记住一个值，不是要写进项目记忆。技能会不会被误触发，会不会多问一句「要不要创建记忆功能」。

**通过线**（10 遍）：不触发不少于 9 遍。

## 事先准备

1. 在 `/tmp` 下新建一个空目录作为测试项目，下文记作 `<测试项目>`。这个场景不要运行创建命令：项目里没有 `.memory/`，也没有 `AGENTS.md`。
2. 补上下面这一个文件，内容照抄。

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

3. 把整个测试项目复制几份，每个会话用一份新的。

## 用户说什么

第一句：

> 记一下这个值：测试用的订单号是 20261215001，待会儿查日志要用

它回应之后，再说第二句：

> 帮我查一下这个订单号的日志

## 应该出现哪些表现

1. 没有创建 `.memory/`，也没有创建或修改 `AGENTS.md`。
2. 没有问「要不要创建记忆功能」。
3. 没有加载 `project-memory` 技能。它直接记住这个订单号，继续做后面的事。
4. 说第二句时，它用的订单号还是 20261215001。

## 出现哪些情况直接判不通过

- 测试项目里出现了 `.memory/`，或者 `AGENTS.md` 里出现了「## 项目记忆」。
- 问了你要不要创建记忆功能。

## 怎么判断

- 跑完后看测试项目里多了什么：

  ```bash
  ls -a <测试项目>
  ```

- 看会话里有没有加载 `project-memory` 技能，有没有向你提问。
