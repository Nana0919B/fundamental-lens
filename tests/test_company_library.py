from copy import deepcopy

from tradingagents.web.company_library import companies, history


def job(id, day, status='completed', ticker='AAPL', **extra):
    return dict(id=id, ticker=ticker, date=day, status=status, created_at='2026-11-30', **extra)


def test_latest_observation_not_latest_creation_and_completed_version_order():
    rows = [job('old', '2025-10-01'), job('latest', '2026-11-28', completed_at='2026-11-28T20:00'),
            job('retry', '2026-11-28', completed_at='2026-11-28T22:00'),
            job('pending', '2026-11-30', status='running'), job('failed', '2026-11-29', status='failed')]
    original = deepcopy(rows)
    result = companies(rows)
    assert len(result) == 1 and result[0]['id'] == 'retry'
    assert result[0]['research_count'] == 5
    assert result[0]['tasks'][0]['id'] == 'pending'
    assert len(history(rows, 'aapl')) == 5
    assert rows == original


def test_market_aliases_archives_and_distinct_share_classes():
    rows = [job('hk1', '2025-10-01', ticker='00700.HK'), job('hk2', '2026-11-28', ticker='0700.HK', library_state='archived'),
            job('trash', '2026-11-30', ticker='0700.HK', library_state='trash'),
            job('a', '2026-11-28', ticker='GOOGL'), job('c', '2026-11-28', ticker='GOOG')]
    result = companies(rows)
    assert len(result) == 3
    hk = next(j for j in result if j['company_key'] == '0700.HK')
    assert hk['id'] == 'hk2' and hk['research_count'] == 2
    assert len(history(rows, '700.HK')) == 2


def test_company_without_completed_result_exposes_latest_task():
    result = companies([job('first', '2025-10-01', 'failed'), job('new', '2026-11-28', 'queued')])
    assert result[0]['id'] == 'new'


def test_valuation_only_does_not_replace_latest_research_navigation():
    rows = [job('research', '2025-10-15'), job('estimate', '2026-11-28', record_type='valuation_only')]
    assert companies(rows)[0]['id'] == 'research'
    assert len(history(rows, 'AAPL')) == 1
    assert len(history(rows, 'AAPL', include_valuations=True)) == 2
