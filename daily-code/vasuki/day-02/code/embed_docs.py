
import os
import sys
from pathlib import Path
import json
import boto3

from dotenv import find_dotenv, load_dotenv


 
 
load_dotenv()                                # your .env: PARTICIPANT, TEAM_PREFIX, TENANT_TOKEN
load_dotenv(find_dotenv("bootcamp.env"))     # shared settings: role, model, guardrail, region



REGION = os.environ["AWS_REGION"]
MODEL_ID = os.environ["MODEL_ID"]
EMBED_MODEL_ID = os.environ["EMBED_MODEL_ID"]

# runtime_client = model_account_session().client("bedrock-runtime", region_name=REGION)
runtime_client = boto3.client("bedrock-runtime", region_name=REGION)

def chunk(text: str, chunk_size: int = 300) -> list[str]:
    """
    Splits the input text into chunks of the specified size.
    """
    return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]


def cosine(a, b) -> float:
    """
    Computes the cosine similarity between two vectors a and b.
    """
    dot_product = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x ** 2 for x in a) ** 0.5
    norm_b = sum(y ** 2 for y in b) ** 0.5
    return dot_product / (norm_a * norm_b) if norm_a and norm_b else 0.0



def embed(text: str) -> list[float]:
    """
    Returns the embedding vector for the given text using the Bedrock model.
    """
    response = runtime_client.invoke_model(
        modelId=EMBED_MODEL_ID,
        body=json.dumps({"inputText": text}),
        contentType="application/json",
        accept="application/json",
        guardrailIdentifier=os.environ["GUARDRAIL_ID"],
        guardrailVersion=os.environ["GUARDRAIL_VERSION"]
    )
    return json.loads(response["body"].read())["embedding"]



VOCAB = ["loan", "late", "fee", "payment", "upload", "pdf", "password", "reset", "appraisal", "collateral", "insurance"]

def fake_embed(text: str) -> list[float]:
    """
    Returns a fake embedding vector for the given text based on the VOCAB list.
    Each word in the VOCAB contributes to the embedding vector based on its presence in the text.
    """

    words = text.lower().split() # one count per word in VOCAB, in VOCAB order   <- you write this
    return [words.count(word) for word in VOCAB]  # one count per word in VOCAB, in VOCAB order

   
   
def build_index():
    chunks_db = []
    # 1. find the docs folder (Path(__file__)...)
    docs_path = Path(__file__).resolve().parents[1] / "docs"
    # 2. for each .txt file in it:
    #      read its text
    #      cut it with chunk(...)
    #      for each piece: build a dict {source, text, vector} and add it to chunks_db
    for txt_file in docs_path.glob("*.txt"):
        text = txt_file.read_text(encoding="utf-8").strip()
        for piece in chunk(text):
            chunks_db.append({
                "source": txt_file.name,
                "text": piece,
                "vector": embed(piece)
            })
    return chunks_db

if __name__ == "__main__":
    chunks_db = build_index()
    print(f"Built index with {len(chunks_db)} chunks from docs/*.txt")
    print(len(embed("hello")))
    question = "What happens if I pay my loan late?"                      # your test question
    q_vec = embed(question)               # embed the question, ONCE
    scored = []                           # will hold (score, chunk) pairs
    for item in chunks_db:
        score = cosine(q_vec, item["vector"])  # cosine between q_vec and the chunk's vector
        scored.append((score, item))       # add the pair
    scored.sort(key=lambda x: x[0], reverse=True)  # high to low, by the score
    for score, item in scored[:3]:
        print(f"Score: {score}, Source: {item['source']}")