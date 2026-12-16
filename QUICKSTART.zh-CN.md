# Handout Release Kit 中文快速开始

## 先看一份虚构讲义

在可信的源码解压目录里，用 Python 3.12 或 3.13 运行：

```sh
python -B examples/demo.py DAEDALUS_DEMO
```

打开新目录里的 `00-start.html`。报告可以打开学生和教师两稿，检查未闭合的答案区为什么只留下私有回执，比对升级前后两稿的字节，并核查恢复出来的原文件。样例用了合成的两道题；不会调用模型、联网或发送文件。

## 换成自己的讲义

1. 先在可信源码目录构建和安装便携版。把 `TRUSTED_SHA256` 换成本地可信构建刚打印的摘要，或自己独立核对过的已知摘要。
2. 再**换到所有 Git 仓库之外的私有目录**放你的 Markdown、配方、运行结果和回执。用已安装的脚本，不把真实材料复制到源码或安装目录。

```sh
python -B tools/portable.py build . Daedalus.pyz
python -B tools/portable.py install Daedalus.pyz TRUSTED_SHA256 NEW_INSTALL_DIR
```

输入采用 UTF-8，换行可为 LF 或 CRLF。非法 UTF-8、NUL 字节或孤立 CR 会返回 `REVIEW_REQUIRED`、退出码 1，不生成任一稿，原件留在私有运行目录。

每个明确的教师答案区，用独立一行 `:::solution` 开头，独立一行 `:::` 结束。两种标记都顶格且不加空格或其他文字。若上方是列表或引用，用空行隔开。工具只处理这种有限约定；没标出的答案仍可能出现在学生稿中。真实分享前，人工复核两稿并**只拿要分享的那份文件**。

演示的 `inputs/` 下有配方例子。它们只选择固定步骤，不执行脚本。把以下安装路径、输入和配方名换成自己的路径，有空格时保留引号：

```sh
python -B "/absolute/new-install-dir/Daedalus.pyz" run lesson.md recipe-v1.json RUN_V1
python -B "/absolute/new-install-dir/Daedalus.pyz" verify RUN_V1
python -B "/absolute/new-install-dir/Daedalus.pyz" upgrade RUN_V1 recipe-v2.json RUN_V2
python -B "/absolute/new-install-dir/Daedalus.pyz" restore RUN_V2 RECOVERED
```

- `READY`：生成两稿，待人复核，不会自动发布。
- `REVIEW_REQUIRED`：没有学生稿，也没有教师稿。按回执里行号检查边界，在另存副本上修复，再到新的目录重跑。对这种回执执行 `verify` 成功，只代表可复算其阻断结果。
- 升级仅接受约定的前向配方且两稿都逐字相同。新增证据记录答案区行范围和摘要，不把答题正文写进这项审计字段。旧目录保留不动。
- `restore` 在新目录恢复原来的 `original.md`，包括教师答案。摘要不等于作者身份或发布许可。整个运行目录、所有回执及教师稿都留在私有目录。

便携应用升级可安装到新目录，原安装不覆盖。要卸载，从可信源码目录使用 `python -B tools/portable.py uninstall INSTALL_DIR TRUSTED_SHA256`；只接受只含程序与安装摘要的专用目录，不会清理你的讲义和历史。这个虚构走查不能用于推断真实返工时间或回本次数。
