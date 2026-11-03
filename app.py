"""
NeuroAlign AI — Streamlit UI
=============================
Human-facing interface. All pipeline logic lives in neuroalign/runner.py.
Run: streamlit run app.py
"""

import streamlit as st
from dotenv import load_dotenv

from neuroalign.runner import run_pipeline, PipelineInput, PipelineOutput
from neuroalign.ui.mermaid import render_mermaid
from neuroalign.metrics import flesch_label
from neuroalign.research_db import load_dataframe, export_csv
from neuroalign.cost_tracker import total_cost_today


load_dotenv()

# ── Page config ────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="NeuroAlign AI",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .main .block-container {
        max-width: 900px;
        padding-top: 2rem;
    }

    .stTextArea textarea {
        font-size: 15px;
        line-height: 1.7;
    }

    h1 {
        font-weight: 600 !important;
    }
</style>
""", unsafe_allow_html=True)


# ── Session state initialization ───────────────────────────────────────────────

defaults = {
    "output": None,
    "research_decision": None,
    "research_invitation_pending": False,
    "execute_transform": False,
    "research_submitted": False,
    "modes_to_transform": None,
    "demographics": {},
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ── Sidebar ──────────────────────────────────────────────────────────────────

with st.sidebar:

    st.markdown("## 🧠 Support Mode")
    st.caption("Choose one type of support.")

    selected_mode = st.radio(
        "Support",
        [
            "🎯 Attention Support",
            "📖 Reading Support",
            "🔲 Explicit Structure",
            "🔢 Numerical Reasoning",
        ],
        label_visibility="collapsed",
    )

    mode_map = {
        "🎯 Attention Support": "attention",
        "📖 Reading Support": "reading",
        "🔲 Explicit Structure": "structure",
        "🔢 Numerical Reasoning": "numerical",
    }

    modes = [mode_map[selected_mode]]

    with st.expander("⚙️ Advanced settings", expanded=False):

        reading_density = st.select_slider(
            "Reading density",
            options=["very low", "low", "medium", "high"],
            value="low",
        )

        structure_level = st.select_slider(
            "Structure level",
            options=["low", "medium", "high", "very high"],
            value="high",
        )

        visual_support = st.select_slider(
            "Visual support",
            options=["low", "medium", "high"],
            value="high",
        )

    if "reading_density" not in st.session_state:
        reading_density = "low"
        structure_level = "high"
        visual_support = "high"

    st.divider()

    st.markdown("## 💾 Memory & Personalization")

    memory_consent = st.checkbox(
        "Remember my preferences",
        value=False,
        help=(
            "Stores transformation preferences locally to personalize "
            "future sessions. Original text is not stored."
        ),
    )

    st.caption(
        "Memory is optional and independent of participation "
        "in the research study."
    )

    st.divider()

    st.caption(
        "NeuroAlign AI — Thesis PoC\n"
        "Not a diagnostic tool."
    )


# ── Research consent dialog ───────────────────────────────────────────────────

@st.dialog("📋 Contribute to our research")
def research_consent_dialog():

    st.markdown(
        """
        Your experience can help us evaluate NeuroAlign AI
        and improve cognitive accessibility.

        Participation is voluntary. You can use all features
        without participating in the study.
        """
    )

    st.divider()

    st.markdown("**Would you like to participate?**")

    participate = st.button(
        "Yes, I agree to participate",
        type="primary",
        use_container_width=True,
    )

    decline = st.button(
        "No, I decline participation",
        use_container_width=True,
    )

    if participate:
        st.session_state["research_invitation_pending"] = False
        st.session_state["research_decision"] = "yes"
        st.session_state["show_demographics"] = True
        st.rerun()

    if decline:
        st.session_state["research_invitation_pending"] = False
        st.session_state["research_decision"] = "no"
        st.session_state["show_demographics"] = False
        st.session_state["execute_transform"] = True
        st.rerun()


# ── Demographics dialog ──────────────────────────────────────────────────────

@st.dialog("📋 Research Study — Participant information")
def demographics_dialog():

    st.markdown(
        """
        Thank you for agreeing to participate.

        Please provide the following optional demographic information
        to help contextualize the research results.
        """
    )

    with st.form("research_demographics_form"):

        age_range = st.selectbox(
            "Age range",
            ["18-24", "25-34", "35-44", "45-54", "55+"],
            index=None,
            placeholder="Select...",
        )

        gender = st.selectbox(
            "Gender",
            ["F", "M", "Non-binary", "Prefer not to say"],
            index=None,
            placeholder="Select...",
        )

        education_level = st.selectbox(
            "Education",
            ["High school", "Bachelor", "Master", "PhD", "Other"],
            index=None,
            placeholder="Select...",
        )

        occupation_type = st.selectbox(
            "Occupation",
            [
                "Student",
                "Academic / Researcher",
                "Tech / Engineering",
                "Healthcare",
                "Creative / Arts",
                "Other",
            ],
            index=None,
            placeholder="Select...",
        )

        submitted = st.form_submit_button(
            "Continue to transformation",
            type="primary",
            use_container_width=True,
        )

    if submitted:

        demographics = {
            "age_range": age_range or "Not specified",
            "gender": gender or "Not specified",
            "education_level": education_level or "Not specified",
            "occupation_type": occupation_type or "Not specified",
        }

        st.session_state["demographics"] = demographics
        st.session_state["research_decision"] = "yes"
        st.session_state["show_demographics"] = False
        st.session_state["execute_transform"] = True

        st.rerun()


# ── Main panel ────────────────────────────────────────────────────────────────

st.title("NeuroAlign AI 🧠")

st.markdown(
    "*Adaptive content transformer for cognitive accessibility.*"
)

st.markdown("### 1. Input")

raw_input = st.text_area(
    "Paste your content here:",
    height=320,
    placeholder=(
        "Paste an article, academic text, task list, "
        "or any complex content..."
    ),
)

uploaded = st.file_uploader(
    "Or upload a .txt or .pdf file:",
    type=["txt", "pdf"],
    label_visibility="collapsed",
)

if uploaded:

    if uploaded.type == "text/plain":

        raw_input = uploaded.read().decode("utf-8")
        st.success(f"File loaded: {len(raw_input)} characters.")

    else:

        try:
            from pypdf import PdfReader

            reader = PdfReader(uploaded)

            raw_input = " ".join(
                page.extract_text() or ""
                for page in reader.pages
            )

            st.success(f"PDF loaded: {len(raw_input)} characters.")

        except ImportError:

            st.error("Install pypdf: pip install pypdf")


if not modes:
    st.info("Select at least one support mode in the sidebar.")


run = st.button(
    "✨ Transform Content",
    type="primary",
    disabled=(not raw_input.strip() or not modes),
)


# ── Transformation trigger ───────────────────────────────────────────────────

if run and raw_input.strip() and modes:

    # Store input before opening the research dialog.
    st.session_state["pending_input"] = raw_input
    st.session_state["pending_modes"] = modes

    if st.session_state["research_decision"] is None:

        st.session_state["research_invitation_pending"] = True

    elif st.session_state["research_decision"] == "yes":

        st.session_state["show_demographics"] = True

    else:

        st.session_state["execute_transform"] = True


# ── Show research dialog when needed ────────────────────────────────────────

if st.session_state["research_invitation_pending"]:

    research_consent_dialog()


if st.session_state.get("show_demographics", False):

    demographics_dialog()


# ── Run pipeline ────────────────────────────────────────────────────────────

if st.session_state["execute_transform"]:

    st.session_state["execute_transform"] = False

    text_to_transform = st.session_state.get("pending_input", "")
    modes_to_transform = st.session_state.get("pending_modes", modes)

    st.session_state["modes_to_transform"] = modes_to_transform

    research_consent = (
        st.session_state["research_decision"] == "yes"
    )

    demographics = (
        st.session_state.get("demographics", {})
        if research_consent
        else {}
    )

    inp = PipelineInput(
        text=text_to_transform,
        modes=modes_to_transform,
        reading_density=reading_density,
        structure_level=structure_level,
        visual_support=visual_support,
        memory_consent=memory_consent,
        research_consent=research_consent,
        demographics=demographics,
        source="streamlit",
    )

    with st.status(
        "Running NeuroAlign pipeline...",
        expanded=False,
    ) as status:

        output = run_pipeline(inp)

        if output.status == "error":

            status.update(
                label=f"❌ Error: {output.error}",
                state="error",
            )

        else:

            status.update(
                label="✅ Transformation complete!",
                state="complete",
            )

    st.session_state["output"] = output
    st.session_state["research_submitted"] = False

    st.rerun()


# ── Output ─────────────────────────────────────────────────────────────────

output: PipelineOutput = st.session_state.get("output")


if output is not None:

    if output.status == "error":

        st.error(f"Pipeline error: {output.error}")

    else:

        st.divider()

        st.markdown("## 2. Your transformed content")

        # Content analysis
        if output.content_analysis:

            with st.expander(
                "🔬 Content Analysis",
                expanded=False,
            ):

                col1, col2 = st.columns(2)

                with col1:

                    st.markdown(
                        f"**Type:** "
                        f"{output.content_analysis.get('document_type', '—')}"
                    )

                    st.markdown(
                        f"**Cognitive load:** "
                        f"{output.content_analysis.get('cognitive_load', '—')}"
                    )

                    st.markdown(
                        f"**Topic:** "
                        f"{output.content_analysis.get('main_topic', '—')}"
                    )

                with col2:

                    for action in output.content_analysis.get(
                        "actions", []
                    ):
                        st.markdown(f"- {action}")

                    for deadline in output.content_analysis.get(
                        "deadlines", []
                    ):
                        st.markdown(f"⏰ {deadline}")


        # Readability metrics
        rd = output.readability

        if rd:

            with st.expander(
                "📊 Readability Analysis",
                expanded=False,
            ):

                st.caption(
                    "Flesch: higher = easier. "
                    "Grade/Fog: lower = more accessible."
                )

                c1, c2, c3, c4 = st.columns(4)

                c1.metric(
                    "Flesch Ease",
                    f"{rd.get('flesch_ease_after', 0):.1f}",
                    f"{rd.get('flesch_ease_delta', 0):+.1f}",
                )

                c2.metric(
                    "Grade Level",
                    f"{rd.get('grade_level_after', 0):.1f}",
                    f"{rd.get('grade_level_delta', 0):+.1f}",
                    delta_color="inverse",
                )

                c3.metric(
                    "Fog Index",
                    f"{rd.get('fog_after', 0):.1f}",
                    f"{rd.get('fog_delta', 0):+.1f}",
                    delta_color="inverse",
                )

                c4.metric(
                    "Avg sentence",
                    f"{rd.get('sentence_len_after', 0):.1f}w",
                    f"{rd.get('sentence_len_delta', 0):+.1f}",
                    delta_color="inverse",
                )

                st.caption(
                    f"Before: *{flesch_label(rd.get('flesch_ease_before', 0))}* "
                    f"→ After: *{flesch_label(rd.get('flesch_ease_after', 0))}*"
                )

                import csv
                import io

                buf = io.StringIO()

                writer = csv.DictWriter(
                    buf,
                    fieldnames=list(rd.keys()),
                )

                writer.writeheader()
                writer.writerow(rd)

                st.download_button(
                    "⬇️ Export metrics CSV",
                    buf.getvalue(),
                    "neuroalign_metrics.csv",
                    "text/csv",
                )


        # Attention mode
        if st.session_state["modes_to_transform"] == ["attention"]:

            if output.infographic_bytes:

                st.markdown("### 🧠 Your infographic")

                st.image(
                    output.infographic_bytes,
                    use_container_width=True,
                )

                st.download_button(
                    "⬇️ Download infographic (PNG)",
                    data=output.infographic_bytes,
                    file_name="neuroalign_infographic.png",
                    mime="image/png",
                )

                with st.expander(
                    "📄 Adapted text (accessible alternative)",
                    expanded=False,
                ):

                    st.markdown(output.final_markdown)

            else:

                if output.infographic_error:

                    st.warning(
                        "The infographic could not be generated. "
                        "Your adapted text is available below. "
                        "Details: " + output.infographic_error
                    )

                st.markdown("### 📄 Transformed Content")
                st.markdown(output.final_markdown)

        else:

            st.markdown("### 📄 Transformed Content")

            if output.mermaid_diagram:

                st.markdown("### 🗺️ Visual Map")

                render_mermaid(output.mermaid_diagram)

                st.divider()

            st.markdown(output.final_markdown)


        # Chart data
        if output.chart_data and output.chart_data.get("data_points"):

            st.divider()

            st.markdown("### 📊 Data Summary")

            st.json(output.chart_data)


        # Cost & tokens
        cost = output.cost

        if cost:

            with st.expander(
                "💰 Cost & tokens",
                expanded=False,
            ):

                c1, c2, c3, c4 = st.columns(4)

                c1.metric(
                    "Total cost",
                    f"${cost.get('total_usd', 0):.5f}",
                )

                c2.metric(
                    "Total tokens",
                    f"{cost.get('total_tokens', 0):,}",
                )

                c3.metric(
                    "Agent calls",
                    len(cost.get("per_agent", [])),
                )

                c4.metric(
                    "Most expensive",
                    cost.get("most_expensive_agent", "—"),
                )

                st.caption(
                    f"Total cost today: ${total_cost_today():.4f}"
                )

                if st.session_state["modes_to_transform"] == ["attention"] and output.infographic_bytes:

                    st.caption(
                        "Note: image-generation API cost is not included "
                        "in this token-cost total."
                    )


        # Downloads
        st.divider()

        col_a, col_b = st.columns(2)

        with col_a:

            st.download_button(
                "⬇️ Download Markdown",
                output.final_markdown,
                "neuroalign_output.md",
                "text/markdown",
            )

        with col_b:

            if output.mermaid_diagram:

                st.download_button(
                    "⬇️ Download Mermaid",
                    output.mermaid_diagram,
                    "neuroalign_diagram.mmd",
                    "text/plain",
                )


        # ── Research feedback ────────────────────────────────────────────────

        if (
            st.session_state["research_decision"] == "yes"
            and output.save_research
            and not st.session_state["research_submitted"]
        ):

            st.divider()

            st.markdown("## 3. Your feedback matters")

            st.caption(
                "Your feedback helps evaluate NeuroAlign AI. "
                "One research record will be saved when you submit."
            )

            usefulness = st.select_slider(
                "How useful was this transformation?",
                options=[1, 2, 3, 4, 5],
                value=3,
                format_func=lambda x: {
                    1: "1 — Not useful",
                    2: "2 — Slightly useful",
                    3: "3 — Moderately useful",
                    4: "4 — Very useful",
                    5: "5 — Extremely useful",
                }[x],
            )

            feedback = st.text_area(
                "Comments (optional):",
                height=100,
                placeholder=(
                    "What worked well? What could be improved?"
                ),
            )

            if st.button(
                "✅ Submit research feedback",
                type="primary",
            ):

                output.save_research(
                    subjective_usefulness=usefulness,
                    open_feedback=feedback,
                )

                st.session_state["research_submitted"] = True

                st.success(
                    "Thank you! Your feedback has been submitted."
                )

        elif st.session_state["research_decision"] == "no":

            st.caption(
                "You are using NeuroAlign AI without contributing "
                "research data. Thank you for trying the tool!"
            )


# ── Researcher dataset export ────────────────────────────────────────────────

with st.sidebar:

    with st.expander(
        "🔬 Research dataset export (thesis author only)",
        expanded=False,
    ):

        df = load_dataframe()

        if df.empty:

            st.info("No sessions collected yet.")

        else:

            st.dataframe(
                df,
                use_container_width=True,
            )

            st.download_button(
                "⬇️ Export full dataset CSV",
                export_csv(),
                "neuroalign_dataset.csv",
                "text/csv",
            )

            st.caption(
                f"{len(df)} sessions collected."
            )
