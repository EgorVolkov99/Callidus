from jinja2 import Environment, FileSystemLoader, ChainableUndefined
from pathlib import Path
from engine.utils.sanitizer import sanitize_latex_string


def get_latex_env(templates_dir: Path) -> Environment:
    """Среда Jinja2 с синтаксисом под LaTeX."""
    env = Environment(
        undefined=ChainableUndefined,
        loader=FileSystemLoader(str(templates_dir)),
        variable_start_string="\\VAR{",
        variable_end_string="}",
        block_start_string="\\BLOCK{",
        block_end_string="}",
        comment_start_string="\\COMMENT{",
        comment_end_string="}",
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["latex"] = sanitize_latex_string
    return env


def get_word_env(templates_dir: Path | None = None) -> Environment:
    """Среда Jinja2 для docxtpl с безопасным доступом к вложенным ключам."""
    kwargs = {"undefined": ChainableUndefined}
    if templates_dir is not None:
        kwargs["loader"] = FileSystemLoader(str(templates_dir))
    return Environment(**kwargs)