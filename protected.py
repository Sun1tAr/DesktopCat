"""DPAPI encryption for large OAuth credential records on Windows (current user)."""
import ctypes, os
from ctypes import wintypes
from pathlib import Path
class Blob(ctypes.Structure):
    _fields_=[('cbData',wintypes.DWORD),('pbData',ctypes.POINTER(ctypes.c_ubyte))]
def _crypt(data,decrypt=False):
    if os.name!='nt':raise RuntimeError('DPAPI is available on Windows only.')
    crypt=ctypes.WinDLL('crypt32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    arr=(ctypes.c_ubyte*len(data)).from_buffer_copy(data);src=Blob(len(data),arr);dst=Blob()
    fn=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    fn.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    fn.restype=wintypes.BOOL;kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):raise ctypes.WinError(ctypes.get_last_error())
    try:return ctypes.string_at(dst.pbData,dst.cbData)
    finally:kernel.LocalFree(dst.pbData)
def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp');tmp.write_bytes(_crypt(value.encode()));tmp.replace(path)
def read(path):
    path=Path(path);return _crypt(path.read_bytes(),True).decode() if path.exists() else None
def delete(path):Path(path).unlink(missing_ok=True)
