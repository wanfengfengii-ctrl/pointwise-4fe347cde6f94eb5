from dataclasses import dataclass
from html import escape

from darkroom_http import Problem, fields, key
from recipe.dose import validate_zone


@dataclass(frozen=True)
class ActionForm:
    paper_id: str
    operation_id: str
    action: str
    zone: str
    source: str = ''


def parse_action_form(raw):
    try:
        values = fields(raw.decode('utf-8'))
    except UnicodeError as error:
        raise Problem(400, 'invalid_form', '表单编码无效') from error
    if values.keys() != {'paper_id', 'operation_id', 'action', 'zone', 'source'}:
        raise Problem(400, 'invalid_form', '表单须含试纸、操作号、动作、区与出处字段')
    paper_id = key(values['paper_id'], 'paper_id')
    operation_id, action, source = values['operation_id'], values['action'], values['source']
    zone = validate_zone(values['zone'])
    if not operation_id or len(operation_id) > 160 or action not in ('base', 'supplement', 'abandon'):
        raise Problem(400, 'invalid_form', '操作号或动作无效')
    if len(source) > 80 or (not source and action == 'supplement') or (source and action != 'supplement'):
        raise Problem(400, 'invalid_form', '出处与动作不符')
    return ActionForm(paper_id, operation_id, action, zone, source)


def render_action_form(form, label):
    values = {'paper_id': form.paper_id, 'operation_id': form.operation_id, 'action': form.action,
              'zone': form.zone, 'source': form.source}
    items = ''.join(f'<input type="hidden" name="{name}" value="{escape(value, quote=True)}">'
                    for name, value in values.items())
    return f'<form method="post" action="/action">{items}<button>{escape(label)}</button></form>'
