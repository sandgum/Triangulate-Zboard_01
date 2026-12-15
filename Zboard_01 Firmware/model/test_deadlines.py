"""Offline regression tests for per-item deadlines and a busy Windows CSV."""
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from archive_fetch import save_csv,read_csv
from track_timeout import DeadlineWorker


def task():
    def work(n):
        time.sleep(n)
        return n
    return work


if __name__=='__main__':
    worker=DeadlineWorker(task)
    try:
        worker.start()
        try:
            worker.call(15,.2)
            raise AssertionError('Timeout missing')
        except TimeoutError:
            pass
        assert worker.call(0,5)==0
    finally:
        worker.close()
    print('Timed-out worker replaced and next item completed.')
    with TemporaryDirectory() as d:
        path=Path(d)/'verified.csv'
        original=Path.replace
        def locked(src,target):
            if target==path:
                raise PermissionError('open spreadsheet')
            return original(src,target)
        with patch.object(Path,'replace',locked):
            save_csv(path,['id'],[dict(id='1')])
        assert read_csv(path)==[dict(id='1')]
        save_csv(path,['id'],[dict(id='1'),dict(id='2')])
        assert len(read_csv(path))==2 and '2' in path.read_text()
        print('Locked CSV recovered without losing progress.')
