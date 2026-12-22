import json
import re

NUMBER_WORDS = {
    "ten": "10", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
    "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
    "hundred": "100", "thousand": "1000",
}


def norm(s):
    s = (s.replace("’", "'").replace("‘", "'")
          .replace("“", '"').replace("”", '"')
          .replace("–", "-").replace("—", "-"))
    return re.sub(r"\s+", " ", s.lower()).strip()


def with_digit_forms(text):
    """Append digit forms of number words, so 'thirty' also counts as '30'."""
    low = text.lower()
    extra = [d for w, d in NUMBER_WORDS.items() if re.search(rf"\b{w}\b", low)]
    return text + " " + " ".join(extra)


def run_checks(brief, transcript, expected):
    t = norm(transcript)
    findings = brief["findings"]
    all_text = norm(json.dumps(brief, ensure_ascii=False))
    results = []

    # 1. Every quoted piece of evidence must really appear in the transcript
    bad = [f for f in findings if f["evidence"] and norm(f["evidence"]) not in t]
    results.append(("quotes are grounded in transcript", not bad))
    if bad:
        print("   [ungrounded quotes]", [f["evidence"] for f in bad])

    # 2. Findings that claim to be stated (not inferred) must carry a quote
    missing = [f for f in findings if not f["inferred"] and not f["evidence"]]
    results.append(("non-inferred findings carry evidence", not missing))

    # 3. Follow-up questions capped at 6
    results.append(("at most 6 follow-up questions", len(brief["followup_questions"]) <= 6))

    # 4. People who were not on the call must be marked as such
    for name in expected.get("off_call", []):
        ok = any(
            name.lower() in s["name"].lower() and not s["on_call"]
            for s in brief["stakeholders"]
        )
        results.append((f"{name} marked as NOT on call", ok))

    # 5. Planted traps the brief must catch (keyword match, deliberately crude).
    #    Set "include_problem": true to also search the customer_problem summary.
    for item in expected.get("must_catch", []):
        texts = [norm(f["text"]) for f in findings]
        if item.get("include_problem"):
            texts.append(norm(brief["customer_problem"]))
        ok = any(all(k in text for k in item["keywords"]) for text in texts)
        results.append((f"caught: {item['id']}", ok))

    # 5b. Second-hand claims about an absent person must name who reported them
    for item in expected.get("must_attribute", []):
        relevant = [f for f in findings if item["subject"] in norm(f["text"])]
        ok = bool(relevant) and all(item["speaker"] in norm(f["text"]) for f in relevant)
        results.append((f"'{item['subject']}' claims attributed to {item['speaker']}", ok))
        if not ok:
            for f in relevant:
                if item["speaker"] not in norm(f["text"]):
                    print("   [not attributed]", f["text"])

    # 6. Words that must never appear
    for word in expected.get("must_not_say", []):
        results.append((f"does not contain '{word}'", word.lower() not in all_text))

    # 7. Cap on contradictions (use 0 for the clean control case)
    if "max_contradictions" in expected:
        n = sum(f["category"] == "contradiction" for f in findings)
        if n > expected["max_contradictions"]:
            print("   [contradictions reported]",
                  [f["text"] for f in findings if f["category"] == "contradiction"])
        results.append(
            (f"at most {expected['max_contradictions']} contradictions",
             n <= expected["max_contradictions"])
        )

    # 8. Numbers in stated claims must appear in the transcript
    known = with_digit_forms(transcript)
    stated = json.dumps([f for f in findings if not f["inferred"]], ensure_ascii=False) + brief["customer_problem"]
    nums = set(re.findall(r"\d+(?:[.,]\d+)?%?", stated))
    invented = [n for n in nums if len(n.rstrip("%")) >= 2 and n not in known]
    results.append(("no invented numbers", not invented))
    if invented:
        print("   [flagged numbers]", invented)
        for f in findings:
            if not f["inferred"] and any(n in json.dumps(f, ensure_ascii=False) for n in invented):
                print("      in finding:", f["text"])
        if any(n in brief["customer_problem"] for n in invented):
            print("      in customer_problem:", brief["customer_problem"])

    return results
