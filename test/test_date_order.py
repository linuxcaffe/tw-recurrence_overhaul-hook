"""An instance's dates are in an order Taskwarrior 2.7 accepts.

2.7's `add` refuses a wait after due, scheduled or until, and an until before due or scheduled.
Templates saved by older versions can compute such dates: their instances must still appear.
"""
import pytest

from conftest import OFF


def late(tw, *offsets):
    """A template as an older version may have left it, its first instance done"""
    tw('add', 'late', 'r:1w', 'due:2030-01-07')
    tw(*OFF, 'status:recurring', 'modify', *offsets)
    out = tw('rtemplate.any:', 'done')
    assert 'Traceback' not in out and 'recurrence instance #2' in out
    [inst] = tw.instances('late')
    assert inst['rindex'] == '2' and inst['due'].startswith('20300114')
    return inst, out


def test_a_wait_after_due_is_left_out(tw):
    inst, out = late(tw, 'rwait:due+1731600s')
    assert 'wait' not in inst
    assert 'without its wait date' in out and 'rwait' in out


def test_an_until_before_due_is_left_out(tw):
    inst, out = late(tw, 'runtil:due-3d')
    assert 'until' not in inst
    assert 'without its until date' in out


def test_a_wait_after_scheduled_is_left_out(tw):
    inst, out = late(tw, 'rwait:due-1d', 'rscheduled:due-3d')
    assert 'wait' not in inst and 'scheduled' in inst


@pytest.mark.parametrize('wait', ['due-2d', 'someday'])
def test_good_dates_are_kept(tw, wait):
    inst, out = late(tw, f'rwait:{wait}', 'rscheduled:due-1d', 'runtil:due+5d')
    assert {'wait', 'scheduled', 'until'} <= set(inst)
    assert 'without' not in out
