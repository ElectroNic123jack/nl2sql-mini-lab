"""Optional DeepSeek SQL generation through LangChain, separate from execution."""

import os
import re

from .database import DATA_DIR


def build_messages(question: str, strategy: str) -> list[tuple[str, str]]:
    if strategy not in ("schema", "business"):
        raise ValueError("strategy must be schema or business")
    instructions = (
        "你是 SQLite SQL 生成器。根据下面的数据库结构回答用户问题。"
        "只输出一条 SELECT 或 WITH...SELECT SQL，不要 Markdown 和解释。"
        "禁止写入或改动数据库。只使用已知表和字段。"
        "所有金额返回整数分，不换算成元。只输出问题所要求的列；列的顺序遵循问题描述。"
        "需要时使用 JOIN；总额没有记录时使用 COALESCE 返回 0。\n\n"
    )
    instructions += "数据库结构：\n" + (DATA_DIR / "schema.sql").read_text(encoding="utf-8")
    if strategy == "business":
        instructions += "\n业务口径：\n" + (DATA_DIR / "metrics.md").read_text(encoding="utf-8")
    return [("system", instructions), ("human", question)]


def extract_sql(content: str) -> str:
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Model returned no SQL text.")
    content = content.strip()
    match = re.fullmatch(r"```(?:sql)?\s*(.*?)\s*```", content, flags=re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else content


def generate_sql(question: str, strategy: str) -> str:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise ValueError("DEEPSEEK_API_KEY is not configured. See README for local .env setup.")
    try:
        from langchain_deepseek import ChatDeepSeek
    except ImportError:
        raise ValueError('Install the optional model dependencies: pip install -e ".[model]"') from None
    try:
        model = ChatDeepSeek(
            api_key=key,
            api_base=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            model=os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"),
            temperature=0,
            max_tokens=1200,
            timeout=30,
            max_retries=0,
            extra_body={"thinking": {"type": "disabled"}},
        )
        response = model.invoke(build_messages(question, strategy))
    except Exception as error:
        # Provider error bodies can contain credentials or prompts. Report only the type.
        raise ValueError(f"DeepSeek request failed ({type(error).__name__}). Check API settings or account status.") from None
    return extract_sql(response.content)
