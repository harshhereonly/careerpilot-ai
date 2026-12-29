"""A small, curated skill vocabulary shared by resume parsing and opportunity matching.

Matching text against a known list (rather than guessing) keeps extraction honest: a skill is only
reported when its name, or a common alias, literally appears in the text.
"""

import re
from functools import cache

# category -> canonical name -> aliases (lowercase). The canonical name is always matched too.
VOCABULARY: dict[str, dict[str, tuple[str, ...]]] = {
    "language": {
        "Python": (),
        "Java": (),
        "JavaScript": ("JS", "ecmascript"),
        "TypeScript": ("TS",),
        "C": (),
        "C++": ("cpp",),
        "C#": ("csharp",),
        "Go": ("golang",),
        "Rust": (),
        "Kotlin": (),
        "Swift": (),
        "Ruby": (),
        "PHP": (),
        "Scala": (),
        "R": (),
        "MATLAB": (),
        "SQL": (),
        "Bash": ("shell scripting",),
        "Dart": (),
        "HTML": ("html5",),
        "CSS": ("css3",),
    },
    "framework": {
        "React": ("react.js", "reactjs"),
        "Next.js": ("nextjs",),
        "Vue": ("vue.js", "vuejs"),
        "Angular": ("angularjs",),
        "Svelte": (),
        "Node.js": ("nodejs", "node js"),
        "Express": ("express.js", "expressjs"),
        "Django": (),
        "Flask": (),
        "FastAPI": (),
        "Spring": ("spring boot", "springboot"),
        ".NET": ("dotnet", "asp.net"),
        "Ruby on Rails": ("rails",),
        "Laravel": (),
        "Flutter": (),
        "React Native": (),
        "TensorFlow": (),
        "PyTorch": (),
        "scikit-learn": ("sklearn", "scikit learn"),
        "Pandas": (),
        "NumPy": (),
        "Tailwind CSS": ("tailwind", "tailwindcss"),
        "Bootstrap": (),
        "GraphQL": (),
        "Keras": (),
        "Hugging Face": ("huggingface", "transformers"),
        "LangChain": (),
    },
    "tool": {
        "Git": (),
        "GitHub": (),
        "GitLab": (),
        "Docker": (),
        "Kubernetes": ("k8s",),
        "AWS": ("amazon web services",),
        "Azure": (),
        "Google Cloud": ("gcp",),
        "Linux": (),
        "PostgreSQL": ("postgres",),
        "MySQL": (),
        "MongoDB": (),
        "Redis": (),
        "SQLite": (),
        "Firebase": (),
        "Supabase": (),
        "Terraform": (),
        "Jenkins": (),
        "GitHub Actions": (),
        "Jira": (),
        "Figma": (),
        "Postman": (),
        "Tableau": (),
        "Power BI": ("powerbi",),
        "Excel": ("ms excel", "microsoft excel"),
        "Jupyter": ("jupyter notebook",),
        "Kafka": ("apache kafka",),
        "Spark": ("apache spark", "pyspark"),
        "Airflow": ("apache airflow",),
        "Elasticsearch": (),
        "Nginx": (),
        "Vercel": (),
    },
    "concept": {
        "REST APIs": ("rest api", "restful", "rest apis"),
        "Machine Learning": ("ML",),
        "Deep Learning": (),
        "Natural Language Processing": ("nlp",),
        "Computer Vision": (),
        "Data Analysis": ("data analytics",),
        "Data Structures": ("dsa", "data structures and algorithms"),
        "Algorithms": (),
        "Object-Oriented Programming": ("oop", "object oriented programming"),
        "Microservices": (),
        "CI/CD": ("ci cd", "continuous integration"),
        "Unit Testing": ("pytest", "jest", "junit"),
        "System Design": (),
        "Cloud Computing": (),
        "DevOps": (),
        "Agile": ("scrum",),
        "Statistics": (),
        "Generative AI": ("genai", "llm", "llms", "large language models"),
        "Cybersecurity": ("cyber security", "information security"),
        "UI/UX Design": ("ui/ux", "ux design", "ui design"),
        "Blockchain": (),
        "Embedded Systems": (),
    },
}

# Very short names would match ordinary words; require them to look like the skill itself.
_CASE_SENSITIVE = {"C", "R", "Go", "TS", "JS", "ML"}


@cache
def _patterns() -> list[tuple[str, str, re.Pattern[str]]]:
    compiled: list[tuple[str, str, re.Pattern[str]]] = []
    for category, skills in VOCABULARY.items():
        for canonical, aliases in skills.items():
            for term in (canonical, *aliases):
                flags = 0 if term in _CASE_SENSITIVE else re.I
                escaped = re.escape(term)
                # Word-ish boundaries that also work for names like C++, C#, .NET and Next.js.
                single = len(term) <= 2
                before = r"(?<![\w+#.&'/-])" if single else r"(?<![\w+#.])"
                after = r"(?![\w+#&'/-]|\.\w)" if single else r"(?![\w+#-]|\.\w)"
                pattern = re.compile(rf"{before}{escaped}{after}", flags)
                compiled.append((category, canonical, pattern))
    return compiled


def find_skills(text: str) -> dict[str, list[str]]:
    """Skills literally present in ``text``, grouped by category, in vocabulary order."""
    found: dict[str, list[str]] = {}
    for category, canonical, pattern in _patterns():
        if canonical in found.get(category, []):
            continue
        if pattern.search(text):
            found.setdefault(category, []).append(canonical)
    return found


def canonical_skill(name: str) -> str:
    """The vocabulary spelling of ``name`` if it is known (any alias, any case), else ``name``."""
    lowered = name.strip().casefold()
    for skills in VOCABULARY.values():
        for canonical, aliases in skills.items():
            if lowered == canonical.casefold() or lowered in {a.casefold() for a in aliases}:
                return canonical
    return name.strip()


def normalize_skills(names: list[str]) -> set[str]:
    """Case-folded canonical names, for comparing two skill lists."""
    return {canonical_skill(name).casefold() for name in names if name.strip()}
