#!/usr/bin/env python
# TODO: Add support for clang.

import subprocess
import shutil
import sys
import tempfile

def printerr(*args, **kwargs):
    kwargs["file"] = sys.stderr
    print(*args, **kwargs)

def panic(msg):
    printerr("FATAL: " + msg)
    exit(1)

def is_executable(name):   # Checks `name` is on PATH and executable.
    return shutil.which(name) is not None 

# @Returns (error, stdout)
def run(cmd):
    result_str = ""
    result = subprocess.run(cmd, stdout=subprocess.PIPE)
    return result.returncode, result.stdout.decode('utf-8')

def gcc_get_functions(file: str):
    raw_result = ""
    with tempfile.NamedTemporaryFile(mode="w+t", encoding="utf-8") as tmp_file:
        err, _ = run([ "gcc", "-fsyntax-only", "-aux-info", tmp_file.name, file ])
        if err: panic("gcc error.")
        tmp_file.seek(0)
        raw_result = str(tmp_file.read())
    for line in raw_result.splitlines():
        i = line.rfind(");")
        if (i == -1): continue
        line = line[:i]
        i = line.rfind(" (")
        if (i == -1): continue
        line = line[:i]
        i = line.rfind(" ")
        if (i == -1): continue
        if (i+1 >= len(line)): continue
        line = line[i+1:]
        # Remove stars.
        while (line[0] == '*'): line = line[1:]
        if (len(line) <= 0): continue
        print(line)

if len(sys.argv[1:]) != 1:
    panic("Usage:\n    ./script.y header_file")

arg_header_file = sys.argv[1:][0]

if is_executable("gcc"):
    gcc_get_functions(arg_header_file)
else:
    panic("ERROR: Couldn't find gcc in path.")
