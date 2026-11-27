"""Shared policy loading and unfiltered baseline ranking."""

import pathlib
import re

import yaml


def load_policy_docs(path):
    text = pathlib.Path(path).read_text(encoding="utf-8")
    docs = []
    for chunk in re.split(r"\n(?=## \[)", text)[1:]:
        metadata = re.search(r"```yaml\n(.*?)```", chunk, re.S)
        meta = yaml.safe_load(metadata.group(1))
        body = re.sub(r"```yaml\n.*?```", "", chunk, flags=re.S).strip()
        docs.append({"meta": meta, "text": body})
    return docs


def bigrams(text):
    text = re.sub(r"\s+", "", text)
    return {text[index:index + 2] for index in range(len(text) - 1)}


def rank_policies(question, documents, k=3):
    terms = bigrams(question)
    return sorted(
        documents,
        key=lambda doc: len(terms & bigrams(doc["text"])),
        reverse=True,
    )[:k]
