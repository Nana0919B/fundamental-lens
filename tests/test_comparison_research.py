from copy import deepcopy

from tradingagents.web import server


def test_comparison_creates_new_research_with_peers_without_mutating_source(monkeypatch, tmp_path):
    original = {'id': 'original', 'ticker': 'AAPL', 'date': '2026-11-30', 'status': 'completed',
                'research_snapshot': {'company': {'symbol': 'AAPL'}}, 'reports': {'original': 'frozen'}}
    before = deepcopy(original)
    monkeypatch.setattr(server, 'JOBS', {'original': original})
    monkeypatch.setattr(server, 'STORE', tmp_path)
    monkeypatch.setattr(server, 'today', lambda: '2026-11-30')
    queued = []
    monkeypatch.setattr(server, 'submit_work', lambda *args: queued.append(args))
    result = server.queue_research('AAPL', ['MSFT', 'GOOGL'], '2026-11-30')
    assert result['id'] != 'original'
    assert server.JOBS[result['id']]['peers'] == ['MSFT', 'GOOGL']
    assert queued == [(server.run_job, result['id'])]
    assert original == before
