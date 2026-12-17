#!/usr/bin/env python

import argparse
import tempfile
import subprocess
import shutil
from typing import List


def panic(msg):
    print("FATAL: " + msg)
    exit(1)


def run(cmd): # -> (error, stdout)
    print(f"{' '.join(cmd)}")
    result_str = ""
    result = subprocess.run(cmd, stdout=subprocess.PIPE)
    return result.returncode, result.stdout.decode('utf-8')


def is_executable(name):   # Checks `name` is on PATH and executable.
    return shutil.which(name) is not None 


def gcc_get_functions(header: str) -> List[str]:
    functions = []
    raw_result = ""
    with tempfile.NamedTemporaryFile(mode="w+t", encoding="utf-8") as tmp_file:
        err, _ = run([ "gcc", "-fsyntax-only", "-aux-info", tmp_file.name, header ])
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
        functions.append(line)
    return functions


def header_get_functions(header: str) -> List[str]:
    if is_executable("gcc"):
        return gcc_get_functions(header)
    else:
        panic("Couldn't find gcc")
        # TODO: Fallback to clang/msvc.



parser = argparse.ArgumentParser()
parser.add_argument("-H", action="append", required=True, help="Header file")
parser.add_argument("-O", action="append", required=True, help="Object file or static library")
parser.add_argument('-prefix', required=True, help="Prefix to add to symbols")
args = parser.parse_args()


must_have = ["bash", "grep", "nm", "awk", "objcopy"]
for tool in must_have:
    if not is_executable(tool):
        panic(f"Can't find {tool}")
if not is_executable("gcc"):
   panic("Required one compiler of: gcc")


header_funcs = []
for header in args.H:
   header_funcs.extend(header_get_functions(header))


obj_funcs = []
for obj in args.O:
    err, result = run(["bash", "-c", "nm -P \"%s\" | grep ' T ' | awk '{print $1}'" % (obj)])
    if (err):
        panic(f"Failure when running nm on [{obj}]")
    obj_funcs.extend(result.splitlines())


with tempfile.NamedTemporaryFile(mode="w+t", encoding="utf-8") as redefines_file:
    redefines_record = []
    for func in obj_funcs:
        if func in header_funcs:
            continue
        print("REDEFINE: {} -> {}{}".format(func, args.prefix, func))
        redefine = "{} {}{}\n".format(func, args.prefix, func)
        redefines_file.write(redefine)
        if redefine in redefines_record:
            panic(f"ERROR: Found multiple instances of symbol {func}. Please check your .o/.a files.")
        redefines_record.append(redefine)

    redefines_file.seek(0) # <- Gotta seek 0 otherwise objcopy won't read it.

    for obj in args.O:
        cmd = ["objcopy", f"--redefine-syms={redefines_file.name}", obj]
        err, result = run(cmd)
        if (err):
            print(f"WARNING: Couldn't patch file [{obj}]")
