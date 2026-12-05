# NeuroAlign AI

NeuroAlign AI is a thesis proof of concept for adaptive cognitive accessibility.
It transforms complex text into clearer, more structured, and more usable formats
through a multi-agent AI pipeline.

The project is not a diagnostic tool. Users choose support modes, not clinical
labels.

## Support modes

- **Attention support** — concise summaries, action checklists, priorities, and reduced noise.
- **Reading support** — shorter sentences, visual spacing, and text suitable for text-to-speech.
- **Explicit structure** — facts, assumptions, rules, conditional logic, and tables.
- **Numerical reasoning** — numerical data explained with analogies and chart-ready JSON.

## Architecture

```text
Streamlit UI          FastAPI / n8n
      \                  /
       \                /
        Shared Runner
             |
       LangGraph Pipeline
             |
 Profiler → Analyzer → Transformer → Visualizer
             |
 Markdown / Infographic / Metrics / Cost Summary
```

## Data layers

NeuroAlign AI separates personalization memory from research data.

- **ChromaDB** stores local preference summaries only when memory consent is enabled.
- **SQLite research database** stores anonymous research rows after explicit research consent and feedback submission.
- Original text is not stored in the research dataset.
- Cost logs are stored separately and do not include raw user text.

## Cost tracking

The app tracks token usage and estimated API cost per LLM agent call using a
LangChain callback. Tracked fields include agent and model names, input and output
tokens, total tokens, and estimated cost in USD.

## Local setup

Create and activate a virtual environment, then install the dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root and add your API key:

```dotenv
OPENAI_API_KEY=your_key_here
```

Run the Streamlit app:

```bash
streamlit run app.py
```

Run the FastAPI server:

```bash
uvicorn api:app --reload --port 8000
```

Open the interactive API documentation at <http://localhost:8000/docs>.

## n8n integration

The FastAPI layer exposes the same multi-agent pipeline for automation workflows.
The main endpoint is `POST /transform`.

Example request:

```json
{
  "text": "847 participants showed a statistically significant improvement after 12 weeks.",
  "modes": ["numerical", "structure"],
  "memory_consent": false,
  "research_consent": false,
  "metadata": {
    "source": "n8n"
  }
}
```

Import `n8n_workflow.json` into n8n as a starter workflow. The API also provides
`POST /webhook/n8n` for n8n Webhook node compatibility.

## Research framing

The project can support exploratory analysis of readability proxies before and
after AI transformation, including sentence length, Flesch Reading Ease, grade
level, Gunning Fog Index, user-rated usefulness, and selected support mode.
These metrics are readability proxies, not direct clinical measures of cognitive
load.

## Project status

Current status: MVP stabilization. Suggested next steps are to run local
Streamlit and FastAPI smoke tests, verify n8n workflow compatibility, refine the
prompts and Italian thesis framing, and add screenshots or a demo GIF for the
portfolio.
