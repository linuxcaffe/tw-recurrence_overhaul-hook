"""recur_rule.txt: the dates and messages that this hook and Taskwarrior 2.7 (src/RecurRule.cpp) share.
The same file is in both repos; make_recur_table.py writes it.

    python3 -m pytest -q test/test_rule_table.py
"""
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_recur_table as T  # noqa: E402

LINES = [l.split('\t') for l in (HERE / 'recur_rule.txt').read_text().split('\n') if l]


@pytest.fixture
def zone():
    before = os.environ.get('TZ')

    def use(name):
        os.environ['TZ'] = name
        time.tzset()
    yield use
    use(before or 'America/Toronto')


@pytest.mark.parametrize('name', T.ZONES)
def test_the_table(zone, name):
    zone(name)
    mine = [l for l in LINES if l[0] == name]
    assert len(mine) > 500
    wrong = [(l, got) for l in mine
             for got in [T.result(l[1], T.EPOCH + timedelta(seconds=int(l[2])), int(l[3]), l[4])] if got != l[5]]
    assert wrong == []


def test_a_time_that_does_not_exist_is_an_hour_later(zone):
    """2:30 on Mar 14 2027, Toronto. Python before 3.12 said 1:30: two stations, two times"""
    zone('America/Toronto')
    from recurrence_common_hook import add_local, parse_date
    day_before = parse_date('20270313T073000Z')
    assert add_local(day_before, timedelta(days=1)) == parse_date('20270314T073000Z')      # 3:30 EDT
    assert add_local(day_before, timedelta(days=2)) == parse_date('20270315T063000Z')      # 2:30 EDT


def test_brackets_without_end_are_refused():
    assert T.result('nth', T.EPOCH, 1, '(' * 5000) == 'E100 too many brackets'


def test_midnight_that_does_not_exist_stays_on_its_day(zone):
    """Havana's clocks go from 0:00 to 1:00: due midnight must not become the evening before"""
    zone('America/Havana')
    from recurrence_common_hook import add_local, parse_date
    assert add_local(parse_date('20260307T050000Z'), timedelta(days=1)) == parse_date('20260308T050000Z')
