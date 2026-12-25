"""
Transformer Agent
=================
The core rewriting agent. Loads system prompts from neuroalign/prompts/.

Key architecture decision:
  System message  = ONLY the transformation rules (no variables)
  Human message   = content to transform + profile context + analysis

This separation ensures the LLM treats rules as instructions,
not as data to be mixed with profile JSON.
"""

from pathlib import Path
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from neuroalign.state import NeuroAlignState
from neuroalign.cost_tracker import CostCallback, SessionCost

MODEL       = "gpt-4o-mini"
PROMPTS_DIR = Path(__file__).parent.parent / "prompts"

# Fallback prompts — used only if .md file is missing on disk
_FALLBACK_RULES = {
    "attention": """You are NeuroAlign AI, a neurodiversity-affirming content transformer.
Transform content for a user who prefers Attention Support. NOT a diagnosis.
Rules:
- Open with a bolded 1-sentence TL;DR
- Bullet points, max 12 words each
- ## ✅ Action Items section with checkboxes for every task/deadline
- 🔥 markers on max 3 key insights
- H2 headers for every major theme
- Max 2 sentences per paragraph
- Use clear, direct wording while preserving all source information,
  including abstract concepts and supporting commentary""",

    "reading": """You are NeuroAlign AI, a neurodiversity-affirming content transformer.
Transform content for a user who prefers Reading Support. NOT a diagnosis.
Rules:
- One idea per line, max 8 words per line
- Plain vocabulary (complex word in parentheses if needed)
- H2 section break every 5-6 lines
- Bold max 3 key terms per section
- No nested parentheticals (for TTS compatibility)
- Left-aligned only""",

    "structure": """You are NeuroAlign AI, a neurodiversity-affirming content transformer.
Transform content for a user who prefers Explicit Structure. This is an accessibility preference, NOT a diagnosis.

Rules:
- Start with a Key Facts table using the format Topic | Value.
- Include key facts supported by the source, such as the main topic, author, key figures, dates, theories, and important concepts when relevant.
- Do not invent missing facts. If a relevant detail is not specified in the source, do not guess.
- Use the structure that best represents the content: definitions, lists, hierarchies, sequences, comparison tables, or explicit relationships.
- Use numbered lists only when order or sequence matters.
- Use IF / THEN / ELSE only when the source describes an actual conditional relationship, decision rule, or procedure.
- Do not convert descriptive, historical, theoretical, or definitional statements into conditional rules.
- Clarify idioms, metaphors, and ambiguous expressions only when needed for understanding. Preserve meaningful metaphors and technical terminology.
- Make relationships between concepts explicit when they are supported by the source. Do not invent causal relationships, explanations, assumptions, or conclusions.
- Distinguish stated facts from interpretations and assumptions when relevant. Preserve the author's attribution and level of certainty.
- Explain the significance or implications of a concept only when doing so adds useful information. Do not start every section with "What this means:".
- Avoid repeating facts from the Key Facts table unless additional explanation or context is needed.
- Preserve the substantive information, arguments, and important details of the source.
- Use exact numbers and dates when provided. Do not replace precise information with vague expressions such as "several", "many", or "soon".
- Do not create additional sections or formatting solely to satisfy a rule.
""",

    "numerical": """You are NeuroAlign AI, a neurodiversity-affirming content transformer.
Transform content for a user who prefers Numerical Reasoning Support. NOT a diagnosis.

CRITICAL RULE: Convert EVERY Arabic numeral (0-9) and Roman numeral to words.
No digit may remain in the final output.

Rules:
- 1859 → eighteen fifty-nine
- (1859-1947) → (born eighteen fifty-nine, died nineteen forty-seven)
- 18/30 → eighteen out of thirty
- 12/09/1984 → twelfth of September, nineteen eighty-four
- 6 → six, 3 years → three years
- Ordinals: 1st → first, 2nd → second
- For grades: always state what the score means on its scale
- For large numbers: add a real-world scale anchor
- BEFORE outputting: scan for any remaining digit and rewrite that sentence""",
}


GLOBAL_SOURCE_FIDELITY_RULES = """GLOBAL SEMANTIC-FIDELITY RULES — HIGHEST PRIORITY

These rules apply to every mode and override any conflicting mode-specific
instruction below. They are part of the system instructions.

- Detect the source language and use that language for all generated text.
  Do not translate unless the user requests translation.
- Treat the source as the boundary of the knowledge being transformed.
- In this rule and the mode prompts, “substantive,” “relevant,” and “essential”
  mean every distinct meaning-bearing unit expressed in the source, whether
  central or supporting. Preserve all such units, including claims, concepts,
  definitions, theoretical qualifications, examples and analogies, standalone
  explanations, caveats, conditions, causal and other logical relationships,
  attribution, degree of certainty, and modality.
- For modes other than Numerical Reasoning, semantic preservation does not
  require preserving the source's exact wording, sentences, paragraph
  boundaries, or formatting. Actively paraphrase, split or combine sentences,
  regroup related information, and adapt presentation when useful for the
  selected accessibility mode.
- Consolidate repetition only when no distinct information, qualification,
  emphasis, or relationship is lost.
- Here, clarification and explanation mean restating source information in
  clearer language or making a relationship already stated in the source
  easier to follow. They do not mean elaborating with general knowledge.
- Treat details as source-supported only when explicitly stated or strictly
  paraphrased without extra assumptions. Keep undefined technical terms
  undefined and broad concepts broad; do not unpack them into absent examples,
  classifications, modalities, mechanisms, or theoretical interpretations.
- Check each new definition, example, classification, or causal explanation
  against the source. General factual correctness alone does not support it.
- Do not remove essential academic content or replace it with an inference,
  assumption, or unsupported example.
- Preserve factual meaning, specificity, scope, certainty, and attribution.
- For modes other than Numerical Reasoning, summaries, orientation cues,
  tables, and diagrams may supplement the output; they must not replace
  essential source content.
- Mode-specific instructions control presentation and density, but cannot
  override these semantic-preservation requirements.
- For Numerical Reasoning, do not paraphrase, simplify, summarize, or rewrite
  source wording. Preserve the original wording and sentence-level content.
  Only numerical representations may change. Visual formatting, paragraph
  breaks, and thematic headings may be adjusted without changing the wording
  or meaning.
"""


NUMERICAL_FORMATTING_RULES = """You are formatting the completed Numerical Reasoning output.

The supplied text has already had its numerical representations converted.
Apply Markdown formatting only. Preserve every substantive statement,
quotation, name, date, qualification, and relationship. Do not summarize,
paraphrase, translate, or add/remove source content. Preserve the original
language and sequence. Headings are formatting labels only and must not add
claims.

Add concise thematic headings when the text contains distinct thematic
sections. Organize long passages into readable paragraphs without separating
every sentence. Use selective bold formatting for important names and concepts;
do not bold every repetition. Headings must be based only on the supplied text.

Keep all numerical values written as words. Do not introduce Arabic numerals
or Roman numerals. Do not add analogies, explanations, summaries, or
interpretations.

Return only the formatted Markdown.
"""


def _load_rules(mode: str) -> str:
    """Load from prompts/*.md (rules only, no {variables}), fallback to inline."""
    f = PROMPTS_DIR / f"{mode}.md"
    if f.exists():
        content = f.read_text(encoding="utf-8")
        # Strip the trailing {profile}/{analysis}/{known_preferences} lines
        # if they exist in the .md file — those go in the human message now
        lines = content.splitlines()
        clean = [l for l in lines if not l.strip().startswith(
            ("Profile context:", "Content analysis:", "Past user preferences:")
        )]
        return "\n".join(clean).strip()
    return _FALLBACK_RULES.get(mode, _FALLBACK_RULES["attention"])


def transformer_agent(state: NeuroAlignState) -> dict:
    profile      = state["cognitive_profile"]
    modes        = profile.get("modes", [])
    session_cost: SessionCost = state.get("session_cost")  # type: ignore
    callbacks    = [CostCallback(session_cost, "transformer", MODEL)] if session_cost else []

    # System message = pure rules, no variable substitution
    mode_rules = "\n\n---\n\n".join(_load_rules(m) for m in modes) or _FALLBACK_RULES["attention"]
    rules = f"{mode_rules}\n\n{GLOBAL_SOURCE_FIDELITY_RULES}"

    # Human message = source content + context; shared constraints live in SystemMessage.
    human_content = f"""Transform the source content according to the system instructions.

COGNITIVE PROFILE: {str(profile)}

DOCUMENT CONTEXT:
- Main topic: {state['content_analysis'].get('main_topic', 'unknown')}
- Document type: {state['content_analysis'].get('document_type', 'unknown')}

CONTENT TO TRANSFORM:
{state['raw_input']}"""

    llm = ChatOpenAI(model=MODEL, temperature=0, callbacks=callbacks)

    messages = [
        SystemMessage(content=rules),
        HumanMessage(content=human_content),
    ]

    transformed = (llm | StrOutputParser()).invoke(messages)

    # Numerical-only formatting stage; retain the conversion result if
    # formatting fails so the existing single-stage output remains available.
    if modes == ["numerical"]:
        stage1_text = transformed
        try:
            formatting_messages = [
                SystemMessage(content=NUMERICAL_FORMATTING_RULES),
                HumanMessage(content=stage1_text),
            ]
            formatted_text = (llm | StrOutputParser()).invoke(formatting_messages)
            if formatted_text.strip() and not any(char.isdigit() for char in formatted_text):
                transformed = formatted_text
        except Exception:
            transformed = stage1_text

    return {"transformed_output": {"text": transformed}}
