from pathlib import Path
import shutil
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata
from PyInstaller.utils.win32 import versioninfo

root = Path(SPECPATH)

# The version shown in the file's Properties → Details, from Kaynak/version.py.
version_module = {}
exec((root / "Kaynak" / "version.py").read_text(encoding="utf-8"), version_module)
VERSION = version_module["VERSION"]
numbers = tuple(int(part) for part in VERSION.split(".")) + (0,)
version_resource = versioninfo.VSVersionInfo(
    ffi=versioninfo.FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[
        versioninfo.StringFileInfo([versioninfo.StringTable("040904B0", [
            versioninfo.StringStruct("FileDescription", "ElMouse - hand-gesture mouse control"),
            versioninfo.StringStruct("FileVersion", VERSION),
            versioninfo.StringStruct("InternalName", "ElMouse"),
            versioninfo.StringStruct("LegalCopyright", "GPL-3.0-only"),
            versioninfo.StringStruct("OriginalFilename", "ElMouse.exe"),
            versioninfo.StringStruct("ProductName", "ElMouse"),
            versioninfo.StringStruct("ProductVersion", VERSION),
        ])]),
        versioninfo.VarFileInfo([versioninfo.VarStruct("Translation", [0x0409, 1200])]),
    ],
)
data = collect_data_files("mediapipe")
for distribution in ("mediapipe", "Pillow"):
    data += copy_metadata(distribution, recursive=True)
data += copy_metadata("PyInstaller")

# ElMouse draws its own window. Tk only arrives through matplotlib, a MediaPipe
# dependency that the hand tracker does not use at run time.
analysis = Analysis([str(root / "Kaynak" / "elmouse.py")],
                    binaries=collect_dynamic_libs("mediapipe"), datas=data,
                    excludes=["tkinter", "_tkinter"])

# The camera uses DirectShow or Media Foundation. Still images use OpenCV's
# image codecs. Neither path needs the optional FFmpeg video-file plugins.
def camera_runtime(entries):
    return [entry for entry in entries
            if not Path(entry[0]).match("opencv_videoio_ffmpeg*.dll")]

archive = PYZ(analysis.pure)
exe = EXE(archive, analysis.scripts, [], name="ElMouse", exclude_binaries=True, console=False,
          icon=str(root / "assets" / "ElMouse.ico"), version=version_resource)
bundle = COLLECT(exe, camera_runtime(analysis.binaries), camera_runtime(analysis.datas), name="ElMouse")

destination = Path(DISTPATH) / "ElMouse"
for folder in ("assets", "Kaynak", "tests", ".github"):
    shutil.copytree(root / folder, destination / folder, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
for filename in ("LICENSE", "KILAVUZ.txt", "GUIDE.txt", "README.md", "README.tr.md", "CHANGELOG.md", "ElMouse.spec",
                 ".gitignore", ".gitattributes"):
    shutil.copy2(root / filename, destination / filename)
python_license = Path(sys.base_prefix) / "LICENSE.txt"
if python_license.is_file():
    shutil.copy2(python_license, destination / "Python-LICENSE.txt")
