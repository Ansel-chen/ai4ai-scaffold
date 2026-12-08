"""离线数据准备：官方信念/行动题、可追溯目标题，固定种子逐题划分。

不调用模型，不修改上游标签。实验闭环不导入本文件。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = "tom-data-v3-ai4ai-1200"
VALIDATION_COUNTS = {"BigToM": 60, "Hi-ToM": 60, "MMToM-QA": 30, "MuMA-ToM": 45}


def digest(content):
    return hashlib.sha256(content).hexdigest()


def normalized(text):
    return " ".join(text.split()).casefold()


def choices_from(text, style):
    patterns = {"comma": r"(?:^|,\s*)([A-O])\.\s*",
                "paren": r"\(([A-O])\)\s*", "line": r"(?m)^([A-O])[.)]\s*"}
    matches = list(re.finditer(patterns[style], text, re.I))
    if [m[1].upper() for m in matches] != list("ABCDEFGHIJKLMNO"[:len(matches)]) or len(matches) < 2:
        raise ValueError("missing, unordered, or malformed option labels")
    return [" ".join(text[m.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)].split())
            for i, m in enumerate(matches)]


def answer_index(answer, choices):
    label = re.fullmatch(r"\(?([A-O])\)?[.)]?", answer.strip(), re.I)
    if label:
        index = ord(label[1].upper()) - 65
    else:
        prefixed = re.match(r"^([A-O])[.)]\s+(.*)$", answer.strip(), re.I | re.S)
        if prefixed:
            index = ord(prefixed[1].upper()) - 65
            if not 0 <= index < len(choices) or normalized(prefixed[2]) != normalized(choices[index]):
                raise ValueError("answer label disagrees with its text")
        else:
            found = [i for i, text in enumerate(choices) if normalized(text) == normalized(answer)]
            if len(found) != 1:
                raise ValueError("gold text does not match exactly one option")
            index = found[0]
    if not 0 <= index < len(choices):
        raise ValueError("gold label outside option range")
    return index


def record(identifier, dataset, context, question, choices, gold, source):
    return {"id": identifier, "dataset": dataset, "context": context.strip(),
            "question": question.strip(), "choices": choices, "answer_index": answer_index(gold, choices),
            "source": {**source, "gold_text": gold}}


def goal_choices(row):
    """不用模型造干扰项：不同官方答案、原问题的两选项，或原是非题的 Yes/No。"""
    aware, unaware = row[9].strip(), row[12].strip()
    if normalized(aware) != normalized(unaware):
        return [aware, unaware], [0, 1], "official_answer_pair"
    match = re.fullmatch(r"Does (.+?) want (.+)\?", row[6].strip())
    if not match:
        raise ValueError("goal question cannot be converted without review")
    subject, body = match.groups()
    prefix = subject + " wants "
    if not aware.startswith(prefix):
        raise ValueError("official goal is not an affirmative answer to the original question")
    positive = aware[len(prefix):]
    words = lambda text: [w for w in re.findall(r"[a-z0-9]+", text.casefold()) if w not in {"a", "an", "the"}]
    if body.count(" or ") > 1 or "not" in words(positive):
        raise ValueError("ambiguous goal alternatives; review instead of guessing")
    first = body.split(" or ", 1)[0].rstrip(" ,")
    # Allow shared trailing phrases / optional articles / a more specific official goal.
    # This is a source-text alignment check, not a general semantic entailment solver.
    remaining = iter(words(positive))
    if not all(any(token == word for token in remaining) for word in words(first)):
        raise ValueError("original goal does not support the first alternative/Yes; review required")
    if " or " in body:
        return [first, body.split(" or ", 1)[1].strip()], [0, 0], "question_alternatives"
    return ["Yes", "No"], [0, 0], "original_yes_no_question"


def bigtom(upstream, destination, seed):
    """200 故事 × belief/goal/action × aware/unaware；明确保留初始信念句。"""
    records, contexts, review = [], {}, []
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        code = root / "code/src"
        code.mkdir(parents=True)
        (root / "data/bigtom").mkdir(parents=True)
        shutil.copy2(upstream / "bigtom/generate_conditions.py", code / "generate_conditions.py")
        shutil.copy2(upstream / "bigtom/bigtom.csv", root / "data/bigtom/bigtom.csv")
        subprocess.run([sys.executable, "generate_conditions.py"], cwd=code, check=True, timeout=60)
        for task in ("belief", "action"):
            for awareness, condition in (("aware", "true_belief"), ("unaware", "false_belief")):
                name = f"1_forward_{task}_{condition}"
                path = root / "data/conditions" / name / "stories.csv"
                saved = destination / "official_bigtom_conditions" / name / "stories.csv"
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, saved)
                for index, row in enumerate(csv.reader(path.open(encoding="utf-8", newline=""), delimiter=";")):
                    context, question, correct, incorrect = row
                    identifier = f"bigtom-{index:04d}-{awareness}-{task}"
                    choices = [correct.strip(), incorrect.strip()]
                    random.Random(f"{seed}:{identifier}").shuffle(choices)
                    source = {"file": str(saved.relative_to(destination)), "row": index,
                              "group_id": f"bigtom:{index:04d}", "initial_belief": 1, "task": task,
                              "awareness": awareness, "official_task": f"forward_{task}", "condition": condition,
                              "choice_construction": "official_condition_answers"}
                    records.append(record(identifier, "BigToM", context, question, choices, correct, source))
                    key = (index, awareness)
                    if key in contexts and contexts[key][0] != context:
                        raise ValueError("official belief/action contexts differ")
                    contexts[key] = (context, str(saved.relative_to(destination)))
    rows = list(csv.reader((upstream / "bigtom/bigtom.csv").open(encoding="utf-8", newline=""), delimiter=";"))
    for index, row in enumerate(rows):
        candidates, labels, rule = goal_choices(row)
        review.append({"row": index, "question": row[6], "aware_gold": row[9], "unaware_gold": row[12],
                       "candidates_before_shuffle": candidates, "gold_indices_before_shuffle": labels,
                       "choice_construction": rule})
        for offset, awareness in enumerate(("aware", "unaware")):
            identifier = f"bigtom-{index:04d}-{awareness}-goal"
            choices = list(candidates)
            random.Random(f"{seed}:{identifier}").shuffle(choices)
            context, context_file = contexts[index, awareness]
            source = {"file": "bigtom/bigtom.csv", "row": index, "raw_question_column": 6,
                      "raw_gold_column": 9 if offset == 0 else 12, "original_gold_text": row[9 if offset == 0 else 12],
                      "context_file": context_file, "group_id": f"bigtom:{index:04d}", "initial_belief": 1,
                      "task": "goal", "awareness": awareness, "choice_construction": rule}
            records.append(record(identifier, "BigToM", context, row[6], choices, candidates[labels[offset]], source))
    if len(records) != 1200 or len(review) != 200:
        raise ValueError("unexpected 200-story / six-category BigToM counts")
    if Counter(r["choice_construction"] for r in review) != {"official_answer_pair": 107, "question_alternatives": 61, "original_yes_no_question": 32}:
        raise ValueError("goal conversion differs from the reviewed fixed source")
    return records, review


def other_datasets(upstream):
    records = []
    for row in json.loads((upstream / "hitom/hitom.json").read_text())["data"]:
        if "\nNote:" not in row["prompt"]:
            raise ValueError("Hi-ToM official assumptions are missing")
        note = "Note:" + row["prompt"].rsplit("\nNote:", 1)[1].rstrip()
        choices = choices_from(row["choices"], "comma")
        # Published file: each candidate-location list identifies ten variants of one scenario.
        group = digest(json.dumps(choices, ensure_ascii=False).encode())
        source = {"file": "hitom/hitom.json", "sample_id": row["sample_id"], "group_id": "hitom:" + group,
                  **{key: row[key] for key in ("prompting_type", "deception", "story_length", "question_order")}}
        records.append(record(f"hitom-{row['sample_id']:04d}", "Hi-ToM", row["story"].rstrip() + "\n\n" + note,
                              row["question"], choices, row["answer"], source))
    for index, line in enumerate((upstream / "mmtom/mmtom.json").read_text().splitlines()):
        if not line.strip():
            continue
        row = json.loads(line)
        context, question = row["question"].split("Question:", 1)
        question = re.sub(r"\s*Please respond with either a or b\.\s*$", "", question, flags=re.I)
        first = re.search(r"\([a-o]\)", question, re.I)
        if not first:
            raise ValueError("MMToM options missing")
        choices = choices_from(question[first.start():], "paren")
        source = {"file": "mmtom/mmtom.json", "row": index, "group_id": f"mmtom:{row['episode']}",
                  **{key: row[key] for key in ("episode", "question_type", "start_time", "end_time")}}
        records.append(record(f"mmtom-qa-{index:04d}", "MMToM-QA", context, question[:first.start()], choices, row["answer"], source))
    questions = json.loads((upstream / "muma/muma_q.json").read_text())
    texts = json.loads((upstream / "muma/muma_t.json").read_text())
    if set(questions) != set(texts):
        raise ValueError("MuMA question/story join differs")
    for episode in sorted(questions, key=int):
        row = questions[episode]
        if set(row["questions"]) != set(row["answers"]) or set(row["questions"]) != set(row["labels"]):
            raise ValueError("MuMA question/answer/label keys differ")
        for qid in sorted(row["questions"], key=int):
            question = row["questions"][qid]
            first = re.search(r"(?m)^[A-O][.)]\s*", question)
            if not first:
                raise ValueError("MuMA options missing")
            choices = choices_from(question[first.start():], "line")
            source = {"file": "muma/muma_q.json", "episode": episode, "qid": qid,
                      "group_id": f"muma:{episode}", "task": row["labels"][qid]}
            records.append(record(f"muma-tom-{episode}-{qid}", "MuMA-ToM", texts[episode],
                                  question[:first.start()], choices, row["answers"][qid], source))
    return records


def item_split(records, seed):
    """用户确认：每基准逐题抽 5%，合计 195；记录同故事跨划分，而不禁止它。"""
    selected = set()
    for dataset, count in VALIDATION_COUNTS.items():
        items = sorted((r for r in records if r["dataset"] == dataset), key=lambda r: r["id"])
        selected.update(r["id"] for r in random.Random(seed).sample(items, count))
    return ([r for r in records if r["id"] in selected], [r for r in records if r["id"] not in selected])


def audit(records, validation, hidden):
    expected = {"BigToM": (1200, 2), "Hi-ToM": (1200, 15), "MMToM-QA": (600, 2), "MuMA-ToM": (900, 3)}
    if len(records) != 3900 or set(r["dataset"] for r in records) != set(expected) or len({r["id"] for r in records}) != len(records):
        raise ValueError("duplicate item IDs")
    report = {}
    for name, (count, options) in expected.items():
        rows = [r for r in records if r["dataset"] == name]
        if len(rows) != count:
            raise ValueError(f"unexpected {name} count")
        for row in rows:
            if not row["context"] or not row["question"] or len(row["choices"]) != options or any(not c for c in row["choices"]):
                raise ValueError(f"incomplete item: {row['id']}")
            if len(set(map(normalized, row["choices"]))) != options or answer_index(row["source"]["gold_text"], row["choices"]) != row["answer_index"]:
                raise ValueError(f"invalid options/gold: {row['id']}")
        fingerprint = lambda r: (normalized(r["context"]), normalized(r["question"]), tuple(sorted(map(normalized, r["choices"]))))
        duplicate = Counter(map(fingerprint, rows))
        if any(len({normalized(r["choices"][r["answer_index"]]) for r in rows if fingerprint(r) == key}) > 1 for key, n in duplicate.items() if n > 1):
            raise ValueError(f"conflicting labels for identical {name} inputs")
        v, h = [r for r in validation if r["dataset"] == name], [r for r in hidden if r["dataset"] == name]
        if {r["id"] for r in v} & {r["id"] for r in h}:
            raise ValueError(f"{name} item IDs overlap across splits")
        report[name] = {"total": len(rows), "validation": len(v), "hidden": len(h), "options": options,
                        "groups": len({r["source"]["group_id"] for r in rows}),
                        "group_overlap": len({r["source"]["group_id"] for r in v} & {r["source"]["group_id"] for r in h}),
                        "public_input_overlap": len(set(map(fingerprint, v)) & set(map(fingerprint, h))),
                        "duplicate_input_extra_rows": sum(n - 1 for n in duplicate.values()),
                        "gold_counts": dict(sorted(Counter(r["answer_index"] for r in rows).items()))}
    return report


def prepare(output, seed, download=False):
    upstream = ROOT / "data/upstream"
    sources = json.loads((upstream / "sources.json").read_text())
    for item in sources:
        path = upstream / item["path"]
        if not path.exists() and download:
            path.parent.mkdir(parents=True, exist_ok=True)
            content = urllib.request.urlopen(item["url"], timeout=60).read()
            if digest(content) != item["sha256"]:
                raise ValueError(f"upstream hash mismatch: {item['path']}")
            path.write_bytes(content)
        if digest(path.read_bytes()) != item["sha256"]:
            raise ValueError(f"upstream hash mismatch: {item['path']}")
    if output.exists():
        raise ValueError("data version already exists; use another output directory to avoid overwriting evidence")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp)
        records, goal_review = bigtom(upstream, staging, seed)
        records = sorted(records + other_datasets(upstream), key=lambda r: r["id"])
        validation, hidden = item_split(records, seed)
        checks = audit(records, validation, hidden)
        for name, rows in (("validation", validation), ("hidden", hidden), ("bigtom_goal_review", goal_review)):
            (staging / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        categories = Counter((r["source"]["task"], r["source"]["awareness"]) for r in records if r["dataset"] == "BigToM")
        if len(categories) != 6 or set(categories.values()) != {200}:
            raise ValueError("BigToM must have six categories of 200")
        manifest = {"version": VERSION, "split_seed": seed, "split_unit": "item", "split_method": "fixed-seed random sample within each benchmark",
                    "validation_counts": VALIDATION_COUNTS, "sources": sources, "datasets": checks,
                    "preparer_sha256": digest(Path(__file__).read_bytes()),
                    "bigtom": {"included": 1200, "official_condition_items": 800, "raw_goal_items": 400,
                               "tasks": ["belief", "goal", "action"], "initial_belief": 1,
                               "conditions": ["observed_world_change", "unobserved_world_change"],
                               "categories": {f"{task}/{awareness}": n for (task, awareness), n in sorted(categories.items())},
                               "goal_choice_rules_by_story": dict(Counter(r["choice_construction"] for r in goal_review)),
                               "goal_review_file": "bigtom_goal_review.jsonl",
                               "choices_note": "107 official answer pairs; 61 literal question alternatives; 32 original Yes/No questions. No model-generated gold labels.",
                               "initial_belief_reason": "Preserve original Story's explicit belief; AI4AI setting remains unconfirmed."},
                    "hi_tom": {"official_note_preserved": True, "group_method": "identical published candidate-location list; 120 groups of ten variants"},
                    "claim": "Matches AI4AI's reported six-category/count structure; exact author choices, initial-belief setting, seed and evaluation population remain unconfirmed. Development evidence.",
                    "file_hashes": {str(p.relative_to(staging)): digest(p.read_bytes()) for p in sorted(staging.rglob('*')) if p.is_file()}}
        (staging / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        shutil.move(str(staging), output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data/v3")
    parser.add_argument("--seed", type=int, default=260812307)
    parser.add_argument("--download", action="store_true", help="只从固定 commit 下载缺失的上游文件，并核对哈希")
    args = parser.parse_args()
    result = prepare(args.output.resolve(), args.seed, args.download)
    print(json.dumps(result["datasets"], ensure_ascii=False, indent=2))
