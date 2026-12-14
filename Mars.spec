# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules, collect_all
import importlib.util
hidden=collect_submodules('keyring.backends')+['jwt.algorithms','cryptography']
datas=[('assets','assets'),('config.json','.')];binaries=[]
if importlib.util.find_spec('fastembed'):
    for module in ('fastembed','onnxruntime','tokenizers','huggingface_hub'):
        d,b,h=collect_all(module);datas+=d;binaries+=b;hidden+=h
analysis=Analysis(['main.py'],pathex=[],binaries=binaries,datas=datas,hiddenimports=hidden,hookspath=[],runtime_hooks=[],excludes=[],noarchive=False)
pyz=PYZ(analysis.pure)
exe=EXE(pyz,analysis.scripts,[],exclude_binaries=True,name='Mars',debug=False,bootloader_ignore_signals=False,strip=False,upx=False,console=False)
coll=COLLECT(exe,analysis.binaries,analysis.datas,strip=False,upx=False,name='Mars')
