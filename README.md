# NL2SQL Mini Lab

[![Offline tests](https://github.com/ElectroNic123jack/nl2sql-mini-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/ElectroNic123jack/nl2sql-mini-lab/actions/workflows/tests.yml) · [中文评测集](nl2sql_lab/data/cases.json) · [业务口径](nl2sql_lab/data/metrics.md) · [验证记录](VERIFICATION.md)

**SQL 能跑，答案就对吗？** 这个小型中文 Text-to-SQL 项目用 8 笔模拟手机订单检验 10 个业务问题，覆盖重复计数、退款、跨月边界和空结果。支持离线评测已有 SQL，也可以用 DeepSeek 从中文问题生成 SQL。

## 30 秒复现一次误判

> 2026 年 11 月有多少笔已付款订单？

在仓库根目录运行 [这个小实验](examples/counterexample.py)。只用 Python 标准库，数据在内存中生成，无需安装依赖或配置密钥。

```sh
python examples/counterexample.py
```

| 同一笔订单 O8 的存储方式 | 关联后 COUNT(*) | 关联后 COUNT(DISTINCT order_id) | 直接数订单表 |
|---|---:|---:|---:|
| 两件商品分两行 | **6** | 5 | 5 |
| 两件商品合成一行套餐 | 5 | 5 | 5 |

两组数据的订单数和总价完全相同。如果只用第二组做评测，错误的查询也能通过。第一组保留了一笔多行订单，能让这个错误显现出来。

这个问题只需要订单表。省去明细关联，还能避免漏掉暂时没有明细的订单。

```sql
SELECT COUNT(*) AS paid_orders
FROM orders
WHERE status = 'paid'
  AND order_date >= '2026-11-01'
  AND order_date < '2026-12-01';
```

## 离线评测

在 Python 3.12 虚拟环境中运行以下命令。Windows 可用 `python -m venv .venv` 创建环境，再运行 `.\.venv\Scripts\Activate.ps1` 激活。

```sh
python -m pip install -e .
python -m nl2sql_lab init
python -m nl2sql_lab verify-reference
python -m nl2sql_lab evaluate-file examples/manual_predictions.json
```

`init` 只创建新库。再次使用同一个库时跳过这一步。可通过 `python -m nl2sql_lab --db runtime/other.sqlite init` 另建数据库。

**参考 SQL 核验通过 10/10。** 这一步核对参考查询与预先给定的答案，未调用模型。[人为构造的预测文件](examples/manual_predictions.json) 则用于检查评测器能否识别下列情况。

| 题号 | 样例表现 | 评测结果 |
|---|---|---|
| q01 | 各国净销售额正确，返回行顺序不同 | `correct` |
| q02 | 漏减 90,000 分退款，得到 780,000 分，正确值为 690,000 分 | `wrong_result` |
| q03 | 关联后多算一笔订单 | `wrong_result` |
| q04 | 引用了不存在的列 | `sql_error` |
| q05–q10 | 未提供 SQL | `missing` |

打开 `reports/file-evaluation.json` 查看每道题的 SQL、期望值、实际值或错误信息。金额统一用整数分。默认忽略行顺序和列名，保留重复行，列顺序必须一致。缺失和失败计入分母。结果匹配只对当前数据成立。

## 从中文问题生成 SQL

[模型适配器](nl2sql_lab/model.py) 通过 LangChain 向 DeepSeek 发送问题、表结构和可选的业务规则。每个问题生成一条 SQL。[查询模块](nl2sql_lab/database.py) 用 SQLGlot 检查语句，使用 SQLAlchemy 连接只读 SQLite，再用 Pandas 展示结果。模型无需接收整张订单表或参考答案。

```sh
python -m pip install -e ".[model,dev]"
```

复制 [.env.example](.env.example) 为本地 `.env`，填入 `DEEPSEEK_API_KEY`，按账号可用模型设置 `DEEPSEEK_MODEL`。请勿提交密钥。以下命令会使用 API 额度。

```sh
python -m nl2sql_lab ask "2026年11月各国净销售额是多少？返回国家和金额。"
python -m nl2sql_lab evaluate-live --strategy schema --limit 1 --report reports/schema.json
python -m nl2sql_lab evaluate-live --strategy business --limit 1 --report reports/business.json
```

`schema` 提供表结构和输出要求，`business` 额外提供指标定义。去掉 `--limit 1` 后每组运行 10 题。可逐题比较生成的 SQL 和执行结果。仓库尚未发布实际模型跑分。

## 测试与边界

```sh
python -m pytest -q
```

安装上面的 `model,dev` 依赖后即可离线测试。测试替换了模型的网络调用。查询默认最多返回 200 行，SQLite 进度回调检查 2 秒时限。此工具仅用于本地合成数据，不能充当面向公网的 SQL 沙箱。

## 参考与许可

项目由 Codex 辅助开发。代码和合成数据采用 [MIT 许可](LICENSE)。依赖库各自遵循原许可。

- [LangChain SQL Agent 教程](https://docs.langchain.com/oss/python/langchain/sql-agent) · [ChatDeepSeek 适配器](https://docs.langchain.com/oss/python/integrations/chat/deepseek) · [DeepSeek API 文档](https://api-docs.deepseek.com/zh-cn/)
- [SQLGlot](https://github.com/tobymao/sqlglot) · [SQLAlchemy](https://www.sqlalchemy.org/) · [Pandas](https://pandas.pydata.org/)
