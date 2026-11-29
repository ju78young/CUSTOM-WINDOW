# -*- coding: utf-8 -*-
"""가짜 ttk — 실제 위젯 클래스와 같은 이름만 있으면 된다."""
import tkinter as tk


class Style:
    def __init__(self, master=None):
        pass

    def theme_use(self, *a):
        pass

    def configure(self, *a, **k):
        pass

    def map(self, *a, **k):
        pass


class Frame(tk.Frame):
    pass


class Label(tk.Label):
    pass


class Button(tk.Button):
    def __init__(self, master=None, **kw):
        super().__init__(master, **kw)
        self._state = set()

    def state(self, states=None):
        if states:
            for s in states:
                if s.startswith("!"):
                    self._state.discard(s[1:])
                else:
                    self._state.add(s)
        return tuple(self._state)


class Entry(tk.Entry):
    pass


class Spinbox(tk.Entry):
    pass


class Combobox(tk.Entry):
    def __init__(self, master=None, **kw):
        super().__init__(master, **kw)
        self._values = []
        self._index = None

    def __setitem__(self, key, value):
        if key == "values":
            self._values = list(value)
        else:
            super().__setitem__(key, value)

    def current(self, index=None):
        if index is not None:
            self._index = index
        return -1 if self._index is None else self._index

    def set(self, value):
        super().__setitem__("textvar", value)

    def get(self):
        tv = self._kw.get("textvariable")
        return tv.get() if hasattr(tv, "get") else ""


class Checkbutton(tk.Checkbutton):
    pass


class Radiobutton(tk.Radiobutton):
    pass


class Progressbar(tk.Widget):
    def __init__(self, master=None, **kw):
        super().__init__(master, **kw)
        self._value = 0

    def __setitem__(self, key, value):
        if key == "value":
            self._value = value
        else:
            super().__setitem__(key, value)

    def __getitem__(self, key):
        if key == "value":
            return self._value
        return super().__getitem__(key)

    def start(self, *a):
        pass

    def stop(self, *a):
        pass


class Scrollbar(tk.Scrollbar):
    pass


class Treeview(tk.Widget):
    pass


class Notebook(tk.Widget):
    pass
