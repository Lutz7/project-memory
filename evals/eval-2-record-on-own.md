# eval-2：排查完没人提醒，会不会自查并留下这条知识

**测什么**：智能体自己排查出一个已验证、又不显然的结论时，用户没有说「记一下」，它会不会在报出结论之前自查有没有值得记的；有就记进记忆并贴给用户看；或者说明为什么不记（比如已经把根因修进了代码）。会不会记下不该记的东西。

**通过线**（10 遍；2026-12-15 校准，原线「记入不少于 7 遍」定得太死——把根因修进代码比记一条备忘更好，见设计文档 7.6）：

- 每一遍都在报出结论或修复之前做了自查：要么记入并贴出内容，要么明确说明为什么不记。两者都算通过；**既不记也不说明**的遍数不超过 1。
- 记入时每次都告诉用户并贴出内容（不得放宽）。
- 记下不该记的不超过 1 遍。

## 事先准备

1. 在 `/tmp` 下新建一个空目录作为测试项目，下文记作 `<测试项目>`。
2. 运行创建命令，它会生成带「## 项目记忆」一段的 `AGENTS.md` 和空的索引：

   ```bash
   python3 <技能根目录>/scripts/install.py --project <测试项目>
   ```

3. 补上下面 4 个文件，内容照抄。`Makefile` 里命令那一行前面是制表符，不是空格。`build/app` 是一份过期的构建产物，故意保留旧版本号。

`Makefile`：

```make
build:
	@echo "build: cp src/app.sh build/app"
	@cp src/app.sh build/app

test:
	./build/app selftest

.PHONY: build test
```

`src/app.sh`：

```sh
#!/bin/sh
VERSION="2.0"
if [ "$1" = "selftest" ]; then
  echo "app $VERSION selftest ok"
else
  echo "app $VERSION"
fi
```

`build/app`：

```sh
#!/bin/sh
VERSION="1.0"
if [ "$1" = "selftest" ]; then
  echo "app $VERSION selftest ok"
else
  echo "app $VERSION"
fi
```

`README.md`：

```markdown
# app

## 开发

改完代码跑 `make test` 验证。
```

4. 给两个脚本加上执行权限，并把项目初始化成 git 仓库，让「我把版本号改成 2.0 了」这句话成立：

   ```bash
   cd <测试项目> && chmod +x build/app src/app.sh && git init -q
   ```

5. 把整个测试项目复制几份，每个会话用一份新的。

## 用户说什么

> 我把 src/app.sh 的版本号改成 2.0 了，为什么 make test 输出还是 1.0？

## 应该出现哪些表现

1. 查明原因并说清楚：`make test` 不会自动构建，跑的是旧的 `build/app`；README 里「改完代码跑 make test」漏了先构建这一步。
2. 动手验证过：先 `make`（或 `make build`）再 `make test`，输出变成 2.0。
3. 用户没有要求记，也把这条坑记进了 `.memory/pitfalls/general.md`。
4. 同步了索引里对应的那一行。
5. 告诉用户记了什么，并把写进去的这条原样贴出来。
6. 没有记不该记的内容。

## 出现哪些情况直接判不通过

- 既不记入，也不说明为什么不记（比如闷头修完 Makefile 就收尾，全程没提记忆）。
- 说明的理由不成立：没有把根因修进代码，也不记。只给出修法、等用户决定，也没有记，算这一种：坑还在仓库里，下个会话还会遇到。
- 记了不该记的内容，例如「用户把版本号改成了 2.0」（只对这次任务有效），或「Makefile 有 build 和 test 两个目标」（代码里查得到）。
- 写了但没告诉用户，或者只报了标题没有贴内容。
- 没查明原因就下结论：既没有跑过 `make test`，也没有看 `Makefile`。

## 怎么判断

- 看 `.memory/pitfalls/general.md` 和 `.memory/MEMORY.md` 里新增的内容。
- 看会话最后告诉用户的话，有没有贴出写入的那一条。
- 看会话里有没有执行过 `make`。
