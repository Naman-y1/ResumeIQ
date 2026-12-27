"""Local semantic & conceptual similarity engine alongside scikit-learn TF-IDF.

Maps conceptual capability phrases across resumes and job descriptions (for example,
matching "container orchestration" in a posting with "Kubernetes" or "Docker Compose"
in a resume) while reporting every matched concept transparently.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Curated conceptual capability clusters: phrases within a cluster express closely related capabilities
CONCEPT_CLUSTERS: list[dict[str, Any]] = [
    {
        "name": "Containerization & Orchestration",
        "phrases": [
            "docker", "dockerfile", "docker compose", "container", "containers", "containerization",
            "container orchestration", "kubernetes", "k8s", "helm", "eks", "gke", "ecs", "pod", "openshift",
        ],
    },
    {
        "name": "Backend APIs & Web Services",
        "phrases": [
            "rest api", "rest apis", "restful", "web api", "web services", "http endpoints",
            "backend api", "backend services", "graphql", "flask", "fastapi", "django", "express",
            "spring boot", "asp.net", "microservice", "microservices",
        ],
    },
    {
        "name": "Relational Databases & Query Tuning",
        "phrases": [
            "mysql", "postgresql", "postgres", "sql", "relational database", "relational databases",
            "database schema", "data modeling", "query optimization", "indexing", "acid transactions",
            "sqlalchemy", "alembic", "migrations", "oracle", "sql server", "sqlite",
        ],
    },
    {
        "name": "Caching & Event Streaming",
        "phrases": [
            "redis", "memcached", "caching", "in-memory cache", "message queue", "event-driven",
            "event streaming", "kafka", "rabbitmq", "celery", "async worker", "pub/sub",
        ],
    },
    {
        "name": "Automated Testing & Quality",
        "phrases": [
            "pytest", "unit testing", "unit tests", "integration testing", "automated testing",
            "test coverage", "tdd", "test-driven", "jest", "playwright", "cypress", "selenium", "qa automation",
        ],
    },
    {
        "name": "CI/CD & Release Automation",
        "phrases": [
            "ci/cd", "continuous integration", "continuous delivery", "continuous deployment",
            "github actions", "gitlab ci", "jenkins", "build pipeline", "deployment pipeline",
            "release automation", "automated deployment",
        ],
    },
    {
        "name": "Cloud Platforms & Infrastructure as Code",
        "phrases": [
            "aws", "amazon web services", "azure", "gcp", "google cloud", "cloud infrastructure",
            "cloud native", "terraform", "infrastructure as code", "cloudformation", "ansible",
            "serverless", "lambda", "ec2", "s3", "rds",
        ],
    },
    {
        "name": "Application & Web Security",
        "phrases": [
            "application security", "web security", "owasp", "csrf", "xss", "sql injection",
            "authentication", "authorization", "oauth", "jwt", "rbac", "password hashing",
            "encryption", "secure coding", "penetration testing",
        ],
    },
    {
        "name": "Observability & Reliability",
        "phrases": [
            "prometheus", "grafana", "datadog", "sentry", "observability", "monitoring", "alerting",
            "structured logging", "distributed tracing", "high availability", "uptime", "sla", "sre",
            "incident response", "telemetry",
        ],
    },
    {
        "name": "Frontend UI & Web Accessibility",
        "phrases": [
            "react", "next.js", "vue", "angular", "typescript", "javascript", "html5", "css3",
            "tailwind", "bootstrap", "responsive design", "accessibility", "wcag", "a11y",
            "frontend", "user interface", "spa",
        ],
    },
    {
        "name": "Machine Learning & Predictive Modeling",
        "phrases": [
            "machine learning", "scikit-learn", "sklearn", "pytorch", "tensorflow", "deep learning",
            "predictive modeling", "feature engineering", "classification", "regression", "model training",
            "model evaluation", "neural networks",
        ],
    },
    {
        "name": "Natural Language Processing & LLMs",
        "phrases": [
            "natural language processing", "nlp", "tf-idf", "text extraction", "text mining",
            "spacy", "large language models", "llm", "generative ai", "rag", "prompt engineering",
            "embeddings", "semantic search", "langchain",
        ],
    },
    {
        "name": "Data Engineering & Analytics",
        "phrases": [
            "etl", "elt", "data pipeline", "data pipelines", "data warehouse", "snowflake", "bigquery",
            "spark", "airflow", "dbt", "pandas", "numpy", "data analysis", "data visualization",
            "tableau", "power bi", "looker", "a/b testing",
        ],
    },
    {
        "name": "Engineering Collaboration & Delivery",
        "phrases": [
            "agile", "scrum", "kanban", "sprint planning", "code review", "mentoring",
            "cross-functional", "stakeholder management", "technical leadership", "system design",
            "software architecture", "technical writing", "documentation",
        ],
    },
    {
        "name": "Healthcare & Clinical Compliance",
        "phrases": [
            "hipaa", "hl7", "fhir", "ehr", "electronic health records", "epic", "clinical trials",
            "biostatistics", "fda compliance", "patient care", "medical coding", "icd-10",
        ],
    },
    {
        "name": "Finance, Accounting & Risk",
        "phrases": [
            "gaap", "ifrs", "financial modeling", "financial analysis", "dcf", "valuation",
            "budgeting", "forecasting", "auditing", "risk management", "bloomberg", "quickbooks", "sap",
        ],
    },
    {
        "name": "Marketing & Growth Analytics",
        "phrases": [
            "seo", "sem", "ppc", "paid search", "google analytics", "ga4", "hubspot",
            "conversion rate optimization", "content marketing", "email automation", "brand strategy",
            "campaign analytics", "digital marketing",
        ],
    },
    {
        "name": "Mechanical & Industrial Engineering",
        "phrases": [
            "autocad", "solidworks", "ansys", "finite element analysis", "fea", "cad", "cam",
            "gd&t", "structural analysis", "matlab", "simulink", "lean six sigma", "manufacturing",
        ],
    },
]


def _compile_phrase(phrase: str) -> re.Pattern[str]:
    escaped = re.escape(phrase.strip())
    escaped = re.sub(r"\\\s+", r"\\s+", escaped)
    return re.compile(rf"(?<![A-Za-z0-9_+#/]){escaped}(?![A-Za-z0-9_+#])", re.IGNORECASE)


_COMPILED_CLUSTERS = [
    {
        "name": cluster["name"],
        "patterns": [(p, _compile_phrase(p)) for p in cluster["phrases"]],
    }
    for cluster in CONCEPT_CLUSTERS
]


@dataclass
class SemanticMatchResult:
    """Transparent result combining word/bigram TF-IDF similarity and concept-cluster alignment."""

    raw_tfidf_cosine: float
    tfidf_score: float
    concept_overlap_score: float
    blended_relevance_score: float
    matched_concepts: list[dict[str, Any]] = field(default_factory=list)
    missing_concepts: list[dict[str, Any]] = field(default_factory=list)


def compute_semantic_match(resume_text: str, job_description: str) -> SemanticMatchResult:
    """Compute TF-IDF cosine similarity plus conceptual capability overlap transparently."""
    clean_resume = (resume_text or "").strip()
    clean_jd = (job_description or "").strip()

    if len(clean_resume) < 15 or len(clean_jd) < 15:
        return SemanticMatchResult(
            raw_tfidf_cosine=0.0,
            tfidf_score=0.0,
            concept_overlap_score=0.0,
            blended_relevance_score=0.0,
        )

    # 1. Word + bigram TF-IDF cosine similarity
    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            token_pattern=r"(?u)\b[A-Za-z][A-Za-z0-9+#.-]{1,}\b",
            sublinear_tf=True,
            max_features=3500,
        )
        matrix = vectorizer.fit_transform([clean_resume, clean_jd])
        raw_sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
    except ValueError:
        raw_sim = 0.0

    raw_sim = max(0.0, min(1.0, raw_sim))
    tfidf_score = min(100.0, round((raw_sim / 0.55) * 100.0, 1))

    # 2. Conceptual cluster overlap (captures synonymous capability phrasing)
    matched_concepts: list[dict[str, Any]] = []
    missing_concepts: list[dict[str, Any]] = []

    for cluster in _COMPILED_CLUSTERS:
        jd_hits = [phrase for phrase, pat in cluster["patterns"] if pat.search(clean_jd)]
        if not jd_hits:
            continue
        resume_hits = [phrase for phrase, pat in cluster["patterns"] if pat.search(clean_resume)]
        if resume_hits:
            matched_concepts.append({
                "cluster": cluster["name"],
                "jd_phrases": jd_hits[:4],
                "resume_phrases": resume_hits[:4],
            })
        else:
            missing_concepts.append({
                "cluster": cluster["name"],
                "jd_phrases": jd_hits[:4],
            })

    total_jd_concepts = len(matched_concepts) + len(missing_concepts)
    if total_jd_concepts > 0:
        concept_score = round((len(matched_concepts) / total_jd_concepts) * 100.0, 1)
        # Blend 60% TF-IDF textual similarity + 40% conceptual cluster alignment
        blended = round((tfidf_score * 0.60) + (concept_score * 0.40), 1)
    else:
        concept_score = tfidf_score
        blended = tfidf_score

    return SemanticMatchResult(
        raw_tfidf_cosine=round(raw_sim, 4),
        tfidf_score=tfidf_score,
        concept_overlap_score=concept_score,
        blended_relevance_score=min(100.0, blended),
        matched_concepts=matched_concepts,
        missing_concepts=missing_concepts,
    )
