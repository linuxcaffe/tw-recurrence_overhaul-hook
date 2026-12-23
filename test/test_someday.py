"""wait:someday on a template parks the series; nothing computes a date past someday.

Before: `modify wait:someday` stored the gap to 9999-12-30 as an offset (rwait:due+251604403200s),
so instance #2's wait landed past year 9999: on-exit crashed with OverflowError on every later
command. Taskwarrior's own recurrence had the same bug (fixed on 2.6-dev, 13ffa0531).
"""
def wait_date(task):
    return task.get('wait', '')[:8]


def test_add_wait_someday_parks_the_series(tw):
    out = tw('add', 'park it', 'r:1w', 'due:2030-01-07', 'wait:someday')
    assert 'recurrence instance #1' in out
    assert tw.template('park it')['rwait'] == 'someday'
    [inst] = tw.instances('park it')
    assert wait_date(inst) == '99991230'


def test_modify_wait_someday_stores_someday_not_an_offset(tw):
    tw('add', 'park it', 'r:1w', 'due:2030-01-07')
    tw('status:recurring', 'modify', 'wait:someday')
    assert tw.template('park it')['rwait'] == 'someday'
    [inst] = tw.instances('park it')
    assert wait_date(inst) == '99991230'


def test_next_instance_of_a_parked_series_is_parked_too(tw):
    tw('add', 'park it', 'r:1w', 'due:2030-01-07', 'wait:someday')
    out = tw('rtemplate.any:', 'done')
    assert 'Traceback' not in out and 'recurrence instance #2' in out
    [inst] = tw.instances('park it')
    assert inst['rindex'] == '2' and wait_date(inst) == '99991230'
    assert 'Traceback' not in tw('next')


def test_an_old_far_offset_is_capped_at_someday(tw):
    """A template saved before this fix keeps its huge offset: its next instance waits until
    someday instead of crashing."""
    tw('add', 'park it', 'r:1w', 'due:2030-01-07')
    tw('rc.hooks=off', 'status:recurring', 'modify', 'rwait:due+251604403200s')
    out = tw('rtemplate.any:', 'done')
    assert 'Traceback' not in out and 'recurrence instance #2' in out
    [inst] = tw.instances('park it')
    assert wait_date(inst) == '99991230'


def test_far_rwait_typed_directly_is_refused_with_a_hint(tw):
    tw('add', 'park it', 'r:1w', 'due:2030-01-07')
    out = tw('status:recurring', 'modify', 'rwait:due+300000000000s')
    assert 'Traceback' not in out
    assert 'must be before due' in out and 'wait:someday' in out
    assert 'rwait' not in tw.template('park it')


def test_modify_checks_wait_after_due_as_add_does(tw):
    out = tw('add', 'late', 'r:1w', 'due:2030-01-07', 'wait:2030-01-10')
    assert 'must be before due' in out or "after its 'due' date" in out     # 2.7 itself answers first
    assert 'wait:someday' in out
    tw('add', 'late', 'r:1w', 'due:2030-01-07')
    out = tw('status:recurring', 'modify', 'wait:2030-01-10')
    assert 'must be before due' in out or "after its 'due' date" in out
    assert 'rwait' not in tw.template('late')


def test_an_existing_wait_after_due_doesnt_block_other_changes(tw):
    """Only a changed rwait is checked: a template that already has one after due (saved before
    modify checked it) can still be edited."""
    tw('add', 'late', 'r:1w', 'due:2030-01-07')
    tw('rc.hooks=off', 'status:recurring', 'modify', 'rwait:due+1731600s')
    out = tw('status:recurring', 'modify', 'pri:H')
    assert 'must be before due' not in out
    assert tw.template('late').get('priority') == 'H'


def test_one_broken_template_doesnt_break_every_command(tw):
    """A template whose next dates can't be computed is skipped with a warning; task and the
    other templates carry on."""
    tw('add', 'fine', 'r:1w', 'due:2030-01-07')
    tw('add', 'broken', 'r:1w', 'due:2030-01-07')
    tw('rc.hooks=off', tw.template('broken')['uuid'], 'modify', 'due:9999-12-29')  # #2: past 9999
    out = tw(tw.instances('broken')[0]['uuid'], 'done')
    assert 'Traceback' not in out
    assert "next instance of 'broken'" in out
    out = tw(tw.instances('fine')[0]['uuid'], 'done')
    assert 'Traceback' not in out and 'recurrence instance #2' in out
    out = tw('next')
    assert 'Traceback' not in out and "Couldn't" not in out          # said once, not every time
