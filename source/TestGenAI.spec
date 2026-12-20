from PyInstaller.utils.hooks import collect_data_files
datas=[('assets','assets'),('database/schema.sql','database'),('samples/templates','samples/templates'),('prompts','prompts'),('.env.example','.')]+collect_data_files('tzdata')
a=Analysis(['main.py'],datas=datas,hiddenimports=['PySide6.QtSvg','win32timezone'],excludes=['streamlit','pandas','pytest','tkinter','PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets'])
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='TestGenAI',console=False,icon='assets/TestGenAI.ico',upx=False)
coll=COLLECT(exe,a.binaries,a.datas,name='TestGenAI',upx=False)
