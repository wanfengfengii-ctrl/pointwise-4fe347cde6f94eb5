from html import escape

from bench.claim import claim_paper
from bench.disposition import observe_amendment, read_choice_state
from bench.receipts import read_receipt
from worksheet.actions import ZONE_NAMES, available_actions
from worksheet.forms import render_action_form
from worksheet.result import page, render_receipt


CHOICE_TEXT = {'available': '可执行', 'abandoned': '已放弃', 'exposed': '已曝光',
               'closed': '底曝已完成', 'unavailable': '当前配方不可选'}
AMENDMENT_TEXT = {'pending': '改签待核', 'approved': '改签已签出', 'rejected': '改签已拒绝',
                  'original': '原发行配方'}


def show_sheet(journal, context):
    with journal.write_transaction() as db:
        claim = claim_paper(db, journal, context)
        observe_amendment(db, journal, context)
        choices = read_choice_state(db, journal, context)
        actions = available_actions(db, journal, claim, context, choices)
        operations = [claim.base_operation, claim.supplement_operation]
        operations.extend(claim.operation_for('abandon', choice.zone) for choice in choices
                          if choice.status == 'abandoned')
        receipts = [read_receipt(db, journal, op) for op in operations]
    limits = context['recipe']['limits']
    amendment = context.get('amendment')
    state = amendment['state'] if amendment is not None else 'original'
    choices_html = ''.join(
        f'<li data-zone="{choice.zone}" data-choice-state="{choice.status}">'
        f'{ZONE_NAMES[choice.zone]} · {CHOICE_TEXT[choice.status]}</li>' for choice in choices)
    actions_html = ''.join(render_action_form(action.form, action.label) for action in actions)
    receipt_html = ''.join(render_receipt(receipt) for receipt in receipts if receipt is not None)
    body = (f'<p>试纸 {escape(claim.paper_id)} · 左区上限 {limits["left"]} 格 · 右区上限 {limits["right"]} 格</p>'
            f'<p data-amendment-state="{state}">{AMENDMENT_TEXT[state]}</p>'
            f'<section><h2>底曝选择</h2><ul>{choices_html}</ul>{actions_html}</section>')
    if receipt_html:
        body += f'<section><h2>已办回执</h2>{receipt_html}</section>'
    return page('暗房工作纸', body)
