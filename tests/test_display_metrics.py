from copy import deepcopy

import pytest

from tradingagents.web.display_metrics import financial_display


def data():
    return {'profile': {'currentPrice': 100, 'trailingEps': -10,
                        'currency': 'USD', 'financialCurrency': 'USD'},
            'statements': {'annual': {
                'income': {'periods': ['2025-12-31'], 'rows': [
                    {'name': 'Net Income', 'values': [-20]}]},
                'balance': {'periods': ['2025-12-31', '2024-12-31'], 'rows': [
                    {'name': 'Stockholders Equity', 'values': [100, 60]}]}}}}


def test_negative_pe_and_roe_are_displayed_without_mutating_source():
    company = data()
    before = deepcopy(company)
    d = financial_display(company)
    assert d['pe']['value'] == -10
    assert d['roe']['value'] == -.25
    assert '2025-12-31' in d['roe']['note']
    assert company == before


def test_double_negative_roe_retains_sign_and_explains_negative_equity():
    company = data()
    company['statements']['annual']['balance']['rows'][0]['values'] = [-100, -60]
    d = financial_display(company)
    assert d['roe']['value'] == .25
    assert '正ROE也不代表盈利' in d['roe']['note']


@pytest.mark.parametrize('eps,currency', [(0, 'USD'), (None, 'USD'), (-10, 'HKD')])
def test_pe_does_not_divide_by_zero_or_mix_currencies(eps, currency):
    company = data()
    company['profile'].update(trailingEps=eps, currency=currency)
    assert financial_display(company)['pe']['value'] is None


def test_zero_average_equity_is_not_filled_or_divided():
    company = data()
    company['statements']['annual']['balance']['rows'][0]['values'] = [-60, 60]
    assert financial_display(company)['roe']['value'] is None


def test_vendor_negative_values_are_preserved():
    company = data()
    company['profile'].update(trailingPE=-12, returnOnEquity=-.5)
    d = financial_display(company)
    assert d['pe']['value'] == -12 and d['roe']['value'] == -.5


def test_missing_filing_details_do_not_claim_all_sec_filings_are_absent():
    from tradingagents.dataflows.vendors.sec_edgar import missing_filing_reasons

    reasons = missing_filing_reasons({'cik': '123', 'documents': []}, 'ANT', '2026-12-03')
    assert '2026-12-03' in reasons[0] and '123' in reasons[0]
    assert 'S-1' in reasons[1] and '不代表' in reasons[1]
    assert 'Yahoo' in reasons[2]


def test_new_valuation_with_no_eligible_filings_returns_specific_reasons(monkeypatch, tmp_path):
    from tradingagents.web import automatic_valuation as av

    monkeypatch.setattr(av, 'get_filing_documents', lambda *_: {
        'cik': '123', 'documents': [], 'note': '原文包含附注和经营披露'})
    docs, gaps = av.collect({'ticker': 'ANT', 'date': '2026-12-03'}, tmp_path)
    assert docs == [] and len(gaps) == 3
    assert '未找到可用于估值的原始定期报告' in gaps[0]


def test_existing_job_gets_display_fallback_and_detailed_reason_without_rewriting_archive(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from tradingagents.web import server

    company = data()
    company['filings'] = {'source': 'SEC EDGAR', 'cik': '123', 'documents': []}
    job = {'id': 'ant', 'ticker': 'ANT', 'date': '2026-12-03', 'status': 'completed',
           'data': company, 'reports': {}, 'automatic_valuation': {
               'status': 'needs_review', 'gaps': ['原文包含附注和经营披露；按观察日前披露过滤。']}}
    before = deepcopy(job)
    monkeypatch.setattr(server, 'STORE', tmp_path)
    monkeypatch.setattr(server, 'JOBS', {'ant': job})
    responses = []
    handler = object.__new__(server.Handler)
    handler.path = '/api/jobs/ant'
    handler.headers = {'Host': '127.0.0.1:8765'}
    handler.server = SimpleNamespace(server_port=8765)
    handler.send = lambda payload, status=200: responses.append((status, payload))
    handler.do_GET()
    status, result = responses[0]
    assert status == 200 and result['display_metrics']['pe']['value'] == -10
    assert 'SEC CIK 123' in result['automatic_valuation']['gaps'][0]
    assert job == before
