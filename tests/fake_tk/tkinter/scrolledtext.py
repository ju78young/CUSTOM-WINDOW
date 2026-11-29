# -*- coding: utf-8 -*-
import tkinter as tk


class ScrolledText(tk.Text):
    def __init__(self, master=None, **kw):
        super().__init__(master, **kw)
