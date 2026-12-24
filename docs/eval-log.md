# Evaluation log

Every change to chunking, retrieval, reranking, prompts or models is recorded here with measured
before and after numbers (see `.claude/skills/rag-change-with-evals`). Failed experiments are
recorded too.

The offline runner and four-case synthetic development set were introduced with the first retrieval
implementation. Its lexical baseline represents the simple pre-vector ranking baseline; production
embeddings and generated answer quality were not evaluated. Keep claims scoped to this sample.

| Date | Change | Hypothesis | Metric before | Metric after | Decision |
| --- | --- | --- | --- | --- | --- |
| 2026-12-24 | Offline mock-vector ranking baseline (`services/api/evals/golden_dev.jsonl`, 4 synthetic cases) | Mock-vector ranking should retain at least one relevant chunk in top 3, matching the lexical baseline | Lexical: Recall@3 1.00, MRR 1.00 | Mock vectors: Recall@3 1.00, MRR 1.00 ([report](../services/api/evals/results/retrieval-v1.json)) | Keep as an offline smoke baseline; no comparative gain or production-quality claim |
