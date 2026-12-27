"""Read-only native block handle adapter for the future protected-device broker.

This module cannot establish protection, mount, unlock, write or select disks.
The caller must supply a freshly authorized native handle plus an identity
revalidation callback. The desktop does not yet expose this adapter to users.
On Windows all I/O remains on the original handle and is sector aligned.
"""
import ctypes
import os
import stat
import struct
from .paths import Denied


class ProtectedBlock:
    def __init__(self, fd, verify_identity):
        self.fd = fd
        self.verify_identity = verify_identity
        self.identity = self._probe()
        self.length, self.sector = self.identity[-2:]
        if not (512 <= self.sector <= 65536 and self.sector & (self.sector - 1) == 0
                and self.length > 0 and self.length % self.sector == 0):
            raise Denied('Invalid block length or alignment')
        self.check()

    def _probe(self):
        self.verify_identity()
        if os.name == 'nt':
            return _windows_probe(self.fd)
        import fcntl
        s = os.fstat(self.fd)
        if not stat.S_ISBLK(s.st_mode):
            raise Denied('Not a block handle')
        if fcntl.fcntl(self.fd, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY:
            raise Denied('Block handle must be read-only')
        ro, = struct.unpack('=i', fcntl.ioctl(self.fd, 0x125e, bytes(4)))
        if ro != 1:
            raise Denied('Kernel block protection is absent')
        length, = struct.unpack('=Q', fcntl.ioctl(self.fd, 0x80081272, bytes(8)))
        sector, = struct.unpack('=I', fcntl.ioctl(self.fd, 0x1268, bytes(4)))
        return s.st_rdev, length, sector

    def check(self):
        if self._probe() != self.identity:
            raise Denied('Block identity or protection changed')

    def read_at(self, offset, size):
        if offset < 0 or size < 0 or offset > self.length or size > self.length - offset:
            raise Denied('Read outside protected device')
        self.check()
        if not size:
            return b''
        start = offset - offset % self.sector
        end = ((offset + size + self.sector - 1) // self.sector) * self.sector
        # Limit the worst-case single native read while still supporting big TSK requests.
        pos = start
        parts = []
        while pos < end:
            self.check()
            count = min(1024 * 1024, end - pos)
            if os.name == 'nt':
                b = _windows_read(self.fd, pos, count)
            else:
                b = os.pread(self.fd, count, pos)
            if len(b) != count:
                raise Denied('Incomplete physical-sector read')
            parts.append(b)
            pos += count
        self.check()
        return b''.join(parts)[offset - start:offset - start + size]


def _windows_api():
    from ctypes import wintypes as w
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p, w.DWORD,
                                ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
    k.DeviceIoControl.restype = w.BOOL
    k.SetFilePointerEx.argtypes = [w.HANDLE, ctypes.c_longlong, ctypes.POINTER(ctypes.c_longlong), w.DWORD]
    k.SetFilePointerEx.restype = w.BOOL
    k.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
    k.ReadFile.restype = w.BOOL
    return k, w


def _windows_probe(handle):
    k, w = _windows_api()
    count = w.DWORD()
    # Success here means writable. Only the exact ERROR_WRITE_PROTECT response
    # establishes independent OS protection. Access denied is NOT sufficient.
    if k.DeviceIoControl(handle, 0x70024, None, 0, None, 0, ctypes.byref(count), None):
        raise Denied('Windows reports a writable disk')
    if ctypes.get_last_error() != 19:
        raise Denied('Windows cannot confirm write protection')
    def query(code, size):
        out = ctypes.create_string_buffer(size)
        if not k.DeviceIoControl(handle, code, None, 0, out, size, ctypes.byref(count), None):
            raise ctypes.WinError(ctypes.get_last_error())
        if count.value != size:
            raise Denied('Incomplete native block metadata')
        return out.raw
    device = struct.unpack('<III', query(0x2d1080, 12))  # STORAGE_DEVICE_NUMBER
    if device[0] != 7 or device[2] not in (0, 0xffffffff):
        raise Denied('Whole physical disk handle required')
    length, = struct.unpack('<Q', query(0x7405c, 8))  # GET_LENGTH_INFORMATION
    sector, = struct.unpack_from('<I', query(0x70000, 24), 20)  # DISK_GEOMETRY
    return (*device, length, sector)


def _windows_read(handle, offset, count):
    k, w = _windows_api()
    read = w.DWORD()
    b = ctypes.create_string_buffer(count)
    if not k.SetFilePointerEx(handle, offset, None, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    if not k.ReadFile(handle, b, count, ctypes.byref(read), None):
        raise ctypes.WinError(ctypes.get_last_error())
    return b.raw[:read.value]
