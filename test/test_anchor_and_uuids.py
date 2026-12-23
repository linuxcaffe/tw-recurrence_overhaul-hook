"""A series counts from the date it was made with, and its instances have the UUIDs that any
machine would give them. Shared with Taskwarrior 2.7's own recurrence (RECURRENCE_BUILTIN)."""
import uuid

import pytest

TEMPLATE = 'status:recurring'


def one(tw):
    [inst] = tw.instances('x')
    return inst


def dates(tw):
    return [one(tw)[f][:8] for f in ('wait', 'scheduled', 'due')]


# ── the anchor ────────────────────────────────────────────────────────────────

def test_due_given_later_is_as_far_from_scheduled(tw):
    """Before: every instance got the template's own due date"""
    tw('add', 'x', 'r:1w', 'scheduled:2030-01-07', 'rwait:sched-1d')
    tw(one(tw)['uuid'], 'done')
    tw(TEMPLATE, 'modify', 'due:2030-01-10')
    t = tw.template('x')
    assert (t['ranchor'], t['rwait'], one(tw)['rindex']) == ('sched', 'sched-1d', '2')
    assert dates(tw) == ['20300113', '20300114', '20300117']
    tw(one(tw)['uuid'], 'done')
    assert dates(tw) == ['20300120', '20300121', '20300124']


def test_due_goes_along_when_the_series_moves(tw):
    tw('add', 'x', 'r:1w', 'scheduled:2030-01-07', 'rwait:sched-1d')
    tw(TEMPLATE, 'modify', 'due:2030-01-10')
    tw(TEMPLATE, 'modify', 'scheduled:2030-02-04')
    assert (tw.template('x')['due'][:8], dates(tw)) == ('20300207', ['20300203', '20300204', '20300207'])
    tw(TEMPLATE, 'modify', 'due:')
    assert 'due' not in one(tw) and 'due' not in tw.template('x')


def test_due_on_a_chain_that_counts_from_scheduled(tw):
    tw('add', 'x', 'r:3d', 'ty:c', 'scheduled:2030-01-07')
    tw(one(tw)['uuid'], 'done')
    before = one(tw)['scheduled']
    tw(TEMPLATE, 'modify', 'due:2030-01-08')
    inst = one(tw)
    assert inst['scheduled'] == before and before < inst['due'] and inst['due'][9:] == before[9:]


@pytest.mark.parametrize('made, change', [
    ('due:2030-01-07', ['due:']), ('due:2030-01-07', ['due:', 'scheduled:2030-02-04']),
    ('scheduled:2030-01-07', ['scheduled:']), ('scheduled:2030-01-07', ['scheduled:', 'due:2030-02-04']),
    ('due:2030-01-07', ['ranchor:sched']), ('due:2030-01-07', ['r:'])])
def test_the_anchor_and_the_rule_stay(tw, made, change):
    tw('add', 'x', 'r:1w', made)
    before = tw.template('x')
    assert 'You cannot' in tw(TEMPLATE, 'modify', *change)
    after = tw.template('x')
    assert {k: v for k, v in before.items() if k != 'urgency'} == {k: v for k, v in after.items() if k != 'urgency'}


@pytest.mark.parametrize('anchor, short', [('due', 'due'), ('scheduled', 'sched')])
def test_offsets_stay_as_written(tw, anchor, short):
    """An offset is text. Nothing but a new one changes it"""
    offsets = {'rwait': f'{short}-10d', 'runtil': f'{short}+2w'}
    tw('add', 'x', 'r:1mo', f'{anchor}:2030-03-15', *(f'{k}:{v}' for k, v in offsets.items()))
    other = 'scheduled:2030-05-19' if anchor == 'due' else 'due:2030-05-21'
    for change in ([f'{anchor}:2030-05-20'], [other], ['r:2w'], ['rlast:3'], ['pri:H'], [other.split(':')[0] + ':']):
        tw(TEMPLATE, 'modify', *change)
        assert {k: tw.template('x').get(k) for k in offsets} == offsets, change
    tw(one(tw)['uuid'], 'done')
    assert {k: tw.template('x').get(k) for k in offsets} == offsets


# ── UUIDs ─────────────────────────────────────────────────────────────────────

def test_the_uuid_follows_from_template_and_number(tw):
    tw('add', 'x', 'r:1w', 'due:2030-01-07')
    space = uuid.UUID(tw.template('x')['uuid'])
    for n in '123':
        assert one(tw)['uuid'] == str(uuid.uuid5(space, n))
        tw(one(tw)['uuid'], 'done')


def test_a_number_used_again_gets_another(tw):
    tw('add', 'x', 'r:1w', 'due:2030-01-07')
    space = uuid.UUID(tw.template('x')['uuid'])
    for _ in range(2):
        tw(one(tw)['uuid'], 'done')
    tw(TEMPLATE, 'modify', 'due:2030-06-03')            # #3 is #1 now
    tw(one(tw)['uuid'], 'done')
    assert (one(tw)['rindex'], one(tw)['uuid']) == ('2', str(uuid.uuid5(space, '2.2')))
    assert len(tw.instances('x', active=False)) == 4


# ── what an instance is made of ───────────────────────────────────────────────

def test_everything_arrives_as_it_is(tw):
    """Before: the values went through the command line, where project:due is a reference"""
    tw('add', 'other')
    tw('add', 'r:1w', 'due:2030-01-07', "pro:Home.it's", '+a', '+b', 'pri:H', 'depends:1', '--', 'x')
    tw(TEMPLATE, 'annotate', '--', 'see due:tomorrow +c (http://example.com/?a=1)')
    tw(one(tw)['uuid'], 'done')
    inst = one(tw)
    assert (inst['project'], sorted(inst['tags']), inst['priority']) == ("Home.it's", ['a', 'b'], 'H')
    assert len(inst['depends']) == 1 or len(inst['depends']) == 36
    assert [a['description'] for a in inst['annotations']] == ['see due:tomorrow +c (http://example.com/?a=1)']


def test_a_started_task_that_gets_a_rule(tw):
    """The work goes on in the first instance, and not in each one after it"""
    tw('add', 'x', 'due:2030-01-07')
    tw('1', 'start')
    tw('1', 'modify', 'r:1w')
    assert 'start' in one(tw) and 'start' not in tw.template('x')
    tw(one(tw)['uuid'], 'done')
    assert 'start' not in one(tw)
