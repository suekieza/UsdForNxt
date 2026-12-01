"""Launch optional tools from a full OpenUSD distribution."""

import shutil
import subprocess


def _executable(name):
    path = shutil.which(name)
    if path is None:
        raise RuntimeError(f"{name} was not found on PATH. Install the OpenUSD command-line tools.")
    return path


def cat(path):
    subprocess.run([_executable("usdcat"), path], check=True)


def convert(path, output):
    subprocess.run([_executable("usdcat"), "-o", output, path], check=True)


def diff(path, other):
    result = subprocess.run([_executable("usddiff"), "-n", path, other])
    if result.returncode not in (0, 1):
        result.check_returncode()
    return result.returncode == 1


def edit(path):
    return subprocess.Popen([_executable("usdedit"), path])


def view(path):
    return subprocess.Popen([_executable("usdview"), path])
