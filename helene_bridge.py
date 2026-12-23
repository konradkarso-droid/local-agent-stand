#!/usr/bin/env python3
"""Совместимость со старой командой запуска и меткой источника в журнале."""

import model_bridge
from model_bridge import MAX_BODY, MAX_RESULT, MAX_TEXT, MAX_TOKENS, MODEL_ID, normalize, sandbox_command


def make_handler(token, ask, calls, journal):
    return model_bridge.make_handler(token, ask, calls, journal, origin="helene")


def main():
    return model_bridge.main(origin="helene")


if __name__ == "__main__":
    raise SystemExit(main())
