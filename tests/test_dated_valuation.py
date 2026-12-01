import json
from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace

import pytest

from tradingagents.dataflows.point_in_time import VERSION, digest, snapshot_digest
from tradingagents.web import server


def snapshot(job):
    docs = [{'filed': '2025-08-01', 'period': '2025-06-30'}]
    value = {'id': job['id'], 'as_of_date': job['date'], 'peers': [],
             'company': {'symbol': job['ticker'], 'profile': {}, 'filings': {'documents': docs}},
             'point_in_time': {'version': VERSION, 'evidence_digest': digest(docs), 'facts': [],
                               'quote': {'price': 100, 'date': '2025-10-14', 'currency': 'USD'}}}
    value['point_in_time']['snapshot_digest'] = snapshot_digest(value)
    return value


@pytest.fixture
def environment(monkeypatch, tmp_path):
    job = {'id': 'source', 'ticker': 'META', 'date': '2026-12-01', 'status': 'completed',
           'reports': dict.fromkeys(('fundamentals_report', 'operating_report', 'metrics_report'), 'Original research'),
           'rating': 'HOLD', 'research_snapshot': {'frozen': 'original'}}
    monkeypatch.setattr(server, 'JOBS', {'source': job})
    monkeypatch.setattr(server, 'STORE', tmp_path)
    monkeypatch.setattr(server, 'today', lambda: '2026-12-01')
    monkeypatch.setattr(server, 'run_job', lambda *_: pytest.fail('Research must never run from valuation'))
    submitted = []
    monkeypatch.setattr(server, 'submit_work', lambda *args: submitted.append(args))
    return job, submitted, tmp_path


def test_same_date_queues_only_existing_valuation(environment):
    job, submitted, _ = environment
    original = deepcopy(job)
    response = server.queue_dated_valuation('source', 'META', job['date'])
    assert response['id'] == 'source'
    assert submitted == [(server.run_automatic_valuation, 'source')]
    for key in ('reports', 'rating', 'research_snapshot'):
        assert server.JOBS['source'][key] == original[key]


def test_new_date_builds_independent_record_without_copying_later_reports(environment):
    job, submitted, _ = environment
    original = deepcopy(job)
    response = server.queue_dated_valuation('source', 'META', '2025-10-15')
    record = server.JOBS[response['id']]
    assert record['record_type'] == 'valuation_only' and record['reports'] == {}
    assert 'research_snapshot' not in record and 'rating' not in record
    assert submitted == [(server.run_dated_valuation, response['id'])]
    assert server.JOBS['source'] == original
    assert server.queue_dated_valuation('source', 'META', '2025-10-15')['id'] == response['id']
    assert len(submitted) == 1
    with pytest.raises(ValueError):
        server.queue_dated_valuation('source', 'META', '2027-10-15')


def test_preparation_and_valuation_never_construct_research_reports(environment, monkeypatch):
    from tradingagents.web import automatic_valuation, point_in_time
    original, _, _ = environment
    original = deepcopy(original)
    response = server.queue_dated_valuation('source', 'META', '2025-10-15')
    identifier = response['id']
    monkeypatch.setattr(point_in_time, 'build_snapshot', lambda job, folder: snapshot(job))
    seen = []

    def generate(job, folder, progress):
        assert job['reports'] == {} and job['date'] == '2025-10-15'
        assert job['research_snapshot']['point_in_time']['quote']['date'] < job['date']
        seen.append(job)
        return {'status': 'needs_review', 'gaps': ['Test evidence gap']}

    monkeypatch.setattr(automatic_valuation, 'generate', generate)
    server.run_dated_valuation(identifier)
    assert len(seen) == 1
    assert server.JOBS[identifier]['reports'] == {}
    assert server.JOBS[identifier]['automatic_valuation']['status'] == 'needs_review'
    assert server.JOBS['source'] == original


def test_valuation_only_generator_requires_sealed_cutoff_but_not_research_reports(environment, monkeypatch, tmp_path):
    from tradingagents.web import automatic_valuation, point_in_time
    response = server.queue_dated_valuation('source', 'META', '2025-10-15')
    job = server.JOBS[response['id']]
    job['research_snapshot'] = snapshot(job)
    monkeypatch.setattr(point_in_time, 'archived_documents', lambda job: ([], ['Source unavailable']))
    monkeypatch.setattr(automatic_valuation, 'collect', lambda *_: pytest.fail('Cannot fetch today sources'))
    result = automatic_valuation.generate(job, tmp_path)
    assert result['status'] == 'needs_review'
    job['reports'] = {'operating_report': 'Later report must not be introduced'}
    with pytest.raises(ValueError, match='不能携带研究报告'):
        automatic_valuation.generate(job, tmp_path)


def test_api_date_update_is_separate_from_new_research(environment, monkeypatch):
    calls = []
    monkeypatch.setattr(server, 'queue_dated_valuation', lambda *args: calls.append(args) or {'id': 'source', 'status': 'queued'})
    monkeypatch.setattr(server, 'queue_research', lambda *_: pytest.fail('Full research endpoint used'))
    payload = json.dumps({'ticker': 'META', 'date': '2025-10-15'}).encode()
    handler = object.__new__(server.Handler)
    handler.path = '/api/jobs/source/dated-valuation'
    handler.headers = {'Host': '127.0.0.1:8765', 'Content-Type': 'application/json', 'Content-Length': str(len(payload))}
    handler.server = SimpleNamespace(server_port=8765)
    handler.rfile = BytesIO(payload)
    sent = []
    handler.send = lambda value, status=200: sent.append((value, status))
    handler.do_POST()
    assert calls == [('source', 'META', '2025-10-15')]
    assert sent[0][1] == 202
