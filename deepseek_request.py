from openai import OpenAI

# 从同目录的 deepseekkey.txt 读取 API key
api_key = open(r"I:\AI\deepseekkey.txt", encoding="utf-8").read().strip()

client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")

STREAM = True  # 改成 False 走非流式（一次性输出）
MODEL = "deepseek-chat"

# 对话历史：从空列表开始，没有任何预设人设或预设对话。
# 整个会话期间持续累积，每次请求都把完整历史发给模型。
messages = []


def chat(user_text: str) -> str:
    """把用户输入追加进历史，调用接口，把回复追加进历史并返回回复文本。"""
    messages.append({"role": "user", "content": user_text})

    data = {
        "model": MODEL,
        "messages": messages,
        "stream": STREAM,
        # "temperature": 0.7,
    }

    resp = client.chat.completions.create(**data)

    if STREAM:
        # 流式：resp 是 Stream 迭代器，逐块取 delta.content 增量并拼接
        full_text = []
        for chunk in resp:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                print(delta.content, end="", flush=True)
                full_text.append(delta.content)
        print()
        answer = "".join(full_text)
    else:
        # 非流式：resp 是完整的 ChatCompletion，直接取 message.content
        answer = resp.choices[0].message.content
        print(answer)

    messages.append({"role": "assistant", "content": answer})
    return answer


def main():
    print("多轮对话已开始（输入 /exit 退出，/clear 清空上下文，/history 查看历史）\n")

    while True:
        try:
            user_text = input("你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！")
            break

        if not user_text:
            continue

        command = user_text.lower()
        if command in ("/exit", "/quit", "exit", "quit"):
            print("再见！")
            break

        if command == "/clear":
            messages.clear()
            print("[已清空上下文，开始新对话]\n")
            continue

        if command == "/history":
            for m in messages:
                print(f"{m['role']:>9}: {m['content']}")
            print()
            continue

        print("AI: ", end="", flush=True)
        try:
            chat(user_text)
        except Exception as e:  # 网络/额度等异常不应该让整个会话崩掉
            # 回滚这一轮用户消息，避免历史里留下没有回复的孤立 user 消息
            if messages and messages[-1]["role"] == "user":
                messages.pop()
            print(f"\n[请求失败] {type(e).__name__}: {e}\n")

        print()


if __name__ == "__main__":
    main()
