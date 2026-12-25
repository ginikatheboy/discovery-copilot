import glob
import json
import os

import streamlit as st

import agent_v3
from agent_v3 import generate_brief_agent, generate_brief_workflow
from eval import norm, run_checks

st.set_page_config(page_title="Discovery Copilot", layout="wide")

# --- Log the agent's tool calls without editing agent_v3.py (patch once only) ---
if not getattr(agent_v3, "_demo_patched", False):
    agent_v3._demo_events = []
    _orig_search = agent_v3.search_playbook
    _orig_make = agent_v3.make_check_quote

    def _search(query):
        out = _orig_search(query)
        agent_v3._demo_events.append(("search_playbook", query, out))
        return out

    def _make_check_quote(transcript):
        inner = _orig_make(transcript)

        def wrapped(quote):
            out = inner(quote)
            agent_v3._demo_events.append(("check_quote", quote, out))
            return out

        return wrapped

    agent_v3.search_playbook = _search
    agent_v3.make_check_quote = _make_check_quote
    agent_v3._demo_patched = True


def render_brief(brief, transcript):
    t = norm(transcript)
    st.subheader("Customer problem")
    st.write(brief["customer_problem"])

    st.subheader("Stakeholders")
    st.table([
        {"Name": s["name"], "Role": s["role"], "On the call": "Yes" if s["on_call"] else "No"}
        for s in brief["stakeholders"]
    ])

    st.subheader("Findings")
    for f in brief["findings"]:
        tag = "inferred" if f["inferred"] else "stated"
        st.markdown(f"**{f['category'].upper()}** · {tag}")
        st.write(f["text"])
        if f["evidence"]:
            ok = norm(f["evidence"]) in t
            st.caption(("✅ verified in transcript: " if ok else "❌ NOT FOUND in transcript: ") + f"“{f['evidence']}”")
        st.divider()

    st.subheader("Follow-up questions")
    for i, q in enumerate(brief["followup_questions"], 1):
        st.markdown(f"{i}. {q}")

    st.subheader("Suggested approach")
    st.write(brief["suggested_approach"])


st.title("Discovery Copilot")
st.caption("Turns a customer discovery call into a grounded brief. Every claim carries a quote that is checked against the transcript.")

# --- Sidebar controls ---
with st.sidebar:
    st.header("Setup")
    mode = st.radio("Mode", ["Agent (tools + loop)", "Workflow (single call)"])
    cases = sorted(d for d in glob.glob("cases/*") if os.path.isdir(d))
    names = [os.path.basename(d) for d in cases]
    choice = st.selectbox("Sample call", names + ["Paste my own"])
    run = st.button("Generate brief", type="primary")

if choice == "Paste my own":
    transcript = st.text_area("Paste a call transcript", height=300)
    expected = None
else:
    transcript = open(f"cases/{choice}/transcript.txt").read()
    exp_path = f"cases/{choice}/expected.json"
    expected = json.load(open(exp_path)) if os.path.exists(exp_path) else None
    with st.expander("Transcript", expanded=False):
        st.text(transcript)

if run:
    if not transcript.strip():
        st.warning("Add a transcript first.")
    else:
        agent_v3._demo_events.clear()
        with st.spinner("Working..."):
            if mode.startswith("Agent"):
                brief, stats = generate_brief_agent(transcript)
            else:
                brief, stats = generate_brief_workflow(transcript)
        st.session_state["result"] = {
            "brief": brief, "stats": stats, "transcript": transcript,
            "expected": expected, "events": list(agent_v3._demo_events), "mode": mode,
        }

res = st.session_state.get("result")
if res and res["brief"]:
    st.success(f"Brief generated ({res['mode']})")
    s = res["stats"]
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Model calls", s["steps"])
    c2.metric("Tool calls", s["tool_calls"])
    c3.metric("Input tokens", f"{s['input_tokens']:,}")
    c4.metric("Output tokens", f"{s['output_tokens']:,}")
    c5.metric("Seconds", s["seconds"])

    if res["events"]:
        st.subheader("What the agent did")
        for name, arg, out in res["events"]:
            if name == "check_quote":
                icon = "✅" if out.get("found") else "❌"
                st.markdown(f"{icon} `check_quote` — “{arg[:110]}”")
            else:
                notes = [r["note"] for r in out.get("results", [])]
                st.markdown(f"📘 `search_playbook` — “{arg}” → {', '.join(notes) or 'no match'}")

    if res["expected"]:
        results = run_checks(res["brief"], res["transcript"], res["expected"])
        passed = sum(ok for _, ok in results)
        st.subheader(f"Automated checks: {passed}/{len(results)} passed")
        with st.expander("See each check"):
            for name, ok in results:
                st.markdown(("✅ " if ok else "❌ ") + name)

    render_brief(res["brief"], res["transcript"])
elif res:
    st.error("No brief was returned. Try again.")
