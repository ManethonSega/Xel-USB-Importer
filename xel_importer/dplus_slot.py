"""One capability-free D+ service for a supervisor-owned device generation."""
from dataclasses import replace
import json
import os
from pathlib import Path
import select
import socket
import stat
import struct
import sys
import threading

from .c_authority import Server, record_token
from .c_source import verify_fd
from .devices import SourceDenied
from .dplus_authority import DplusAuthority, DplusPolicy
from .dplus_hotplug import DynamicInventory, current_boot_id
from .dplus_multi import MultiReview
from .dplus_profile import DeploymentGrantBroker, DeploymentReview, PROFILE
from .mount_worker import MountRequest
from .mounted_session import MountedProtectedWorker
from .native_reader import Slice
from .protected_worker import ProtectedWorker


class SlotInventory(DynamicInventory):
    """Use the independently pinned request, never the singleton request file."""
    def __init__(self, policy, binding, *, sysfs=Path('/sys')):
        super().__init__(policy, sysfs=sysfs)
        self.binding = binding

    def _request(self):
        return self.binding.request


class Withdrawal:
    def __init__(self, fd):
        self.fd = fd

    def changed(self):
        return bool(select.select([self.fd], [], [], 0)[0])


def worker_kind(review, record, job):
    if (review.request.record() != record or not record.eligible or not record.read_only
            or not review.import_review or review.image_review):
        raise SourceDenied('Unrelated slot review')
    _, preview, transfer = review.import_review
    if job == preview:
        return 'native'
    if job == transfer and len(record.partitions) <= 128:
        return 'mounted'
    raise SourceDenied('Unqualified transfer or volume')


class SlotAuthority(DplusAuthority):
    def scan_notice(self,phase):
        broker=self.grant_broker
        packet=phase+broker.slot_review.slot_pin(broker.binding.slot)
        if self.channel.send(packet)!=len(packet):
            raise SourceDenied('Unconfirmed scan notice')

    def acquire(self, cid, job, operator, destination):
        def factory(record, checks, timeout):
            review = self.grant_broker.slot_review
            kind = worker_kind(review, record, job)
            if not checks(record).allowed():
                raise SourceDenied('Slot withdrawn before open')
            fd = os.open(self.node, os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
            try:
                verify_fd(fd, record)
                if kind == 'native':
                    return ProtectedWorker(fd, record, checks, timeout)
                request = MountRequest('D+', record_token(record), current_boot_id(),
                                       Slice(0, record.size, record.sector), 'auto')
                scope = dict(epoch=cid, job=job, root=destination, operator=operator)
                return MountedProtectedWorker(fd, record, checks, request=request, config=scope,
                                              root=None, writer=None, review=review, supervisor=self.channel, timeout=timeout)
            finally:
                os.close(fd)
        return self._acquire(cid, job, operator, destination, factory)

    def acquire_capture(self, *args, **kwargs):
        raise SourceDenied('This slot permits file imports only')


def guarded_node(node, binding):
    s = node.lstat()
    return (node.name == binding.node and stat.S_ISBLK(s.st_mode)
            and s.st_rdev == os.makedev(*binding.request.dev) and s.st_uid == 0
            and s.st_gid == binding.gid and stat.S_IMODE(s.st_mode) == 0o440)


def serve(channel, node, policy, peer, slot, revoke_fd):
    profile = DeploymentReview.load()
    if type(profile) is not MultiReview:
        raise SourceDenied('Independent D+ slot profile required')
    binding, review = next((b, r) for b, r in profile.entries if b.slot == slot)
    status = dict(s.split(':', 1) for s in Path('/proc/self/status').read_text().splitlines() if ':' in s)
    pid, uid, _ = struct.unpack('3i', channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if (uid != 0 or pid != os.getppid() or channel.type != socket.SOCK_SEQPACKET
            or peer <= 0 or peer == binding.uid or os.geteuid() != binding.uid
            or os.getegid() != binding.gid or os.getgroups() or status['NoNewPrivs'].strip() != '1'
            or any(int(status[k], 16) for k in ('CapEff', 'CapBnd', 'CapInh', 'CapPrm', 'CapAmb'))
            or not guarded_node(node, binding)):
        raise SourceDenied('Untrusted D+ service context')
    config = replace(DplusPolicy.parse(policy), peer_uid=peer)
    if not config.matches(binding.request.record()) or config.purpose != 'authorized-docker-hotplug':
        raise SourceDenied('Unrelated slot policy')
    channel.settimeout(15)
    if channel.recv(33) != review.slot_pin(slot):
        raise SourceDenied('Supervisor and slot disagree')
    channel.settimeout(None)
    monitor = Withdrawal(revoke_fd)
    broker = DeploymentGrantBroker(PROFILE, config, None, None, binding=binding, slot_review=review)
    authority = SlotAuthority(config, SlotInventory(config, binding), monitor,
        guard=lambda: guarded_node(node, binding), policy_current=lambda: not monitor.changed(),
        ticket=None, destination=None, grant_broker=broker)
    authority.cid = review.epoch
    authority.channel = channel
    authority.node = node
    if authority.status()['protected'] != 1:
        raise SourceDenied('Missing protected slot')
    with Server(binding.socket_path, authority) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print('ready', flush=True)
            if sys.stdin.readline() != 'stop\n':
                raise SourceDenied('Supervisor control lost')
        finally:
            server.shutdown()
            thread.join(5)
            authority.stop()
            if thread.is_alive() or authority.leases:
                raise SourceDenied('Slot shutdown unconfirmed')
    print(json.dumps(sorted(authority.consumed)), flush=True)


if __name__ == '__main__':
    _, fd, node, policy, peer, slot, revoke = sys.argv
    with socket.socket(fileno=int(fd)) as channel:
        serve(channel, Path(node), json.loads(policy), int(peer), int(slot), int(revoke))
