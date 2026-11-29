# -*- coding: utf-8 -*-
"""테스트용 가짜 tkinter — 실제 창을 열지 않고 화면 구성 코드를 끝까지 실행한다.

이 환경(Linux 서버)에는 Tk 라이브러리가 없어 진짜 창을 만들 수 없기 때문에,
위젯 호출을 그대로 받아 주는 대역(stub)을 쓴다. 목적은 두 가지다.
  1) 화면 구성 코드가 오타·없는 메서드 없이 끝까지 도는지
  2) 버튼 콜백(선택/해제/프리셋/요약/파일 만들기)이 실제로 값을 바꾸는지
"""

TclError = type("TclError", (Exception,), {})

CALLS = []


def record(*args, **kwargs):
    CALLS.append((args, kwargs))


class _Widget:
    def __init__(self, master=None, **kw):
        self.master = master
        self._kw = dict(kw)
        self._children = []
        self._packed = False
        if master is not None and hasattr(master, "_children"):
            master._children.append(self)

    # --- 공통 위젯 API ------------------------------------------------
    def pack(self, *a, **k):
        self._packed = True
        return None

    def pack_forget(self, *a, **k):
        self._packed = False

    def grid(self, *a, **k):
        self._packed = True
        return None

    def grid_remove(self, *a, **k):
        pass

    def place(self, *a, **k):
        pass

    def grid_columnconfigure(self, *a, **k):
        pass

    def grid_rowconfigure(self, *a, **k):
        pass

    def configure(self, *a, **k):
        self._kw.update(k)
        return None

    config = configure

    def cget(self, key):
        return self._kw.get(key, "")

    def __setitem__(self, key, value):
        self._kw[key] = value

    def __getitem__(self, key):
        return self._kw.get(key, "")

    def bind(self, *a, **k):
        return None

    def winfo_children(self):
        return list(self._children)

    def winfo_width(self):
        return 1200

    def winfo_height(self):
        return 800

    def destroy(self):
        self._children = []
        if self.master is not None and hasattr(self.master, "_children"):
            try:
                self.master._children.remove(self)
            except ValueError:
                pass

    def focus_set(self, *a, **k):
        pass

    def after(self, *a, **k):
        return "after-id"

    def update_idletasks(self):
        pass

    def update(self):
        pass

    def __getattr__(self, name):
        # 그 밖의 위젯 메서드는 모두 조용히 받아 준다 (itemconfigure, see, insert …)
        def _noop(*a, **k):
            return None
        return _noop


class Frame(_Widget):
    pass


class Label(_Widget):
    pass


class Button(_Widget):
    pass


class Checkbutton(_Widget):
    pass


class Radiobutton(_Widget):
    pass


class Entry(_Widget):
    def get(self):
        return ""


class Text(_Widget):
    def __init__(self, master=None, **kw):
        super().__init__(master, **kw)
        self._text = ""

    def insert(self, index, text, *a):
        self._text += str(text)

    def delete(self, *a):
        self._text = ""

    def get(self, *a):
        return self._text


class Canvas(_Widget):
    def create_window(self, *a, **k):
        return 1

    def bbox(self, *a, **k):
        return (0, 0, 1200, 4000)

    def yview(self, *a):
        return (0.0, 1.0)

    def itemconfigure(self, *a, **k):
        pass


class Scrollbar(_Widget):
    pass


class _Var:
    def __init__(self, master=None, value=None, name=None):
        self._v = value
        self._traces = []

    def get(self):
        return self._v

    def set(self, value):
        self._v = value
        for cb in list(self._traces):
            try:
                cb()
            except TypeError:
                try:
                    cb("", "", "write")
                except Exception:
                    pass

    def trace_add(self, mode, cb):
        self._traces.append(cb)
        return "trace"

    def trace_remove(self, *a):
        pass


class StringVar(_Var):
    def __init__(self, master=None, value="", name=None):
        super().__init__(master, value if value is not None else "")


class IntVar(_Var):
    def __init__(self, master=None, value=0, name=None):
        super().__init__(master, value if value is not None else 0)


class BooleanVar(_Var):
    def __init__(self, master=None, value=False, name=None):
        super().__init__(master, bool(value))


class _Tk:
    def __init__(self):
        self._children = []
        self._title = ""
        self._geom = ""

    def title(self, text=None):
        self._title = text or self._title
        return self._title

    def configure(self, *a, **k):
        pass

    config = configure

    def geometry(self, geo=None):
        if geo:
            self._geom = geo
        return self._geom

    def minsize(self, *a):
        pass

    def protocol(self, *a):
        pass

    def after(self, ms, fn=None, *a):
        return "after-id"

    def mainloop(self, *a):
        return None

    def destroy(self):
        pass

    def update(self):
        pass

    def winfo_children(self):
        return list(self._children)

    class _Tcl:
        def call(self, *a):
            return None

    @property
    def tk(self):
        return _Tk._Tcl()

    def __getattr__(self, name):
        def _noop(*a, **k):
            return None
        return _noop


class Tk(_Tk):
    def __init__(self, *a, **k):
        super().__init__()
        CALLS.append((("Tk",), {}))


class PhotoImage(_Widget):
    """파일을 실제로 읽지는 않고, 크기만 돌려 주는 대역."""

    def __init__(self, master=None, file=None, **kw):
        super().__init__(master, **kw)
        self._file = file

    def width(self):
        return 300

    def height(self):
        return 300

    def subsample(self, x, y=None):
        return PhotoImage(self.master, file=self._file)

    def zoom(self, x, y=None):
        return PhotoImage(self.master, file=self._file)


class Toplevel(_Widget):
    pass


class Menu(_Widget):
    pass


# ttk 등에서 쓰는 이름
Widget = _Widget
