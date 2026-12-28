from functools import lru_cache
from pathlib import Path

from langchain_core.tools import tool
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_community.vectorstores import FAISS

from chatbot.config import FAISS_INDEX_DIR


@lru_cache(maxsize=1)
def get_rag_retriever():
    """
    Load the existing FAISS index only once.
    """

    if not (FAISS_INDEX_DIR / "index.faiss").exists():
        raise FileNotFoundError(
            f"FAISS index not found at: {FAISS_INDEX_DIR}. "
            "Run the RAG indexing notebook first."
        )

    if not (FAISS_INDEX_DIR / "index.pkl").exists():
        raise FileNotFoundError(
            "FAISS index metadata (index.pkl) is missing."
        )

    embeddings = GoogleGenerativeAIEmbeddings(
        model="gemini-embedding-001"
    )

    vector_store = FAISS.load_local(
        str(FAISS_INDEX_DIR),
        embeddings,
        allow_dangerous_deserialization=True,
    )

    return vector_store.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 4},
    )


@tool
def rag_tool(query: str) -> str:
    """
    Retrieve relevant information from the indexed PDF knowledge base.

    Use this tool for concepts, definitions, explanations,
    and factual information expected to exist in indexed PDFs.

    Do not use it for general internet searches,
    current events, or unrelated questions.
    """

    try:

        retriever = get_rag_retriever()

        documents = retriever.invoke(query)

        if not documents:
            return (
                "No relevant information was found "
                "in the indexed documents."
            )

        formatted_documents = []

        for index, document in enumerate(documents, start=1):

            source = document.metadata.get(
                "source",
                "Unknown source",
            )

            # PyPDFLoader uses zero-based page numbering.
            page = document.metadata.get("page", None)

            if isinstance(page, int):
                page += 1
            else:
                page = "Unknown"

            source_name = Path(str(source)).name

            formatted_documents.append(
                f"Document {index}\n"
                f"[SOURCE: {source_name} | PAGE: {page}]\n"
                f"Content:\n{document.page_content}"
            )

        return "\n\n".join(formatted_documents)

    except FileNotFoundError as error:
        return f"RAG configuration error: {error}"

    except Exception as error:
        return (
            "RAG retrieval failed. "
            f"Error: {type(error).__name__}: {error}"
        )