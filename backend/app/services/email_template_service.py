from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / 'templates' / 'emails'

_jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(enabled_extensions=('html', 'xml'), default_for_string=True),
)

_plain_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=False,
)


def render_email_template(template_base: str, context: dict) -> tuple[str, str]:
    """
    Render matched HTML (strictly autoescaped) and plain-text email templates.
    Returns (text_body, html_body).
    """
    safe_context = {**context}
    html_tpl = _jinja_env.get_template(f'{template_base}.html')
    txt_tpl = _plain_env.get_template(f'{template_base}.txt')
    return txt_tpl.render(**safe_context), html_tpl.render(**safe_context)
