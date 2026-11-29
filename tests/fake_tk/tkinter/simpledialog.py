# -*- coding: utf-8 -*-
"""가짜 simpledialog"""
ANSWER = {"value": "테스트_프리셋"}


def askstring(title=None, prompt=None, initialvalue="", **k):
    return ANSWER["value"]


def askinteger(title=None, prompt=None, **k):
    return 1
