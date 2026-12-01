"""Date-specific valuation preparation; never constructs a research graph."""
import uuid
from copy import deepcopy
from datetime import date, datetime


def queue(source_id, ticker, day, *, jobs, lock, persist, submit, queue_existing, today):
    if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day or day > today:
        raise ValueError('请选择不晚于今天的有效观察日期')
    with lock:
        source = jobs.get(source_id)
        if source is None:
            raise ValueError('来源研究不存在')
        origin = source.get('source_job_id', source_id) if source.get('record_type') == 'valuation_only' else source_id
        if (source['ticker'] == ticker and source['date'] == day and source.get('status') == 'completed'
                and not source.get('historical_context')
                and (source.get('record_type') == 'valuation_only' or all(
                    source.get('reports', {}).get(k) for k in ('fundamentals_report', 'operating_report', 'metrics_report')))):
            existing = source_id
        else:
            existing = next((j['id'] for j in jobs.values()
                             if j.get('record_type') == 'valuation_only' and j['ticker'] == ticker
                             and j['date'] == day and j.get('source_job_id') == origin
                             and j.get('library_state', 'active') != 'trash'), None)
        if existing is None:
            if ticker.endswith(('.HK', '.SS', '.SZ')):
                raise ValueError('该市场尚未接入完整历史原始披露；不能用今日资料代替所选日期估值')
            identifier = uuid.uuid4().hex
            job = {'id': identifier, 'ticker': ticker, 'date': day,
                   'created_at': datetime.now().astimezone().isoformat(),
                   'status': 'completed', 'record_type': 'valuation_only', 'source_job_id': origin,
                   'peers': [], 'reports': {}, 'phase': '仅估值记录，未生成公司研究报告',
                   'automatic_valuation': {'status': 'queued', 'phase': '等待准备观察日估值资料'}}
            persist(job)
            jobs[identifier] = job
        else:
            identifier = existing
    if existing is not None:
        return queue_existing(identifier)
    submit(identifier)
    return {'id': identifier, 'status': 'queued'}


def prepare(job, store):
    """Build fresh pre-cutoff facts without copying a later research report."""
    from tradingagents.dataflows.point_in_time import validate_snapshot
    from tradingagents.dataflows.research_store import ResearchStore
    from tradingagents.web.point_in_time import build_snapshot

    if job.get('record_type') != 'valuation_only' or job.get('reports'):
        raise ValueError('仅估值任务不能生成或携带研究报告')
    snapshot = job.get('research_snapshot')
    folder = store / 'historical-research' / job['id']
    if snapshot is None:
        snapshot = build_snapshot(job, folder)
    validate_snapshot(snapshot, job['ticker'], job['date'])
    digest = ResearchStore(store / 'research.sqlite3').archive_snapshot(snapshot)
    return {'research_snapshot': deepcopy(snapshot), 'snapshot_digest': digest,
            'data': deepcopy(snapshot['company']), 'pit_source_folder': str(folder)}
