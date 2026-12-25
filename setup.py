# -*- coding: utf-8 -*-
"""使用 Cython 将 removedatas_new.py 编译为 Linux Python 3.6 扩展 (.so)"""
from setuptools import setup, Extension
from Cython.Build import cythonize

setup(
    name="removedatas_new",
    ext_modules=cythonize(
        [Extension("removedatas_new", ["removedatas_new.py"])],
        compiler_directives={"language_level": "3"},
    ),
)
