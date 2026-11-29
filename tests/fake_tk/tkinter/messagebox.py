# -*- coding: utf-8 -*-
"""가짜 messagebox — 기본은 '예', 호출 기록을 남긴다."""
CALLS = []
ANSWERS = {"askokcancel": True, "askyesno": True}


def _log(kind, *a, **k):
    CALLS.append((kind, a, k))


def showinfo(title=None, message=None, **k):
    _log("showinfo", title, message)


def showwarning(title=None, message=None, **k):
    _log("showwarning", title, message)


def showerror(title=None, message=None, **k):
    _log("showerror", title, message)
    return None


def askokcancel(title=None, message=None, **k):
    _log("askokcancel", title, message)
    return ANSWERS["askokcancel"]


def askyesno(title=None, message=None, **k):
    _log("askyesno", title, message)
    return ANSWERS["askyesno"]


def askquestion(title=None, message=None, **k):
    _log("askquestion", title, message)
    return True
