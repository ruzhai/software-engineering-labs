# 基准源码归档

`baseline-src.tar.gz` 由以下命令生成，归档对象为自然版本基准提交中的生产源码、测试、项目配置与说明：

```bash
git archive --format=tar.gz -o analyze/baseline-src.tar.gz \
  7f15722c7163fc6c275d9675a599d22b6674dbc6 \
  src tests pyproject.toml README.md
```

用途：植入实验脚本（`tools/lab4/run_mutations.py`）需要固定基准的独立副本。若当前目录没有该提交的 Git 历史，可先解压本归档，再按脚本说明把 `src/` 等目录放入临时基准目录；不要用当前修复后的工作区代替基准。

归档 SHA-256 见 `docs/process/lab4/evidence-index.md`。
