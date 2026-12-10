from dotenv import load_dotenv
from runtime import ROOT, make_index

if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    index = make_index()
    try:
        for path in sorted((ROOT / "knowledge_docs").glob("*.md")):
            print(path.name, index.ingest(path, ROOT / "knowledge_docs"))
    finally:
        index.close()
