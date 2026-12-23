"""Editing a template's dates: a moved date restarts the count, wait: replaces rwait, and the
dates are checked against each other, as an instance would get them."""
import pytest

from conftest import BUILTIN

TEMPLATE = 'status:recurring'


def series(tw, *args, done=0):
    tw('add', 'x', 'r:1mo', *args)
    for _ in range(done):
        [inst] = tw.instances('x')
        tw(inst['uuid'], 'done')
    return tw.template('x')


def one(tw):
    [inst] = tw.instances('x')
    return inst


# ── a moved date restarts the count ───────────────────────────────────────────

def test_moving_due_restarts_the_count(tw):
    """Before: #4 stayed #4, so the next one came three months after the new date"""
    series(tw, 'due:2030-01-07', 'wait:due-7d', done=3)
    assert one(tw)['rindex'] == '4'
    out = tw(TEMPLATE, 'modify', 'due:2030-06-11')
    assert 'restarts at #1' in out and 'WARNING' not in out
    assert tw.template('x')['rlast'] == '1'
    inst = one(tw)
    assert (inst['rindex'], inst['due'][:8], inst['wait'][:8]) == ('1', '20300611', '20300604')
    tw(inst['uuid'], 'done')
    inst = one(tw)
    assert (inst['rindex'], inst['due'][:8]) == ('2', '20300711')


def test_the_instance_gets_the_date_as_stored(tw):
    """Hooks that run after this one (time-defaults) may give the template's date a time"""
    series(tw, 'due:2030-01-07', 'wait:due-7d', done=1)
    hook = tw.dir / 'hooks' / 'on-modify_zz-time.py'
    hook.write_text("""#!/usr/bin/env python3
import json, sys
task = json.loads(sys.stdin.read().splitlines()[1])
task['due'] = task['due'][:8] + 'T230000Z'
print(json.dumps(task))
""")
    hook.chmod(0o755)
    tw(TEMPLATE, 'modify', 'due:2030-06-11')
    inst = one(tw)
    assert tw.template('x')['due'] == inst['due'] == '20300611T230000Z'
    assert inst['wait'] == '20300604T230000Z'


def test_moving_scheduled_restarts_a_chain(tw):
    tw('add', 'x', 'ty:c', 'r:3d', 'scheduled:2030-01-07')
    tw(one(tw)['uuid'], 'done')
    tw(TEMPLATE, 'modify', 'scheduled:2030-06-11')
    inst = one(tw)
    assert (inst['rindex'], inst['scheduled'][:8]) == ('1', '20300611')
    assert tw.template('x')['rlast'] == '1'


def test_an_explicit_rlast_wins(tw):
    series(tw, 'due:2030-01-07', done=3)
    tw(TEMPLATE, 'modify', 'due:2030-06-11', 'rlast:2')
    inst = one(tw)
    assert (inst['rindex'], inst['due'][:8]) == ('2', '20300711')


def test_other_edits_keep_the_count(tw):
    series(tw, 'due:2030-01-07', done=3)
    for edit in ('pri:H', 'rwait:due-2d', 'due:2030-01-07', 'scheduled:2030-01-05'):
        out = tw(TEMPLATE, 'modify', edit)
        assert 'restarts' not in out
    inst = one(tw)
    assert (inst['rindex'], inst['due'][:8]) == ('4', '20300407')


# ── a changed period starts from the open instance ────────────────────────────

def test_changing_the_period_starts_from_the_open_instance(tw):
    """Before: a daily #4 became the monthly #4, three months after the first date"""
    tw('add', 'x', 'r:1d', 'due:2030-01-07', 'wait:due-7d')
    for _ in range(3):
        tw(one(tw)['uuid'], 'done')
    out = tw(TEMPLATE, 'modify', 'r:1mo')
    assert 'restarts at #1' in out
    inst, t = one(tw), tw.template('x')
    assert (inst['rindex'], inst['due'][:8], inst['wait'][:8]) == ('1', '20300110', '20300103')
    assert (t['rlast'], t['due'][:8]) == ('1', '20300110')
    tw(inst['uuid'], 'done')
    assert (one(tw)['rindex'], one(tw)['due'][:8]) == ('2', '20300210')


def test_a_chain_made_periodic_starts_from_the_open_instance(tw):
    tw('add', 'x', 'ty:c', 'r:1w', 'due:2020-01-07')
    tw(one(tw)['uuid'], 'done')
    due = one(tw)['due']
    tw(TEMPLATE, 'modify', 'ty:p')
    assert (one(tw)['rindex'], one(tw)['due'], tw.template('x')['due']) == ('1', due, due)


def test_a_position_rule_starts_at_its_first_date(tw):
    series(tw, 'due:2030-01-07', done=3)
    tw(TEMPLATE, 'modify', 'r:m:2tue')
    assert (one(tw)['rindex'], one(tw)['due'][:8]) == ('1', '20300409')


@pytest.mark.parametrize('r', ['monthly', 'P1M', '1mo'])
def test_the_same_period_changes_nothing(tw, r):
    """#2 of a series from the 31st is on Feb 28: it's still a series from the 31st"""
    series(tw, 'due:2030-01-31', done=1)
    out = tw(TEMPLATE, 'modify', f'r:{r}', 'pri:H')
    assert 'restarts' not in out
    assert (one(tw)['rindex'], tw.template('x')['due'][:8]) == ('2', '20300131')


def test_a_chain_keeps_its_count(tw):
    """Its next date comes from the completion, whatever the number"""
    tw('add', 'x', 'ty:c', 'r:1w', 'due:2020-01-07')
    tw(one(tw)['uuid'], 'done')
    due = one(tw)['due']
    tw(TEMPLATE, 'modify', 'r:3d')
    assert (one(tw)['rindex'], one(tw)['due']) == ('2', due)


def test_period_and_rlast_together(tw):
    """rlast in the same command: that number, counted from the template's date"""
    series(tw, 'due:2030-01-07', done=3)
    tw(TEMPLATE, 'modify', 'r:1w', 'rlast:2')
    assert (one(tw)['rindex'], one(tw)['due'][:8]) == ('2', '20300114')


# ── wait:, scheduled: and until: replace what the template had ────────────────

@pytest.mark.parametrize('typed, field, old, new', [
    ('wait:due-10d', 'rwait', 'due-604800s', 'due-864000s'),
    ('wait:someday', 'rwait', 'due-604800s', 'someday'),
    ('until:due+10d', 'runtil', 'due+604800s', 'due+864000s'),
    ('scheduled:due-3d', 'rscheduled', 'due-172800s', 'due-259200s')])
def test_a_typed_date_replaces_the_offset(tw, typed, field, old, new):
    """Before: dropped without a word when the template had an offset already"""
    t = series(tw, 'due:2030-01-07', 'wait:due-7d', 'scheduled:due-2d', 'until:due+7d')
    if BUILTIN:                         # 2.7 keeps an offset as typed; a hook gets it computed
        old = {'rwait': 'due-7d', 'rscheduled': 'due-2d', 'runtil': 'due+7d'}[field]
        new = typed.split(':')[1]
    assert t[field] == old
    tw(TEMPLATE, 'modify', typed)
    t = tw.template('x')
    assert t[field] == new and field[1:] not in t
    plain = field[1:]
    if new != 'someday':
        assert one(tw)[plain][:8] == {'rwait': '20291228', 'runtil': '20300117', 'rscheduled': '20300104'}[field]


def test_a_typed_date_and_offset_together(tw):
    """The template's own field is the more exact one"""
    series(tw, 'due:2030-01-07', 'wait:due-7d')
    tw(TEMPLATE, 'modify', 'wait:due-10d', 'rwait:due-1mo')
    assert tw.template('x')['rwait'] == 'due-1mo'


# ── the dates are in order ────────────────────────────────────────────────────

@pytest.mark.parametrize('dates', [
    ('rscheduled:due-5d', 'rwait:due-2d'),          # wait after scheduled
    ('rscheduled:due+5d', 'runtil:due+2d'),         # until before scheduled
])
def test_offsets_out_of_order_are_refused(tw, dates):
    out = tw('add', 'x', 'r:1mo', 'due:2030-01-07', *dates)
    assert 'would be after' in out and tw.export(TEMPLATE) == []
    series(tw, 'due:2030-01-07')
    out = tw(TEMPLATE, 'modify', *dates)
    assert 'would be after' in out and 'rscheduled' not in tw.template('x')


def test_offsets_in_order_are_fine(tw):
    out = tw('add', 'x', 'r:1mo', 'due:2030-01-07', 'rwait:due-5d', 'rscheduled:due-2d', 'runtil:due+3d')
    assert 'ERROR' not in out
    out = tw(TEMPLATE, 'modify', 'rscheduled:due+1d')      # after due: odd, allowed
    assert 'ERROR' not in out and tw.template('x')['rscheduled'] == 'due+1d'
