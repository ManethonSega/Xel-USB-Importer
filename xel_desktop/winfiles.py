"""Win32 handle identity for regular files and directory checks.

Microsoft CreateFileW, GetFileInformationByHandleEx and FILE_ID_INFO.
No raw device namespace, no writable source handle, no privilege escalation.
"""
import contextlib
import ctypes
from ctypes import wintypes as w
import msvcrt
import os

from .paths import Denied

K=ctypes.WinDLL("kernel32",use_last_error=True)
K.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE]
K.CreateFileW.restype=w.HANDLE
K.CloseHandle.argtypes=[w.HANDLE];K.CloseHandle.restype=w.BOOL
K.GetFileInformationByHandleEx.argtypes=[w.HANDLE,ctypes.c_int,w.LPVOID,w.DWORD]
K.GetFileInformationByHandleEx.restype=w.BOOL
K.GetFileSizeEx.argtypes=[w.HANDLE,ctypes.POINTER(ctypes.c_longlong)]
K.GetFileSizeEx.restype=w.BOOL

class FileId(ctypes.Structure):
    _fields_=[("volume",ctypes.c_ulonglong),("file",ctypes.c_ubyte*16)]
class Basic(ctypes.Structure):
    _fields_=[("creation",ctypes.c_longlong),("access",ctypes.c_longlong),
              ("write",ctypes.c_longlong),("change",ctypes.c_longlong),
              ("attributes",w.DWORD)]

def information(handle,kind,typ):
    info=typ()
    if not K.GetFileInformationByHandleEx(handle,kind,ctypes.byref(info),ctypes.sizeof(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return info

def identity(handle,*,directory=False):
    a=information(handle,0,Basic)
    if a.attributes&0x400 or bool(a.attributes&0x10)!=directory:
        raise Denied("Reparse point or unexpected object type")
    info=information(handle,18,FileId)
    key=int.from_bytes(bytes(info.file),"little")
    if not key:raise Denied("Windows file identity unavailable")
    return [int(info.volume),key]

def full_stamp(handle):
    i=identity(handle)
    a=information(handle,0,Basic)
    length=ctypes.c_longlong()
    if not K.GetFileSizeEx(handle,ctypes.byref(length)):
        raise ctypes.WinError(ctypes.get_last_error())
    return [*i,length.value,a.write,a.change]

def open_handle(path,*,directory=False,stage=False):
    p=os.fspath(path)
    if p.startswith(("\\\\.\\","\\\\?\\")) or not os.path.isabs(p):
        raise Denied("Device or non-absolute path is unavailable")
    # Use a normal filesystem path only. This namespace is constructed from
    # a reviewed ordinary path to preserve long filenames.
    extended=("\\\\?\\UNC\\"+p[2:]) if p.startswith("\\\\") else ("\\\\?\\"+p)
    if directory and stage:raise Denied("Not a staging file")
    access=0x80 if directory else 0xc0000000 if stage else 0x80000000
    sharing=0x7 if directory else 0 if stage else 0x1  # saved-image reads exclude writers and deletes
    handle=K.CreateFileW(extended,access,sharing,None,3,0x00200000|(0x02000000 if directory else 0),None)
    if handle==ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:identity(handle,directory=directory)
    except BaseException:
        K.CloseHandle(handle);raise
    return handle

@contextlib.contextmanager
def file(path):
    handle=open_handle(path)
    try:fd=msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY)
    except BaseException:
        K.CloseHandle(handle);raise
    with os.fdopen(fd,"rb") as stream:
        yield stream

@contextlib.contextmanager
def stage_file(path):
    handle=open_handle(path,stage=True)
    try:fd=msvcrt.open_osfhandle(handle,os.O_RDWR|os.O_BINARY)
    except BaseException:K.CloseHandle(handle);raise
    with os.fdopen(fd,"r+b") as stream:yield stream

def fd_identity(stream):
    return identity(msvcrt.get_osfhandle(stream.fileno()))

def fd_stamp(stream):
    return full_stamp(msvcrt.get_osfhandle(stream.fileno()))

def dir_identity(path):
    handle=open_handle(path,directory=True)
    try:return identity(handle,directory=True)
    finally:K.CloseHandle(handle)
