
import numpy as np

from sentence_transformers import SentenceTransformer


MODEL_NAME = "intfloat/multilingual-e5-small"


class E5EmbeddingModel:

    def __init__(
        self,
        model_name=MODEL_NAME,
        device="cpu"
    ):

        self.model_name = model_name
        self.device = device

        print("Loading embedding model...")
        print(f"Model: {self.model_name}")
        print(f"Device: {self.device}")

        self.model = SentenceTransformer(
            self.model_name,
            device=self.device
        )

        self.model.max_seq_length = 512

        self.dimension = (
            self.model
            .get_sentence_embedding_dimension()
        )

        print("Embedding model loaded.")
        print(f"Dimensions: {self.dimension}")

    def encode_query(self, query):

        if not isinstance(query, str):
            raise TypeError(
                "Query must be a string."
            )

        query = query.strip()

        if not query:
            raise ValueError(
                "Query cannot be empty."
            )

        formatted_query = f"query: {query}"

        embedding = self.model.encode(
            [formatted_query],
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False
        )

        return np.asarray(
            embedding[0],
            dtype=np.float32
        )

    def encode_documents(
        self,
        documents,
        batch_size=16
    ):

        if not documents:
            return np.empty(
                (0, self.dimension),
                dtype=np.float32
            )

        formatted_documents = [
            f"passage: {document}"
            for document in documents
        ]

        embeddings = self.model.encode(
            formatted_documents,
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False
        )

        return np.asarray(
            embeddings,
            dtype=np.float32
        )
