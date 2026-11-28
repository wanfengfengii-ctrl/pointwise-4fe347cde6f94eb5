from html import escape
from urllib.parse import urlencode


ZONE_NAMES = {'left': '左区', 'right': '右区'}


def page(title, body):
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(title)}</title>'
            '<style>body{font:1rem system-ui;margin:3rem auto;max-width:42rem;padding:0 1rem;'
            'color:#242021;background:#faf6ee}h1,h2{line-height:1.2}section{margin:1.5rem 0}'
            'form{margin:.6rem 0}button{font:inherit;padding:.5rem .8rem}a{color:#763524}</style>'
            f'<main><h1>{escape(title)}</h1>{body}</main></html>')


def sheet_link(paper_id):
    url = escape('/sheet?' + urlencode({'paper_id': paper_id}), quote=True)
    return f'<p><a href="{url}">返回当前工作纸</a></p>'


def render_receipt(receipt):
    zone = ZONE_NAMES[receipt.zone]
    if receipt.action == 'abandon':
        state, message = 'abandoned', f'已放弃 {zone}底曝'
    else:
        stage = '底曝' if receipt.action == 'base' else '补光'
        state = 'exposed'
        message = f'已曝光 第 {receipt.sequence} 笔，{zone}{stage} {receipt.grids} 格'
    op = escape(receipt.operation_id, quote=True)
    link = escape('/receipt?' + urlencode({'operation_id': receipt.operation_id}), quote=True)
    return f'<p><output data-state="{state}" data-operation="{op}">{escape(message)}</output> <a href="{link}">原回执</a></p>'


def render_action_result(receipt=None, problem=None, paper_id=None):
    if problem is not None:
        code = escape(problem.code, quote=True)
        body = f'<p role="alert" data-code="{code}">{escape(str(problem))}</p>'
        return page('操作未完成', body + (sheet_link(paper_id) if paper_id else ''))
    return page('操作回执', render_receipt(receipt) + sheet_link(receipt.paper_id))
