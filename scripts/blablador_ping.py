"""Quick connectivity + auth + rate-limit probe for Blablador.

Usage:
    BLABLADOR_API_KEY=... python scripts/blablador_ping.py
    BLABLADOR_API_KEY=... python scripts/blablador_ping.py --n 5
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import openai


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="alias-code")
    ap.add_argument("--api-base",
                    default="https://api.helmholtz-blablador.fz-juelich.de/v1")
    ap.add_argument("--n", type=int, default=1,
                    help="Number of sequential calls (>1 also probes rate behaviour).")
    ap.add_argument("--prompt", default="Reply with exactly: pong")
    args = ap.parse_args()

    key = os.environ.get("BLABLADOR_API_KEY", "")
    if not key:
        print("ERROR: BLABLADOR_API_KEY not set", file=sys.stderr)
        return 2

    client = openai.OpenAI(base_url=args.api_base, api_key=key)
    ok = 0
    for i in range(args.n):
        t0 = time.time()
        try:
            resp = client.chat.completions.create(
                model=args.model,
                messages=[{"role": "user", "content": args.prompt}],
                temperature=0.0,
                max_tokens=16,
            )
            content = (resp.choices[0].message.content or "").strip()
            dt = time.time() - t0
            usage = resp.usage
            print(f"[{i+1}/{args.n}] {dt:5.2f}s  reply={content!r:20s}"
                  f"  tokens={usage.prompt_tokens}+{usage.completion_tokens}")
            ok += 1
        except openai.RateLimitError as e:
            print(f"[{i+1}/{args.n}] RATE-LIMIT: {e}")
        except Exception as e:
            print(f"[{i+1}/{args.n}] ERROR {type(e).__name__}: {e}")

    print(f"\n{ok}/{args.n} successful")
    return 0 if ok == args.n else 1


if __name__ == "__main__":
    sys.exit(main())
