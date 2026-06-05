"""Вывод всех встречающихся data-label в датасете (первые N страниц)."""

from __future__ import annotations

import argparse
import re

from datasets import load_dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-pages", type=int, default=100)
    args = parser.parse_args()

    ds = load_dataset("williambrach/html-boilerplate-labeled", split="train", streaming=True)
    seen: set[str] = set()
    for i, row in enumerate(ds):
        if i >= args.max_pages:
            break
        for match in re.findall(r'data-label="([^"]+)"', row["labeled_html"]):
            seen.add(match.lower())
    print("Unique data-label values:", sorted(seen))


if __name__ == "__main__":
    main()
