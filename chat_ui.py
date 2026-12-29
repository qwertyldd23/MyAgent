"""DeepSeek 多轮对话桌面界面（tkinter，无需额外安装依赖）。

运行：python chat_ui.py
- 输入框回车发送，Shift+回车换行
- 回复逐字流式显示
- "清空上下文" 重置对话记忆（不含任何预设人设或预设对话）
"""

import queue
import threading
import tkinter as tk
from tkinter import messagebox

from openai import OpenAI

KEY_PATH = r"I:\AI\deepseekkey.txt"
MODEL = "deepseek-chat"
FONT = "Microsoft YaHei UI"
TITLE = "DeepSeek 多轮对话"


class ChatApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title(TITLE)
        root.geometry("820x660")
        root.minsize(560, 420)

        api_key = self._load_key()

        self.client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
        # 对话历史：从空列表开始，没有任何 system 人设、没有任何预设对话。
        # 每轮把完整历史发给模型，历史只由用户实际输入和模型实际回复累积而成。
        self.messages = []
        # 工作线程 → 主线程的通信队列（tkinter 只能在主线程操作控件）
        self.queue = queue.Queue()
        self.busy = False
        self._header_written = False

        self._build_ui()
        self.root.after(50, self._poll)

    @staticmethod
    def _load_key() -> str:
        try:
            key = open(KEY_PATH, encoding="utf-8").read().strip()
        except OSError as e:
            messagebox.showerror("读取密钥失败", f"无法读取 {KEY_PATH}\n{e}")
            raise SystemExit(1)
        if not key:
            messagebox.showerror("密钥为空", f"{KEY_PATH} 里没有内容")
            raise SystemExit(1)
        return key

    # ---------- 界面 ----------
    def _build_ui(self):
        # 布局顺序很重要：先 pack 顶部和底部（输入区），最后才 pack 聊天区。
        # 否则窗口被拖矮时，排在后面的输入框会被挤出可视区域，看起来就像"没有输入框"。
        top = tk.Frame(self.root, padx=12, pady=8)
        top.pack(side="top", fill="x")
        tk.Label(top, text=TITLE, font=(FONT, 13, "bold")).pack(side="left")
        tk.Button(top, text="清空上下文", command=self.clear).pack(side="right")

        self.status = tk.Label(self.root, text="就绪", anchor="w", fg="#666", padx=12)
        self.status.pack(side="bottom", fill="x")

        bottom = tk.Frame(self.root, padx=12, pady=8)
        bottom.pack(side="bottom", fill="x")

        self.input = tk.Text(
            bottom, height=3, width=1, wrap="word", font=(FONT, 11), padx=8, pady=6,
            relief="solid", bd=1,
        )
        # 先 pack 发送键（side=right）再 pack 输入框，保证窄窗口下按钮不会被挤掉
        self.send_btn = tk.Button(bottom, text="发送\n(Enter)", width=10, command=self.send)
        self.send_btn.pack(side="right", fill="y", padx=(8, 0))

        self.input.pack(side="left", fill="both", expand=True)
        self.input.bind("<Return>", self.send)
        self.input.bind("<KP_Enter>", self.send)

        # 聊天区最后 pack，并占用剩余全部空间
        body = tk.Frame(self.root, padx=12)
        body.pack(side="top", fill="both", expand=True)

        self.chat = tk.Text(
            body, wrap="word", state="disabled", padx=12, pady=10, width=1, height=1,
            font=(FONT, 11), bg="#fafafa", relief="flat", spacing1=2, spacing3=2,
        )
        scroll = tk.Scrollbar(body, command=self.chat.yview)
        self.chat.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.chat.pack(side="left", fill="both", expand=True)

        self.chat.tag_configure("user_name", foreground="#1a73e8", font=(FONT, 11, "bold"), justify="right")
        self.chat.tag_configure("user", foreground="#1a73e8", justify="right")
        self.chat.tag_configure("assistant_name", foreground="#8e24aa", font=(FONT, 11, "bold"))
        self.chat.tag_configure("assistant", foreground="#202124")
        self.chat.tag_configure("error", foreground="#d93025")

        self.input.focus_set()

    def _append(self, text: str, tag: str):
        self.chat.configure(state="normal")
        self.chat.insert("end", text, tag)
        self.chat.configure(state="disabled")
        self.chat.see("end")

    # ---------- 发送 ----------
    def send(self, event=None):
        if self.busy:
            return "break"

        text = self.input.get("1.0", "end").strip()
        if not text:
            return "break"

        self.input.delete("1.0", "end")
        self.messages.append({"role": "user", "content": text})

        self._append("\n", None)
        self._append("你: ", "user_name")
        self._append(text, "user")

        self._header_written = False
        self.busy = True
        self.send_btn.configure(state="disabled")
        self.status.configure(text="正在输入…")

        threading.Thread(target=self._worker, args=(list(self.messages),), daemon=True).start()
        return "break"

    def _worker(self, messages):
        """后台线程：只做网络请求，结果通过队列回传主线程。"""
        try:
            stream = self.client.chat.completions.create(
                model=MODEL, messages=messages, stream=True
            )
            parts = []
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta.content:
                    parts.append(delta.content)
                    self.queue.put(("chunk", delta.content))
            self.queue.put(("done", "".join(parts)))
        except Exception as e:
            self.queue.put(("error", f"{type(e).__name__}: {e}"))

    def _poll(self):
        """主线程定时消费队列，把流式片段写进界面。"""
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "chunk":
                    if not self._header_written:
                        self._append("\n", None)
                        self._append("AI: ", "assistant_name")
                        self._header_written = True
                    self._append(payload, "assistant")
                elif kind == "done":
                    self.messages.append({"role": "assistant", "content": payload})
                    self._finish()
                else:  # error
                    # 回滚没有回复的 user 消息，避免上下文里留下孤立消息
                    if self.messages and self.messages[-1]["role"] == "user":
                        self.messages.pop()
                    self._append("\n[请求失败] " + payload, "error")
                    self._finish()
        except queue.Empty:
            pass
        self.root.after(50, self._poll)

    def _finish(self):
        self.busy = False
        self.send_btn.configure(state="normal")
        self.status.configure(text="就绪")
        self.input.focus_set()

    # ---------- 命令 ----------
    def clear(self):
        if self.busy:
            return
        # 彻底清空：连 system 消息也不保留，下一次请求就是全新对话
        self.messages.clear()
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")
        self.status.configure(text="已清空上下文")


def main():
    root = tk.Tk()
    ChatApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
