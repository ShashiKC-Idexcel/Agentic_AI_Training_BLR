"""Lab 3b Part B - Agent with Prompt-Based Document Retrieval

This version uses Claude Sonnet 4.6's semantic understanding for retrieval
instead of Titan embeddings. The agent receives all document chunks in context
and selects relevant ones using its native intelligence.

This demonstrates an alternative RAG pattern that doesn't require embedding models.
"""

import os
import sys
from pathlib import Path
from dotenv import find_dotenv, load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel

# Load environment
load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

# Import from Lab 1 for cross-account session
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "day-1"))
from lab1_model import model_account_session

# Import ex11 for chunking
bootcamp_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(bootcamp_root / "practice" / "exercises"))
from ex11_chunk_and_rank import chunk_text

# Configuration
MODEL_ID = os.environ["MODEL_ID"]
GUARDRAIL_ID = os.environ["GUARDRAIL_ID"]
GUARDRAIL_VERSION = os.environ["GUARDRAIL_VERSION"]
DOCS_DIR = Path(__file__).resolve().parents[1] / "docs"

# Global document store
DOCUMENT_CHUNKS = []


def initialize_document_store():
    """Load and chunk all documents at startup."""
    global DOCUMENT_CHUNKS
    
    if DOCUMENT_CHUNKS:
        return
    
    print("📂 Initializing document store...")
    
    txt_files = list(DOCS_DIR.glob("*.txt"))
    
    if not txt_files:
        print(f"⚠️  No documents found in {DOCS_DIR}")
        return
    
    print(f"   Found {len(txt_files)} documents")
    
    # Load and chunk each document
    for txt_file in txt_files:
        text = txt_file.read_text(encoding="utf-8")
        chunks = chunk_text(text, max_chars=2500)
        
        print(f"   📄 {txt_file.name}: {len(chunks)} chunks")
        
        for i, chunk in enumerate(chunks):
            DOCUMENT_CHUNKS.append({
                "source": txt_file.name,
                "chunk_index": i,
                "text": chunk
            })
    
    print(f"✅ Document store initialized: {len(DOCUMENT_CHUNKS)} chunks")


@tool
def search_docs(query: str, top_k: int = 3) -> list[dict]:
    """Search CYNC LOS documentation for information relevant to the query.
    
    This tool provides access to documentation about CYNC LOS features and concepts.
    
    Use this when the user asks:
    - "How does [feature] work?"
    - "What is [concept]?"
    - "Tell me about [module]"
    - Questions about system capabilities
    
    DO NOT use for:
    - Live loan data or status
    - Current borrower information
    
    The tool returns relevant document chunks. You should:
    - Answer ONLY from the returned text
    - Always cite the source document
    - Say clearly if the docs don't contain the answer
    
    Args:
        query: User's question
        top_k: Number of chunks to return (default: 3)
    
    Returns:
        List of relevant chunks with source, chunk_index, text, relevance_note
    """
    if not DOCUMENT_CHUNKS:
        initialize_document_store()
    
    if not DOCUMENT_CHUNKS:
        return [{
            "error": "no_documents",
            "message": "No documentation currently loaded."
        }]
    
    # Return all chunks with metadata
    # Claude will use its semantic understanding to find relevant ones
    all_docs = []
    for doc in DOCUMENT_CHUNKS:
        all_docs.append({
            "source": doc["source"],
            "chunk_index": doc["chunk_index"],
            "text": doc["text"][:1000] + ("..." if len(doc["text"]) > 1000 else ""),  # Preview
            "full_text": doc["text"]  # Full text for Claude to analyze
        })
    
    # Return all chunks - Claude will select relevant ones
    return {
        "query": query,
        "available_documents": all_docs,
        "instruction": f"Review the {len(all_docs)} document chunks above and select the {top_k} most relevant to answer the query. Cite the source (filename) in your answer."
    }


def build_agent() -> Agent:
    """Build agent with search_docs tool."""
    
    # Enhanced system prompt for prompt-based retrieval
    system_prompt = """You are a helpful assistant for CYNC LOS (Loan Origination System).

You have access to documentation via the search_docs tool. When you use this tool:

1. **Review all returned document chunks carefully**
2. **Select the most relevant chunks** for the user's question
3. **Answer ONLY from the selected chunks** - do not add information not in the docs
4. **Always cite your source**: "According to [filename]..." or "From the [module] documentation..."
5. **If no relevant information found**: Say clearly "I don't have information about that in the documentation"

## When to Search

- User asks "How does [feature] work?"
- User asks "What is [concept]?"
- User needs explanations of CYNC LOS modules

## When NOT to Search

- Questions about live loan data (would need API calls)
- General knowledge you already have

## Response Style

- Be concise and clear
- Structure complex answers with bullet points
- Always acknowledge the source
- Never make up information not in the docs

## Example

User: "What types of covenants exist?"
You: [call search_docs, review chunks, find covenants.txt has the answer]
You: "According to the covenants documentation, CYNC LOS supports three types of covenants:
1. Financial Covenants - based on financial ratios like DSCR
2. Operational Covenants - about business operations
3. Negative Covenants - restrictions on borrower actions

The Covenant Assist agent helps track compliance and generate breach notifications."
"""
    
    # Build Bedrock model
    model = BedrockModel(
        model_id=MODEL_ID,
        boto_session=model_account_session(),
        guardrail_id=GUARDRAIL_ID,
        guardrail_version=GUARDRAIL_VERSION
    )
    
    # Build agent
    agent = Agent(
        model=model,
        tools=[search_docs],
        system_prompt=system_prompt
    )
    
    return agent


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "What are the different types of covenants in CYNC LOS?"
    
    print(f"\n🔍 Question: {question}\n")
    print("🧠 Using Claude Sonnet 4.6 semantic understanding for retrieval")
    print("   (No embedding model required!)\n")
    
    # Initialize document store
    initialize_document_store()
    
    # Build agent
    print("\n🤖 Building agent...")
    agent = build_agent()
    
    # Invoke agent
    print("\n💬 Agent response:")
    print("=" * 80)
    result = agent(question)
    print(result)
    print("=" * 80)
