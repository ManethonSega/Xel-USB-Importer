"""Issue one-use import reviews inside the trusted disposable supervisor.

Only configured destinations and supervisor observations enter here. The
web service cannot publish a review or choose its receipts. Existing files,
including stale ones, are never replaced.
"""
import contextlib
import fcntl
import json
import os
import secrets
import stat
import tempfile
from pathlib import Path
import time

from . import storage
from .c_authority import Authority, Destination, record_token
from .c_profile import CDeploymentReview, PROFILE_PATHS
from .devices import SourceDenied
from .dplus_authority import DplusPolicy
from .dplus_multi import MultiReview
from .dplus_profile import DeploymentReview, PROFILE as D_PROFILE
from .generation_controller import GenerationController


def require_parent(path):
    if os.geteuid() != 0 or not path.is_absolute():
        raise SourceDenied('Independent root supervisor required')
    for parent in path.parents:
        info = parent.lstat()
        if info.st_uid != 0 or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
            raise SourceDenied('Untrusted review directory')


@contextlib.contextmanager
def publish_document(path, row, group):
    require_parent(path)
    folder = os.open(path.parent, storage.DIR_FLAGS)
    current = None
    def update(document):
        nonlocal current
        payload = json.dumps(document, separators=(',', ':'), allow_nan=False).encode()
        if len(payload)>32768:
            raise SourceDenied('Review exceeds the independent reader limit')
        draft=tempfile.NamedTemporaryFile(dir=path.parent,prefix='.review-')
        try:
            fcntl.flock(draft.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            draft.write(payload)
            draft.flush()
            os.fchown(draft.fileno(), -1, group)
            os.fchmod(draft.fileno(), 0o640 if group else 0o644)
            os.fsync(draft.fileno())
            if current is None:
                os.link(draft.name,path,follow_symlinks=False)
            else:
                # Swap only the live publisher's alias inside the trusted
                # directory. Keep both inodes locked across the rename.
                alias=Path(draft.name+'.next')
                os.link(draft.name,alias,follow_symlinks=False)
                try:
                    if not os.path.samestat(path.lstat(),os.fstat(current.fileno())):
                        raise SourceDenied('Review replaced during session')
                    os.replace(alias,path)
                finally:
                    alias.unlink(missing_ok=True)
            old,current=current,draft
            if old is not None:old.close()
            os.fsync(folder)
        finally:
            if current is not draft:draft.close()
    try:
        update(row)
        yield update
    finally:
        try:
            if current is not None:
                if not os.path.samestat(path.lstat(),os.fstat(current.fileno())):
                    raise SourceDenied('Review replaced during session')
                path.unlink()
                os.fsync(folder)
        finally:
            if current is not None:current.close()
            os.close(folder)


def retire_orphan(path, released):
    """Withdraw only our dead publisher's alias. Preserve the underlying evidence."""
    require_parent(path)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o022 or info.st_nlink != 2):
            raise SourceDenied('Unrecognized review retained')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SourceDenied('Review still in use') from exc
        markers = [p for p in path.parent.glob('.review-*') if os.path.samestat(info, p.lstat())]
        if (len(markers) != 1 or released() is not True
                or not os.path.samestat(path.lstat(), info) or not os.path.samestat(markers[0].lstat(), info)):
            raise SourceDenied('Cannot independently confirm prior review release')
        parent = os.open(path.parent, storage.DIR_FLAGS)
        try:
            path.unlink()
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        os.close(fd)


def destination_pin(target, operator):
    if type(target) is not Destination or operator not in target.operators:
        raise SourceDenied('No independent destination permission')
    fd = storage.absolute_directory(target.path)
    try:
        storage.validate_root(fd, dict(kind='cifs', path=target.path, source=target.source))
        info = os.fstat(fd)
        return [info.st_dev, info.st_ino]
    finally:
        os.close(fd)


def slot_document(assignments, operator, root, parent):
    entries = []
    for binding, policy, name in assignments:
        req = binding.request
        if (type(policy) is not DplusPolicy or policy.purpose != 'authorized-docker-hotplug'
                or not policy.matches(req.record()) or req.action != 'add'
                or operator not in dict(policy.destinations).get(root, ())):
            raise SourceDenied('Device or destination differs from host policy')
        row = dict(version=1, purpose='disposable-dplus-browser', request=req.row(),
                   epoch=secrets.token_hex(16), operator=operator, expires=time.time()+900,
                   root=root, parts=[], parent=parent, image=None)
        row['import'] = dict(name=storage.component(name), preflight=secrets.token_hex(16),
                             job=secrets.token_hex(16))
        row['recovery_folder']='Recovered-'+secrets.token_hex(12)
        entries.append(dict(slot=binding.slot, review=row))
    result = dict(version=2, purpose='disposable-dplus-imports', slots=entries)
    MultiReview.parse(result)
    return result


@contextlib.contextmanager
def slot_reviews(controller, assignments, target, operator, *, updates=None):
    if type(controller) is not GenerationController or controller.ownership is None:
        raise SourceDenied('A running generation supervisor is required')
    assignments = tuple(assignments)
    parent = destination_pin(target, operator)
    document = slot_document(assignments, operator, target.id, parent)
    expected = MultiReview.parse(document)
    def current():
        with controller.lock:
            controller.ownership.require_open()
            entries = controller.journal.load().entries
            return (controller.workers.enabled and controller.ownership.enabled
                    and controller.toggle == epoch and all(
                        b in entries and b.slot not in controller.pending and b.slot not in controller.ownership.held
                        and b.slot not in controller.workers.active for b, _ in expected.entries))
    epoch = controller.toggle
    if not current():
        raise SourceDenied('Unconfirmed slot or outstanding ownership')
    retire_orphan(D_PROFILE, lambda: current() and not controller.ownership.held
                  and not controller.workers.active and not controller.status()['blocked'])
    with publish_document(D_PROFILE, document, 0) as replace:
        if (DeploymentReview.load() != expected or destination_pin(target, operator) != parent
                or not current()):
            raise SourceDenied('Slot scope changed during admission')
        if updates is not None:
            def extend(prior, new_assignments):
                # Only a newly admitted host generation gets new receipts.
                # Preserve all live neighbours byte for byte.
                with controller.lock:
                    controller.ownership.require_open()
                    held=controller.ownership.held
                    entries=set(controller.journal.load().entries)
                    new={b for b,_,_ in new_assignments}
                    retained={(b,r) for b,r in prior.entries if b in entries}
                    if (not new or controller.toggle!=epoch or not controller.workers.enabled
                            or not controller.ownership.enabled or controller.status()['blocked']
                            or destination_pin(target,operator)!=parent
                            or set(b for b,_ in retained)|new!=entries
                            or any(b.slot in held or b.slot in controller.workers.active for b in new)
                            or any(controller.workers.active.get(b.slot)!=b for b,_ in retained)):
                        raise SourceDenied('D+ slot ownership changed')
                    fresh=slot_document(new_assignments,operator,target.id,parent)
                    keep={b.slot for b,_ in retained}
                    fresh['slots'] += [row for row in document['slots'] if row['slot'] in keep]
                    parsed=MultiReview.parse(fresh)
                    if not retained.issubset(parsed.entries) or {b for b,_ in parsed.entries}!=entries:
                        raise SourceDenied('Outstanding D+ slot changed')
                    replace(fresh)
                    document.update(fresh)
                    return parsed
            updates.append(extend)
        yield expected


@contextlib.contextmanager
def guest_review(authority, cid, target, operator, name, *, slot=0):
    if type(authority) is not Authority or target not in authority.config.destinations:
        raise SourceDenied('Independent guest authority required')
    parent = destination_pin(target, operator)
    authority.refresh()
    with authority.lock:
        record = authority.current.get(cid)
        if not record or not record.eligible or not record.read_only or authority._busy(record):
            raise SourceDenied('No available protected guest disk')
    row = dict(version=1, purpose='disposable-c-browser', epoch=cid, observation=record_token(record),
               operator=operator, expires=time.time()+900, root=target.id, root_path=target.path,
               source=target.source, root_identity=parent, parts=[], parent=parent,
               name=storage.component(name), preflight=secrets.token_hex(16), job=secrets.token_hex(16))
    row['recovery_folder']='Recovered-'+secrets.token_hex(12)
    expected = CDeploymentReview.parse(row)
    with publish_document(PROFILE_PATHS[slot], row, authority.config.peer_gid):
        authority.refresh()
        if (expected not in CDeploymentReview.available() or destination_pin(target, operator) != parent
                or authority.current.get(cid) != record):
            raise SourceDenied('Guest scope changed during admission')
        yield expected
