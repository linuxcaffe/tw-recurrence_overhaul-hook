"""Writes test/recur_rule.txt: rules, dates, and what recurrence_rules.py makes of them.

    python3 test/make_recur_table.py > test/recur_rule.txt

Taskwarrior 2.7 has the same rules in C++ (src/RecurRule.cpp). The two must agree, so the same file is
in its test/ folder and checked by its recur_rule.t; test_rule_table.py checks it here. After a change
to the rules: write it again, look at what changed (git diff), and copy it there.

Each line, separated by tabs: time zone, nth / after / offset, a date (epoch), the instance number (or
the offset's sign), the rule, and the resulting date (epoch), or E<position> and the error message.
"""
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import recurrence_rules as R  # noqa: E402

EPOCH = datetime(1970, 1, 1)
ZONES = ['UTC', 'America/Toronto', 'Europe/London', 'Australia/Lord_Howe', 'Asia/Kolkata']
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun', 'Friday', 'MONDAY']
MONTHS = ['jan', 'feb', 'apr', 'may', 'dec', 'September']

# Every form and every message, by hand
RULES = '''1d 7d 2w 1mo 3mo 1q 1y 24h 36h 90min 45s 30days 3weeks 2months 1quarter 5years 0d 5 5m 5M 1.5d 1,5d -1d
d fortnight Monthly quarterly semiannual annual biannual weekdays WEEKDAYS never 3fortnights 1d12h 7d! 99999999999999999999d
P P1M P1Y2M P1M15D P1DT12H PT1H PT90M p30d P1 PT P1H P1S P1D1M P1X P1TT1H P1.5D PM P0D P1W2D
m:1 m:31 m:-1 m:-31 m:0 m:32 m:-0 m:--5 m:1,15 m:1,,2 m: m:2tue m:5fri m:6fri m:last-fri m:lastfri m:last-foo m:last
m:lbd m:1bd m:5bd m:0bd m:23bd m/3:1 m/0:1 m/x:1 m/:1 m/3 M:2TUE w:mon w:mon,fri w:mon..fri w:fri..mon w:mon..x w/2:mon w:foo w
y:04-12 y:02-29 y:02-30 y:13-01 y:1-5 y:apr y:01-15,07-15 y/2:06-01 y:april x:1 :1 5:1 m:1@nbd m:1@pbd m:15@t=09:00
m:15@t=9:00,17:30 m:1@t= m:1@t=24:00 m:1@t=009:00 m:1@t=9 m:1@foo 1mo@nbd w:mon@t=02:30 w/2:sun@t=01:30
m:13+w:fri m:1+m:2 m:1|m:15 (m:1|m:15)+weekdays (m:1 (m:1)) m:1+ + | () @nbd m:1+1mo 1mo|m:1 weekdays+m:1..5
m:1,15@nbd@t=08:15 (m:1|w:sun)@pbd'''.split() + [
    '', '  1mo ', ' 5m', '1 d', '7d 2w', 'm:1 | m:15', 'm:1 m:2', ' m:1 + w:foo', 'm:13 + w:fri @t=00:00']


def period(rnd):
    n = lambda: rnd.choice([1, 1, 2, 3, 4, 6, 10, 12, 15, 30, 31, 90, 365])
    k = rnd.random()
    if k < .6:
        return f'{n()}{rnd.choice(["d", "w", "h", "min", "mo", "q", "y", "days", "wks", "months"])}'
    if k < .7:
        return rnd.choice(sorted(R.NAMED))
    date = ''.join(f'{n()}{u}' for u in 'YMWD' if rnd.random() < .4)
    clock = ''.join(f'{n()}{u}' for u in 'HMS' if rnd.random() < .3)
    return 'P' + (date or '1D') + ('T' + clock if clock else '')


def atom(rnd):
    c, i = rnd.choice, rnd.randint
    unit = c('wmmmy')
    item = {'w': lambda: c([c(DAYS), f'{c(DAYS)}..{c(DAYS)}']),
            'm': lambda: c([str(i(1, 31)), str(-i(1, 31)), f'{i(1, 5)}{c(DAYS)}', f'last-{c(DAYS)}',
                            f'{i(1, 21)}bd', 'lbd']),
            'y': lambda: c([c(MONTHS), f'{i(1, 12):02d}-{i(1, 28):02d}'])}[unit]
    every = f'/{c([2, 3, 4, 5])}' if rnd.random() < .2 else ''
    return f'{unit}{every}:{",".join(item() for _ in range(c([1, 1, 2])))}'


def position(rnd):
    k = rnd.random()
    rule = (f'{atom(rnd)} | {atom(rnd)}' if k < .15 else f'({atom(rnd)}|{atom(rnd)})' if k < .3
            else f'{atom(rnd)}+weekdays' if k < .4 else atom(rnd))
    k = rnd.random()
    if k < .25:
        rule += '@t=' + ','.join(f'{rnd.randint(0, 23):02d}:{rnd.choice(["00", "30"])}'
                                 for _ in range(rnd.choice([1, 2])))
    elif k < .4:
        rule += rnd.choice(['@nbd', '@pbd'])
    return rule


def clock_changes():
    """Local wall times just around each change, 2005-2035, as naive UTC."""
    out, t = [], datetime(2005, 1, 1)
    offset = lambda t: t.replace(tzinfo=timezone.utc).astimezone().utcoffset()
    while t.year < 2035:
        if offset(t) != offset(t + timedelta(hours=1)):
            out.append(t + timedelta(hours=1))
        t += timedelta(hours=1)
    return out


def result(op, when, n, text):
    try:
        rule = R.parse(text)
        date = rule.nth(when, n) if op == 'nth' else rule.after(when) if op == 'after' else rule.offset(when, n)
        return str(int((date - EPOCH).total_seconds()))
    except R.RuleError as e:
        return f'E{e.pos} {e}'


def lines():
    rnd = random.Random(27)
    for zone in ZONES:
        os.environ['TZ'] = zone
        time.tzset()
        changes = clock_changes()
        by_hand = RULES if zone == 'America/Toronto' else []
        rules = [(r, True) for r in by_hand] + [((period if k % 2 else position)(rnd), False) for k in range(360)]
        for text, listed in rules:
            if changes and rnd.random() < .5:
                when = rnd.choice(changes) + timedelta(days=-rnd.randint(0, 31), minutes=rnd.choice([-30, -1, 0, 30, 59]))
            else:
                when = datetime(2005, 1, 1) + timedelta(days=rnd.randint(0, 10000), minutes=rnd.randint(0, 1439))
            ops = [('nth', 1), ('nth', rnd.randint(2, 30))]
            ops += [('after', 0), ('offset', rnd.choice([1, -1]))] if listed or R.parse(text).kind == 'period' else []
            for op, n in ops:
                yield '\t'.join([zone, op, str(int((when - EPOCH).total_seconds())), str(n), text,
                                 result(op, when, n, text)])


if __name__ == '__main__':
    print('\n'.join(lines()))
