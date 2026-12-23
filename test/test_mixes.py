"""Every mix of Taskwarrior and this hook on one set of data: one engine makes the instances.

TASK_26 and TASK_27 name the two task programs (without them this is skipped). A command comes
from any of the setups, as from stations that share their data. The hook is absent, this one, or
3.2.4, the last that doesn't know of Taskwarrior's own recurrence (from git history).
"""
import json
import os
import random
import shutil
import subprocess
from datetime import datetime, timedelta

import pytest

from conftest import BUILTIN, HOOKS, REPO

TASKS = {'2.6': os.environ.get('TASK_26'), '2.7': os.environ.get('TASK_27')}
LAST_UNAWARE = 'bf1e4d6'                                       # 3.2.4
pytestmark = pytest.mark.skipif(bool(BUILTIN) or not all(TASKS.values()),
                                reason='needs TASK_26 and TASK_27')
SETUPS = [(v, h) for v in TASKS for h in ('none', 'old', 'new')]
OPEN = ['(', 'status:pending', 'or', 'status:waiting', ')']


@pytest.fixture
def mix(tmp_path):
    data = tmp_path / 'data'
    data.mkdir()
    envs = {}
    for version, hook in SETUPS:
        home = tmp_path / f'{version}-{hook}'
        (home / 'hooks').mkdir(parents=True)
        (home / 'bin').mkdir()
        (home / 'bin' / 'task').symlink_to(TASKS[version])
        if hook != 'none':
            for name in HOOKS:
                if hook == 'new':
                    shutil.copy2(REPO / name, home / 'hooks' / name)
                else:
                    text = subprocess.run(['git', '-C', str(REPO), 'show', f'{LAST_UNAWARE}:{name}'],
                                          capture_output=True, check=True).stdout
                    (home / 'hooks' / name).write_bytes(text)
                    (home / 'hooks' / name).chmod(0o755)
            (home / 'hooks' / 'on-modify_recurrence.py').symlink_to('on-add_recurrence.py')
        rc = home / 'rc'
        rc.write_text(f'data.location={data}\nhooks.location={home}/hooks\nconfirmation=off\nbulk=0\n'
                      f'verbose=footnote,recur\ninclude {REPO}/recurrence.rc\n')
        envs[version, hook] = dict(os.environ, TASKRC=str(rc), TW_TASK_DIR=str(home), HOME=str(home),
                                   TZ='America/Toronto', PATH=f"{home}/bin:{os.environ['PATH']}")

    def run(setup, *args):
        r = subprocess.run(['task', *args], capture_output=True, text=True, env=envs[setup], timeout=60)
        assert 'Traceback' not in r.stderr + r.stdout
        return r.stdout + r.stderr

    def tasks():
        """As stored: 2.6 without the hook makes nothing"""
        return json.loads(run(('2.6', 'none'), 'rc.verbose=nothing', 'export'))

    run.tasks = tasks
    return run


def check(mix, setup, log):
    everything = mix.tasks()
    context = f'{setup}: {log}\n' + '\n'.join(map(json.dumps, everything))
    assert len({t['uuid'] for t in everything}) == len(everything), context
    for t in (t for t in everything if t['status'] == 'recurring'):
        mine = [i for i in everything if i.get('rtemplate') == t['uuid']]
        numbers = sorted(int(i['rindex']) for i in mine)
        assert numbers == list(range(1, len(mine) + 1)), context              # none twice, none missed
        opened = [i for i in mine if i['status'] in ('pending', 'waiting')]
        assert len(opened) == 1 or (not opened and setup == ('2.6', 'none')), context
        if opened:
            assert opened[0]['rindex'] == t['rlast'], context
        start = datetime.strptime(t['due'], '%Y%m%dT%H%M%SZ')
        for i in mine:
            when = datetime.strptime(i['due'], '%Y%m%dT%H%M%SZ')
            assert when.date() == (start + timedelta(weeks=int(i['rindex']) - 1)).date(), context


@pytest.mark.parametrize('setup', SETUPS)
def test_each_alone(mix, setup):
    """One setup on its own; 2.6 without the hook has no recurrence"""
    if setup == ('2.6', 'none'):
        pytest.skip('no recurrence')
    for args in (['add', 'x', 'r:1w', 'due:2030-01-07'], ['next'], ['rtemplate.any:', *OPEN, 'done'],
                 ['next'], ['rtemplate.any:', *OPEN, 'delete'], ['status:recurring', 'modify', 'rwait:due-1d'],
                 ['rtemplate.any:', *OPEN, 'done']):
        out = mix(setup, *args)
        check(mix, setup, args)
        made = out.count('recurrence instance #')
        assert made == (args[-1] in ('done', 'delete', 'due:2030-01-07')), out


@pytest.mark.parametrize('seed', range(12))
def test_any_setup_any_time(mix, seed):
    rnd = random.Random(seed)
    log = []
    able = [s for s in SETUPS if s != ('2.6', 'none')]
    for name in 'xy':
        mix(rnd.choice(able), 'add', name, 'r:1w', 'due:2030-01-07')
    for _ in range(14):
        setup = rnd.choice(SETUPS)
        args = rnd.choice([['rtemplate.any:', *OPEN, 'done'], [f'desc:{rnd.choice("xy")}', 'rtemplate.any:', *OPEN, 'done'],
                           ['rtemplate.any:', *OPEN, 'delete'], ['next'], ['rc.hooks=off', 'next'],
                           ['status:recurring', 'modify', f'rwait:due-{rnd.randint(1, 5)}d'],
                           ['status:recurring', 'modify', 'pri:H'], ['rtemplate.any:', *OPEN, 'modify', '+tag']])
        log.append((setup, ' '.join(args)))
        had = sum(t['status'] in ('pending', 'waiting') for t in mix.tasks() if t.get('rtemplate'))
        mix(setup, *args)
        # 2.6 without the hook left a series without its instance. Taskwarrior's own recurrence makes
        # it at the next report, or the next command that changes something: not when nothing matched
        if had < 2 and setup in (('2.7', 'none'), ('2.7', 'new')):
            mix(setup, 'next')
        # rc.hooks=off on a station whose hook does the work: nobody makes any, until the next command
        if 'rc.hooks=off' in args and setup in (('2.6', 'old'), ('2.6', 'new'), ('2.7', 'old')):
            mix(setup, 'next')
        check(mix, setup, log)


@pytest.mark.parametrize('change', [['done'], ['delete'], ['due:2030-06-03']])
def test_two_stations_make_the_same_instance(mix, tmp_path, change):
    """Copies of the data, on 2.6 with the hook and 2.7 without: a merge by UUID leaves one task"""
    mix(('2.6', 'new'), 'add', 'x', 'r:1w', 'due:2030-01-07')
    mix(('2.6', 'new'), 'rtemplate.any:', 'done')
    before = tmp_path / 'before'
    shutil.copytree(tmp_path / 'data', before)
    made = []
    for setup in (('2.6', 'new'), ('2.7', 'none')):
        shutil.rmtree(tmp_path / 'data')
        shutil.copytree(before, tmp_path / 'data')
        if change[0].startswith('due'):
            mix(setup, 'status:recurring', 'modify', *change)
        mix(setup, 'rtemplate.any:', *OPEN, change[0] if len(change[0]) < 8 else 'done')
        made.append({(t['uuid'], t['rindex'], t['due'], t['status']) for t in mix.tasks() if t.get('rtemplate')})
    assert made[0] == made[1] and len(made[0]) == 3


def test_the_queue_of_another_version_is_applied(mix, tmp_path):
    """An edit that on-modify queued under 2.6, and 2.7 is the next to run"""
    new = ('2.7', 'new')
    mix(new, 'add', 'x', 'r:1w', 'due:2030-01-07')
    [inst] = [t for t in mix.tasks() if t.get('rtemplate')]
    spool = tmp_path / '2.7-new' / 'recurrence_propagate.json'
    spool.write_text(json.dumps([{'instance_uuid': inst['uuid'], 'updates': {'priority': 'H'},
                                  'instance_rindex': '1', 'changes': ['x']}]))
    assert 'synced' in mix(new, 'count')
    assert not spool.exists()
    assert [t for t in mix.tasks() if t.get('rtemplate')][0]['priority'] == 'H'


def test_27_says_so_when_the_hook_is_older(mix):
    note = 'the recurrence-overhaul hook makes the recurring tasks here'
    assert note in mix(('2.7', 'old'), 'add', 'x', 'r:1w', 'due:2030-01-07')
    assert note not in mix(('2.7', 'old'), 'next')
    assert note not in mix(('2.7', 'new'), 'add', 'y', 'r:1w', 'due:2030-01-07')
