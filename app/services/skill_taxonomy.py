"""Configurable multi-domain skill taxonomy with aliases and matching rules."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Each entry:
# {
#   "name": Canonical skill name,
#   "category": Skill category,
#   "aliases": [list of case-insensitive match terms],
#   "case_sensitive_aliases": [optional short/ambiguous tokens matched case-sensitively]
# }
DEFAULT_SKILL_TAXONOMY: list[dict[str, Any]] = [
    # --- Programming Languages ---
    {"name": "Python", "category": "Programming Languages", "aliases": ["python", "python3", "python 3"]},
    {"name": "JavaScript", "category": "Programming Languages", "aliases": ["javascript", "js", "es6", "es2015", "ecmascript"]},
    {"name": "TypeScript", "category": "Programming Languages", "aliases": ["typescript", "ts"]},
    {"name": "Java", "category": "Programming Languages", "aliases": ["java", "java 8", "java 11", "java 17", "java 21", "jdk"]},
    {"name": "C++", "category": "Programming Languages", "aliases": ["c++", "cpp", "c/c++"]},
    {"name": "C#", "category": "Programming Languages", "aliases": ["c#", "csharp", "c-sharp"]},
    {"name": "C", "category": "Programming Languages", "aliases": ["c language", "ansi c", "c programming", "c/c++"], "case_sensitive_aliases": ["C"]},
    {"name": "Go", "category": "Programming Languages", "aliases": ["golang", "go language"], "case_sensitive_aliases": ["Go"]},
    {"name": "Rust", "category": "Programming Languages", "aliases": ["rust", "rustlang"]},
    {"name": "SQL", "category": "Programming Languages", "aliases": ["sql", "t-sql", "pl/sql", "plsql"]},
    {"name": "PHP", "category": "Programming Languages", "aliases": ["php", "php8"]},
    {"name": "Ruby", "category": "Programming Languages", "aliases": ["ruby", "ruby on rails"]},
    {"name": "Swift", "category": "Programming Languages", "aliases": ["swift", "swiftui"]},
    {"name": "Kotlin", "category": "Programming Languages", "aliases": ["kotlin"]},
    {"name": "Scala", "category": "Programming Languages", "aliases": ["scala"]},
    {"name": "R", "category": "Programming Languages", "aliases": ["r programming", "r language", "rstudio", "tidyverse"], "case_sensitive_aliases": ["R"]},
    {"name": "Bash / Shell", "category": "Programming Languages", "aliases": ["bash", "shell scripting", "shell script", "zsh", "powershell"]},
    {"name": "HTML5", "category": "Programming Languages", "aliases": ["html", "html5"]},
    {"name": "CSS3", "category": "Programming Languages", "aliases": ["css", "css3", "scss", "sass"]},
    {"name": "Dart", "category": "Programming Languages", "aliases": ["dart"]},
    {"name": "MATLAB", "category": "Programming Languages", "aliases": ["matlab"]},

    # --- Frameworks & Libraries ---
    {"name": "Flask", "category": "Frameworks & Libraries", "aliases": ["flask", "flask-sqlalchemy", "flask-login"]},
    {"name": "Django", "category": "Frameworks & Libraries", "aliases": ["django", "django rest framework", "drf"]},
    {"name": "FastAPI", "category": "Frameworks & Libraries", "aliases": ["fastapi", "fast api"]},
    {"name": "React", "category": "Frameworks & Libraries", "aliases": ["react", "reactjs", "react.js", "react native"]},
    {"name": "Next.js", "category": "Frameworks & Libraries", "aliases": ["next.js", "nextjs"]},
    {"name": "Vue.js", "category": "Frameworks & Libraries", "aliases": ["vue", "vue.js", "vuejs", "nuxt", "nuxt.js"]},
    {"name": "Angular", "category": "Frameworks & Libraries", "aliases": ["angular", "angularjs"]},
    {"name": "Node.js", "category": "Frameworks & Libraries", "aliases": ["node.js", "nodejs", "node js"]},
    {"name": "Express.js", "category": "Frameworks & Libraries", "aliases": ["express", "express.js", "expressjs"]},
    {"name": "Spring Boot", "category": "Frameworks & Libraries", "aliases": ["spring boot", "spring framework", "spring mvc", "springboot"]},
    {"name": "ASP.NET", "category": "Frameworks & Libraries", "aliases": ["asp.net", "asp.net core", ".net", ".net core", "dotnet"]},
    {"name": "Laravel", "category": "Frameworks & Libraries", "aliases": ["laravel"]},
    {"name": "Ruby on Rails", "category": "Frameworks & Libraries", "aliases": ["ruby on rails", "rails"]},
    {"name": "Tailwind CSS", "category": "Frameworks & Libraries", "aliases": ["tailwind", "tailwind css", "tailwindcss"]},
    {"name": "Bootstrap", "category": "Frameworks & Libraries", "aliases": ["bootstrap", "bootstrap 5"]},
    {"name": "SQLAlchemy", "category": "Frameworks & Libraries", "aliases": ["sqlalchemy", "flask-sqlalchemy"]},
    {"name": "Pandas", "category": "Frameworks & Libraries", "aliases": ["pandas"]},
    {"name": "NumPy", "category": "Frameworks & Libraries", "aliases": ["numpy"]},
    {"name": "scikit-learn", "category": "Frameworks & Libraries", "aliases": ["scikit-learn", "sklearn", "scikit learn"]},
    {"name": "PyTorch", "category": "Frameworks & Libraries", "aliases": ["pytorch", "torch"]},
    {"name": "TensorFlow", "category": "Frameworks & Libraries", "aliases": ["tensorflow", "keras"]},
    {"name": "spaCy", "category": "Frameworks & Libraries", "aliases": ["spacy"]},
    {"name": "LangChain", "category": "Frameworks & Libraries", "aliases": ["langchain"]},
    {"name": "GraphQL", "category": "Frameworks & Libraries", "aliases": ["graphql", "apollo graphql"]},
    {"name": "REST APIs", "category": "Frameworks & Libraries", "aliases": ["rest api", "rest apis", "restful", "restful api", "restful apis", "web apis"]},
    {"name": "Celery", "category": "Frameworks & Libraries", "aliases": ["celery"]},
    {"name": "Redux", "category": "Frameworks & Libraries", "aliases": ["redux", "redux toolkit"]},
    {"name": "Flutter", "category": "Frameworks & Libraries", "aliases": ["flutter"]},
    {"name": "Pytest", "category": "Frameworks & Libraries", "aliases": ["pytest", "py.test"]},
    {"name": "Jest", "category": "Frameworks & Libraries", "aliases": ["jest"]},
    {"name": "Playwright", "category": "Frameworks & Libraries", "aliases": ["playwright"]},
    {"name": "Cypress", "category": "Frameworks & Libraries", "aliases": ["cypress"]},
    {"name": "Selenium", "category": "Frameworks & Libraries", "aliases": ["selenium"]},

    # --- Databases & Data Stores ---
    {"name": "MySQL", "category": "Databases", "aliases": ["mysql", "mysql 8", "pymysql", "mariadb"]},
    {"name": "PostgreSQL", "category": "Databases", "aliases": ["postgresql", "postgres", "psql", "postgis"]},
    {"name": "MongoDB", "category": "Databases", "aliases": ["mongodb", "mongo", "mongoose"]},
    {"name": "Redis", "category": "Databases", "aliases": ["redis"]},
    {"name": "SQLite", "category": "Databases", "aliases": ["sqlite", "sqlite3"]},
    {"name": "Microsoft SQL Server", "category": "Databases", "aliases": ["sql server", "mssql", "ms sql", "microsoft sql server"]},
    {"name": "Oracle Database", "category": "Databases", "aliases": ["oracle db", "oracle database", "oracle sql"]},
    {"name": "Elasticsearch", "category": "Databases", "aliases": ["elasticsearch", "elastic search", "opensearch"]},
    {"name": "DynamoDB", "category": "Databases", "aliases": ["dynamodb", "aws dynamodb"]},
    {"name": "Cassandra", "category": "Databases", "aliases": ["cassandra", "apache cassandra"]},
    {"name": "Snowflake", "category": "Databases", "aliases": ["snowflake"]},
    {"name": "BigQuery", "category": "Databases", "aliases": ["bigquery", "google bigquery"]},
    {"name": "Firebase", "category": "Databases", "aliases": ["firebase", "firestore"]},
    {"name": "Apache Kafka", "category": "Databases", "aliases": ["kafka", "apache kafka"]},
    {"name": "RabbitMQ", "category": "Databases", "aliases": ["rabbitmq", "rabbit mq"]},

    # --- Cloud & Infrastructure ---
    {"name": "AWS", "category": "Cloud", "aliases": ["aws", "amazon web services", "ec2", "s3", "rds", "aws lambda", "ecs", "eks", "cloudformation"]},
    {"name": "Microsoft Azure", "category": "Cloud", "aliases": ["azure", "microsoft azure", "azure devops", "azure functions"]},
    {"name": "Google Cloud Platform", "category": "Cloud", "aliases": ["gcp", "google cloud", "google cloud platform", "cloud run", "gke"]},
    {"name": "Docker", "category": "Cloud", "aliases": ["docker", "dockerfile", "docker compose", "docker-compose", "containers", "containerization"]},
    {"name": "Kubernetes", "category": "Cloud", "aliases": ["kubernetes", "k8s", "helm", "openshift"]},
    {"name": "Terraform", "category": "Cloud", "aliases": ["terraform", "infrastructure as code", "iac"]},
    {"name": "Ansible", "category": "Cloud", "aliases": ["ansible"]},
    {"name": "Linux", "category": "Cloud", "aliases": ["linux", "ubuntu", "debian", "centos", "rhel", "unix"]},
    {"name": "Nginx", "category": "Cloud", "aliases": ["nginx"]},
    {"name": "Serverless", "category": "Cloud", "aliases": ["serverless", "aws lambda", "cloud functions"]},
    {"name": "Cloudflare", "category": "Cloud", "aliases": ["cloudflare"]},

    # --- Tools & DevOps ---
    {"name": "Git", "category": "Tools & DevOps", "aliases": ["git", "version control"]},
    {"name": "GitHub", "category": "Tools & DevOps", "aliases": ["github"]},
    {"name": "GitLab", "category": "Tools & DevOps", "aliases": ["gitlab", "gitlab ci"]},
    {"name": "GitHub Actions", "category": "Tools & DevOps", "aliases": ["github actions"]},
    {"name": "CI/CD", "category": "Tools & DevOps", "aliases": ["ci/cd", "ci cd", "cicd", "continuous integration", "continuous delivery", "continuous deployment"]},
    {"name": "Jenkins", "category": "Tools & DevOps", "aliases": ["jenkins"]},
    {"name": "Jira", "category": "Tools & DevOps", "aliases": ["jira", "atlassian jira"]},
    {"name": "Confluence", "category": "Tools & DevOps", "aliases": ["confluence"]},
    {"name": "Postman", "category": "Tools & DevOps", "aliases": ["postman"]},
    {"name": "OpenAPI / Swagger", "category": "Tools & DevOps", "aliases": ["swagger", "openapi"]},
    {"name": "Prometheus", "category": "Tools & DevOps", "aliases": ["prometheus"]},
    {"name": "Grafana", "category": "Tools & DevOps", "aliases": ["grafana"]},
    {"name": "Datadog", "category": "Tools & DevOps", "aliases": ["datadog"]},
    {"name": "Sentry", "category": "Tools & DevOps", "aliases": ["sentry"]},
    {"name": "Figma", "category": "Tools & DevOps", "aliases": ["figma"]},
    {"name": "Vite", "category": "Tools & DevOps", "aliases": ["vite"]},
    {"name": "Webpack", "category": "Tools & DevOps", "aliases": ["webpack"]},
    {"name": "Alembic", "category": "Tools & DevOps", "aliases": ["alembic", "flask-migrate"]},

    # --- Data Science & AI ---
    {"name": "Machine Learning", "category": "Data Science & AI", "aliases": ["machine learning", "ml", "predictive modeling", "supervised learning", "unsupervised learning"]},
    {"name": "Deep Learning", "category": "Data Science & AI", "aliases": ["deep learning", "neural networks", "cnn", "rnn", "transformers"]},
    {"name": "Natural Language Processing", "category": "Data Science & AI", "aliases": ["natural language processing", "nlp", "text mining", "tf-idf", "tfidf", "named entity recognition"]},
    {"name": "Computer Vision", "category": "Data Science & AI", "aliases": ["computer vision", "opencv", "object detection", "image classification"]},
    {"name": "Large Language Models", "category": "Data Science & AI", "aliases": ["llm", "llms", "large language models", "generative ai", "gen ai", "rag", "retrieval-augmented generation", "prompt engineering"]},
    {"name": "Data Analysis", "category": "Data Science & AI", "aliases": ["data analysis", "data analytics", "exploratory data analysis", "eda"]},
    {"name": "Data Visualization", "category": "Data Science & AI", "aliases": ["data visualization", "matplotlib", "seaborn", "plotly", "d3.js", "chart.js"]},
    {"name": "ETL / Data Pipelines", "category": "Data Science & AI", "aliases": ["etl", "elt", "data pipeline", "data pipelines", "data warehousing"]},
    {"name": "Apache Spark", "category": "Data Science & AI", "aliases": ["spark", "apache spark", "pyspark"]},
    {"name": "Apache Airflow", "category": "Data Science & AI", "aliases": ["airflow", "apache airflow"]},
    {"name": "dbt", "category": "Data Science & AI", "aliases": ["dbt", "data build tool"]},
    {"name": "Tableau", "category": "Data Science & AI", "aliases": ["tableau"]},
    {"name": "Power BI", "category": "Data Science & AI", "aliases": ["power bi", "powerbi"]},
    {"name": "Looker", "category": "Data Science & AI", "aliases": ["looker", "lookml"]},
    {"name": "Statistical Modeling", "category": "Data Science & AI", "aliases": ["statistics", "statistical modeling", "statistical analysis", "hypothesis testing", "regression"]},
    {"name": "A/B Testing", "category": "Data Science & AI", "aliases": ["a/b testing", "ab testing", "experimentation"]},
    {"name": "Microsoft Excel", "category": "Data Science & AI", "aliases": ["excel", "microsoft excel", "pivot tables", "vlookup"]},

    # --- Engineering Practices & Security ---
    {"name": "System Design", "category": "Engineering & Architecture", "aliases": ["system design", "software architecture", "scalable systems"]},
    {"name": "Microservices", "category": "Engineering & Architecture", "aliases": ["microservices", "microservice architecture"]},
    {"name": "Distributed Systems", "category": "Engineering & Architecture", "aliases": ["distributed systems", "high availability", "fault tolerance"]},
    {"name": "Object-Oriented Programming", "category": "Engineering & Architecture", "aliases": ["oop", "object-oriented programming", "object oriented design"]},
    {"name": "Unit & Integration Testing", "category": "Engineering & Architecture", "aliases": ["unit testing", "integration testing", "automated testing", "test-driven development", "tdd", "qa automation"]},
    {"name": "Application Security", "category": "Engineering & Architecture", "aliases": ["owasp", "application security", "web security", "csrf", "xss", "sql injection", "rbac", "oauth", "oauth2", "jwt"]},
    {"name": "Agile / Scrum", "category": "Engineering & Architecture", "aliases": ["agile", "scrum", "kanban", "sprint planning"]},
    {"name": "Performance Optimization", "category": "Engineering & Architecture", "aliases": ["performance optimization", "query optimization", "caching", "latency reduction"]},
    {"name": "Accessibility (WCAG)", "category": "Engineering & Architecture", "aliases": ["accessibility", "wcag", "a11y", "aria"]},
    {"name": "Responsive Design", "category": "Engineering & Architecture", "aliases": ["responsive design", "mobile-first", "cross-browser"]},

    # --- Soft Skills, Product & Business ---
    {"name": "Technical Leadership", "category": "Soft Skills & Domain", "aliases": ["technical leadership", "tech lead", "team leadership", "engineering leadership"]},
    {"name": "Cross-Functional Collaboration", "category": "Soft Skills & Domain", "aliases": ["cross-functional", "cross functional", "collaboration", "teamwork"]},
    {"name": "Communication", "category": "Soft Skills & Domain", "aliases": ["communication", "written communication", "verbal communication", "executive communication"]},
    {"name": "Stakeholder Management", "category": "Soft Skills & Domain", "aliases": ["stakeholder management", "stakeholder alignment", "client management"]},
    {"name": "Project Management", "category": "Soft Skills & Domain", "aliases": ["project management", "program management", "roadmap planning", "pmp"]},
    {"name": "Product Management", "category": "Soft Skills & Domain", "aliases": ["product management", "product strategy", "user stories", "product roadmap", "prds"]},
    {"name": "Mentoring & Coaching", "category": "Soft Skills & Domain", "aliases": ["mentoring", "mentorship", "coaching", "code reviews", "code review"]},
    {"name": "Problem Solving", "category": "Soft Skills & Domain", "aliases": ["problem solving", "problem-solving", "analytical thinking", "root cause analysis", "troubleshooting"]},
    {"name": "Technical Writing", "category": "Soft Skills & Domain", "aliases": ["technical writing", "documentation", "api documentation"]},
    {"name": "UX / UI Design", "category": "Soft Skills & Domain", "aliases": ["ux design", "ui design", "ux/ui", "ui/ux", "wireframing", "prototyping", "user research"]},
    {"name": "SEO & Digital Marketing", "category": "Soft Skills & Domain", "aliases": ["seo", "search engine optimization", "sem", "google analytics", "digital marketing", "content strategy"]},
    {"name": "Financial Modeling", "category": "Soft Skills & Domain", "aliases": ["financial modeling", "financial analysis", "forecasting", "budgeting", "kpi reporting"]},
    {"name": "CRM & Sales Operations", "category": "Soft Skills & Domain", "aliases": ["salesforce", "hubspot", "crm", "sales operations", "b2b sales"]},
]


def load_skill_taxonomy(
    custom_path: str | None = None,
    extra_entries: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Load default taxonomy and optionally merge a JSON file and user-defined entries."""
    entries: dict[str, dict[str, Any]] = {
        item["name"].lower(): dict(item) for item in DEFAULT_SKILL_TAXONOMY
    }

    def _merge(items: list[dict[str, Any]]) -> None:
        for item in items:
            if isinstance(item, dict) and item.get("name") and item.get("category"):
                entries[str(item["name"]).lower()] = {
                    "name": str(item["name"]).strip(),
                    "category": str(item["category"]).strip(),
                    "aliases": [str(a).strip() for a in item.get("aliases", [item["name"]]) if str(a).strip()],
                    "case_sensitive_aliases": [
                        str(a).strip() for a in item.get("case_sensitive_aliases", []) if str(a).strip()
                    ],
                }

    if custom_path:
        path = Path(custom_path)
        if path.exists() and path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                _merge(raw)

    if extra_entries:
        _merge(extra_entries)

    return list(entries.values())


# Prebuilt domain taxonomy packs users can activate in one click from /taxonomy
INDUSTRY_TAXONOMY_PACKS: dict[str, dict[str, Any]] = {
    "healthcare": {
        "name": "Healthcare & Clinical",
        "description": "Clinical systems, compliance standards, health informatics, and biomedical research skills.",
        "skills": [
            {"name": "HIPAA Compliance", "category": "Healthcare & Clinical", "aliases": ["hipaa", "hipaa compliance"]},
            {"name": "HL7 / FHIR", "category": "Healthcare & Clinical", "aliases": ["hl7", "fhir", "hl7 fhir"]},
            {"name": "Epic EHR", "category": "Healthcare & Clinical", "aliases": ["epic ehr", "epic systems", "electronic health records", "ehr"]},
            {"name": "Clinical Trials", "category": "Healthcare & Clinical", "aliases": ["clinical trials", "clinical research", "gcp", "good clinical practice"]},
            {"name": "Biostatistics", "category": "Healthcare & Clinical", "aliases": ["biostatistics", "epidemiology", "survival analysis"]},
            {"name": "Medical Coding (ICD-10)", "category": "Healthcare & Clinical", "aliases": ["icd-10", "cpt coding", "medical coding"]},
            {"name": "FDA Regulatory Compliance", "category": "Healthcare & Clinical", "aliases": ["fda compliance", "21 cfr part 11", "regulatory affairs"]},
            {"name": "Patient Care Coordination", "category": "Healthcare & Clinical", "aliases": ["patient care", "care coordination", "triage"]},
        ],
    },
    "finance": {
        "name": "Finance & Accounting",
        "description": "Accounting frameworks, valuation, risk analysis, ERP tooling, and institutional finance skills.",
        "skills": [
            {"name": "GAAP", "category": "Finance & Accounting", "aliases": ["gaap", "us gaap"]},
            {"name": "IFRS", "category": "Finance & Accounting", "aliases": ["ifrs"]},
            {"name": "Valuation & DCF", "category": "Finance & Accounting", "aliases": ["dcf", "discounted cash flow", "valuation", "lbo modeling"]},
            {"name": "Bloomberg Terminal", "category": "Finance & Accounting", "aliases": ["bloomberg", "bloomberg terminal"]},
            {"name": "Risk Management", "category": "Finance & Accounting", "aliases": ["risk management", "credit risk", "market risk", "var"]},
            {"name": "Internal Auditing", "category": "Finance & Accounting", "aliases": ["auditing", "internal audit", "sox compliance", "sarbanes-oxley"]},
            {"name": "QuickBooks", "category": "Finance & Accounting", "aliases": ["quickbooks"]},
            {"name": "SAP ERP", "category": "Finance & Accounting", "aliases": ["sap", "sap erp", "sap fico"]},
        ],
    },
    "marketing": {
        "name": "Marketing & Growth",
        "description": "Performance acquisition, analytics, lifecycle automation, and conversion optimization.",
        "skills": [
            {"name": "Google Analytics 4", "category": "Marketing & Growth", "aliases": ["ga4", "google analytics 4", "google tag manager"]},
            {"name": "Paid Search / PPC", "category": "Marketing & Growth", "aliases": ["ppc", "paid search", "google ads", "meta ads", "paid media"]},
            {"name": "Conversion Rate Optimization", "category": "Marketing & Growth", "aliases": ["cro", "conversion rate optimization", "funnel optimization"]},
            {"name": "Email Lifecycle Automation", "category": "Marketing & Growth", "aliases": ["email marketing", "klaviyo", "mailchimp", "marketo", "lifecycle marketing"]},
            {"name": "Content Marketing", "category": "Marketing & Growth", "aliases": ["content marketing", "copywriting", "editorial strategy"]},
            {"name": "Brand Strategy", "category": "Marketing & Growth", "aliases": ["brand strategy", "brand positioning", "go-to-market", "gtm"]},
            {"name": "Market Research", "category": "Marketing & Growth", "aliases": ["market research", "competitive analysis", "customer segmentation"]},
        ],
    },
    "engineering": {
        "name": "Mechanical & Civil Engineering",
        "description": "CAD/CAE simulation, structural design, manufacturing quality, and project controls.",
        "skills": [
            {"name": "AutoCAD", "category": "Mechanical & Civil", "aliases": ["autocad", "civil 3d"]},
            {"name": "SolidWorks", "category": "Mechanical & Civil", "aliases": ["solidworks"]},
            {"name": "ANSYS / FEA", "category": "Mechanical & Civil", "aliases": ["ansys", "finite element analysis", "fea", "cfd"]},
            {"name": "GD&T", "category": "Mechanical & Civil", "aliases": ["gd&t", "geometric dimensioning", "tolerance analysis"]},
            {"name": "Structural Analysis", "category": "Mechanical & Civil", "aliases": ["structural analysis", "etabs", "sap2000", "revit"]},
            {"name": "Lean Six Sigma", "category": "Mechanical & Civil", "aliases": ["six sigma", "lean six sigma", "lean manufacturing", "kaizen", "5s"]},
            {"name": "CAD / CAM", "category": "Mechanical & Civil", "aliases": ["cad", "cam", "cnc programming", "catia", "creo"]},
        ],
    },
}

