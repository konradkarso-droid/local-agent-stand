"""JSON-lines worker mounted read-only inside the Sandbox GGUF boundary."""

import base64
import json
import sys

MAX_REQUEST = 64 * 1024
MAX_RESULT = 10 * 1024


def reply(value):
    data = json.dumps(value, ensure_ascii=False).encode()
    if len(data) > MAX_RESULT:
        data = b'{"error":"response limit exceeded"}'
    print(json.dumps({"a": base64.b64encode(data).decode()}), flush=True)


def main():
    from llama_cpp import Llama

    model = Llama(model_path=sys.argv[2], n_ctx=8192, n_threads=2, verbose=False)
    for raw in iter(lambda: sys.stdin.buffer.readline(MAX_REQUEST), b""):
        if not raw.endswith(b"\n"):
            return
        try:
            request = json.loads(base64.b64decode(json.loads(raw)["q"], validate=True))
            model.reset()
            result = model.create_chat_completion(
                messages=request["messages"], max_tokens=request["max_tokens"],
                temperature=0.0, stream=False,
            )
            choice = result["choices"][0]
            reply({
                "content": choice["message"]["content"],
                "finish_reason": choice["finish_reason"],
                "usage": result["usage"],
            })
        except (RuntimeError, ValueError, KeyError, TypeError):
            reply({"error": "GGUF could not answer within the model context and output limits"})


if __name__ == "__main__":
    main()
