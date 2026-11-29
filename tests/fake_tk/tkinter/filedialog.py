# -*- coding: utf-8 -*-
"""가짜 filedialog — 테스트에서 반환값을 바꿔 끼운다."""
RETURNS = {"open": "", "open_many": (), "dir": "", "save": ""}
CALLS = []


def askopenfilename(**kw):
    CALLS.append(("askopenfilename", kw))
    return RETURNS["open"]


def askopenfilenames(**kw):
    CALLS.append(("askopenfilenames", kw))
    return RETURNS["open_many"]


def askdirectory(**kw):
    CALLS.append(("askdirectory", kw))
    return RETURNS["dir"]


def asksaveasfilename(**kw):
    return RETURNS["save"]
