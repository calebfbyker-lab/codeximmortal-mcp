"""Read-only diagnosis of a workspace lock. Never deletes or modifies the lock."""
import json
import pathlib

PREFIX = 'Workspace locked. '


def _process(pid, started):
    try:
        import psutil
    except ImportError:
        return 'unknown', ''
    try:
        proc = psutil.Process(pid)
        created = proc.create_time()
        scripts = [pathlib.Path(a).name for a in proc.cmdline() if a.lower().endswith('.py')][:3]
        label = proc.name() + (' ' + ' '.join(scripts) if scripts else '')
    except psutil.NoSuchProcess:
        return 'absent', ''
    except psutil.Error:
        return 'unknown', ''
    if isinstance(started, (int, float)) and not isinstance(started, bool) and created > started + 2:
        return 'reused', label
    return 'running', label


def describe(path):
    path = pathlib.Path(path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        pid = data['pid']
        if type(pid) is not int or pid <= 0:
            raise ValueError('pid')
    except (OSError, ValueError, KeyError, TypeError):
        return (PREFIX + 'The lock file is unreadable, incomplete or has no valid PID. It may still be '
                'being written. Wait, then inspect it manually; it is never deleted automatically.')
    state, label = _process(pid, data.get('started'))
    name = path.name
    if state == 'running':
        return (PREFIX + 'PID %d is running (%s). Stop it normally with Ctrl+C in its terminal and wait '
                'for the prompt. Do not delete %s.' % (pid, label, name))
    if state == 'reused':
        return (PREFIX + 'PID %d now belongs to a different process (%s) that started after the lock was '
                'written, so %s may be stale. Confirm no job or server from this project is running, '
                'then remove only that file manually.' % (pid, label, name))
    if state == 'absent':
        return (PREFIX + 'PID %d is not running, so %s may be stale. Confirm no job or server from this '
                'project is running, then remove only that file manually.' % (pid, name))
    return (PREFIX + 'Could not determine whether PID %d is running. Verify manually before removing %s.'
            % (pid, name))
