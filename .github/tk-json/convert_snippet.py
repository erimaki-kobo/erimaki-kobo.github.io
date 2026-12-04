import json

d = json.load(open("tokenizer.json", encoding="utf-8"))
merges = d["model"]["merges"]
assert all(" " not in a and " " not in b for a, b in merges), "a token contains a space: needs tokenizers>=0.20.0"
d["model"]["merges"] = [a + " " + b for a, b in merges]
json.dump(d, open("tokenizer.old.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
