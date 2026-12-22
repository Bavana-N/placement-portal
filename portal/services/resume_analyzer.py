import io
import json
import logging
import re
import zipfile
from dataclasses import dataclass
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)


class ResumeValidationError(ValueError):
    """Raised when an uploaded resume fails format, size, or integrity validation."""


class ResumeExtractionError(ValueError):
    """Raised when readable text cannot be extracted from a resume file."""


ALLOWED_EXTENSIONS = {'.pdf', '.docx'}

# Ordered (display_name, regex_pattern) pairs with boundary-safe matching
TECH_SKILL_PATTERNS: list[tuple[str, str]] = [
    ('Python', r'(?<![a-z0-9])python(?![a-z0-9])'),
    ('Java', r'(?<![a-z0-9])java(?!script)(?![a-z0-9])'),
    ('C++', r'(?<![a-z0-9])c\+\+(?![a-z0-9])'),
    ('C#', r'(?<![a-z0-9])c#(?![a-z0-9])'),
    ('C', r'(?<![a-z0-9+#])c(?![a-z0-9+#])'),
    ('JavaScript', r'(?<![a-z0-9])(?:javascript|js)(?![a-z0-9])'),
    ('TypeScript', r'(?<![a-z0-9])(?:typescript|ts)(?![a-z0-9])'),
    ('HTML', r'(?<![a-z0-9])html5?(?![a-z0-9])'),
    ('CSS', r'(?<![a-z0-9])css3?(?![a-z0-9])'),
    ('Bootstrap', r'(?<![a-z0-9])bootstrap(?![a-z0-9])'),
    ('Tailwind CSS', r'(?<![a-z0-9])tailwind(?:\s*css)?(?![a-z0-9])'),
    ('React', r'(?<![a-z0-9])react(?:\.?js)?(?![a-z0-9])'),
    ('Angular', r'(?<![a-z0-9])angular(?![a-z0-9])'),
    ('Vue.js', r'(?<![a-z0-9])vue(?:\.?js)?(?![a-z0-9])'),
    ('Next.js', r'(?<![a-z0-9])next\.?js(?![a-z0-9])'),
    ('Node.js', r'(?<![a-z0-9])node\.?js(?![a-z0-9])'),
    ('Express.js', r'(?<![a-z0-9])express(?:\.?js)?(?![a-z0-9])'),
    ('Django', r'(?<![a-z0-9])django(?![a-z0-9])'),
    ('Flask', r'(?<![a-z0-9])flask(?![a-z0-9])'),
    ('FastAPI', r'(?<![a-z0-9])fastapi(?![a-z0-9])'),
    ('Spring Boot', r'(?<![a-z0-9])spring(?:\s*boot)?(?![a-z0-9])'),
    ('.NET', r'(?<![a-z0-9])\.net(?![a-z0-9])'),
    ('SQL', r'(?<![a-z0-9])sql(?![a-z0-9])'),
    ('MySQL', r'(?<![a-z0-9])mysql(?![a-z0-9])'),
    ('PostgreSQL', r'(?<![a-z0-9])postgres(?:ql)?(?![a-z0-9])'),
    ('MongoDB', r'(?<![a-z0-9])mongodb(?![a-z0-9])'),
    ('SQLite', r'(?<![a-z0-9])sqlite(?![a-z0-9])'),
    ('Redis', r'(?<![a-z0-9])redis(?![a-z0-9])'),
    ('Git', r'(?<![a-z0-9])git(?!hub|lab)(?![a-z0-9])'),
    ('GitHub', r'(?<![a-z0-9])github(?![a-z0-9])'),
    ('Docker', r'(?<![a-z0-9])docker(?![a-z0-9])'),
    ('Kubernetes', r'(?<![a-z0-9])kubernetes|k8s(?![a-z0-9])'),
    ('AWS', r'(?<![a-z0-9])(?:aws|amazon web services)(?![a-z0-9])'),
    ('Azure', r'(?<![a-z0-9])(?:microsoft\s+)?azure(?![a-z0-9])'),
    ('Google Cloud', r'(?<![a-z0-9])(?:gcp|google cloud)(?![a-z0-9])'),
    ('Linux', r'(?<![a-z0-9])linux(?![a-z0-9])'),
    ('REST API', r'(?<![a-z0-9])rest(?:ful)?\s*apis?(?![a-z0-9])'),
    ('GraphQL', r'(?<![a-z0-9])graphql(?![a-z0-9])'),
    ('Microservices', r'(?<![a-z0-9])microservices?(?![a-z0-9])'),
    ('Machine Learning', r'(?<![a-z0-9])machine learning(?![a-z0-9])'),
    ('Deep Learning', r'(?<![a-z0-9])deep learning(?![a-z0-9])'),
    ('Data Science', r'(?<![a-z0-9])data science(?![a-z0-9])'),
    ('NLP', r'(?<![a-z0-9])(?:nlp|natural language processing)(?![a-z0-9])'),
    ('TensorFlow', r'(?<![a-z0-9])tensorflow(?![a-z0-9])'),
    ('PyTorch', r'(?<![a-z0-9])pytorch(?![a-z0-9])'),
    ('Scikit-learn', r'(?<![a-z0-9])scikit-learn|sklearn(?![a-z0-9])'),
    ('Pandas', r'(?<![a-z0-9])pandas(?![a-z0-9])'),
    ('NumPy', r'(?<![a-z0-9])numpy(?![a-z0-9])'),
    ('Power BI', r'(?<![a-z0-9])power\s*bi(?![a-z0-9])'),
    ('Tableau', r'(?<![a-z0-9])tableau(?![a-z0-9])'),
    ('Excel', r'(?<![a-z0-9])(?:ms\s+)?excel(?![a-z0-9])'),
    ('DSA', r'(?<![a-z0-9])(?:dsa|data structures(?:\s+and\s+algorithms)?)(?![a-z0-9])'),
    ('System Design', r'(?<![a-z0-9])system design(?![a-z0-9])'),
    ('OOP', r'(?<![a-z0-9])(?:oop|object[- ]oriented programming)(?![a-z0-9])'),
    ('DBMS', r'(?<![a-z0-9])dbms(?![a-z0-9])'),
    ('Networking', r'(?<![a-z0-9])(?:computer\s+)?networking(?![a-z0-9])'),
    ('Cybersecurity', r'(?<![a-z0-9])cyber\s*security(?![a-z0-9])'),
    ('CI/CD', r'(?<![a-z0-9])ci\s*/\s*cd(?![a-z0-9])'),
    ('Selenium', r'(?<![a-z0-9])selenium(?![a-z0-9])'),
    ('Figma', r'(?<![a-z0-9])figma(?![a-z0-9])'),
]

SOFT_SKILL_PATTERNS: list[tuple[str, str]] = [
    ('Communication', r'(?<![a-z])communicat(?:ion|ing|e)(?![a-z])'),
    ('Teamwork', r'(?<![a-z])team\s*(?:work|player|collaboration)(?![a-z])'),
    ('Leadership', r'(?<![a-z])leader(?:ship)?|led\s+a\s+team(?![a-z])'),
    ('Problem Solving', r'(?<![a-z])problem[- ]solving(?![a-z])'),
    ('Analytical Thinking', r'(?<![a-z])analytical(?:\s+thinking|\s+skills)?(?![a-z])'),
    ('Critical Thinking', r'(?<![a-z])critical\s+thinking(?![a-z])'),
    ('Time Management', r'(?<![a-z])time\s+management(?![a-z])'),
    ('Adaptability', r'(?<![a-z])adaptab(?:le|ility)(?![a-z])'),
    ('Collaboration', r'(?<![a-z])collaborat(?:ion|ive|ed|ing)(?![a-z])'),
    ('Presentation', r'(?<![a-z])presentation(?:\s+skills)?(?![a-z])'),
    ('Mentoring', r'(?<![a-z])mentor(?:ing|ed)?(?![a-z])'),
    ('Attention to Detail', r'(?<![a-z])attention\s+to\s+detail(?![a-z])'),
    ('Agile / Scrum', r'(?<![a-z])(?:agile|scrum)(?![a-z])'),
    ('Project Management', r'(?<![a-z])project\s+management(?![a-z])'),
]

ACTION_VERBS = {
    'achieved', 'architected', 'automated', 'built', 'collaborated', 'created',
    'delivered', 'deployed', 'designed', 'developed', 'engineered', 'enhanced',
    'executed', 'implemented', 'improved', 'integrated', 'launched', 'led',
    'managed', 'mentored', 'migrated', 'optimized', 'reduced', 'resolved',
    'scaled', 'streamlined', 'tested', 'trained',
}

SECTION_PATTERNS = {
    'education': r'\b(education|academic|b\.?tech|b\.?e\.?|b\.?sc|mca|m\.?tech|university|college|cgpa|gpa)\b',
    'experience': r'\b(experience|internship|intern|employment|work history|career)\b',
    'projects': r'\b(projects?|capstone|portfolio)\b',
    'skills': r'\b(skills|technologies|tech stack|competencies|tools)\b',
}


@dataclass
class ResumeAnalysisResult:
    file_type: str
    extracted_text: str
    word_count: int
    ats_score: int
    job_match_score: int
    ats_breakdown: dict[str, Any]
    technical_skills: list[str]
    soft_skills: list[str]
    matched_skills: list[str]
    missing_skills: list[str]
    strengths: list[str]
    weaknesses: list[str]
    suggestions: list[str]
    summary: str
    analysis_source: str
    ai_status_note: str


def _get_extension(filename: str) -> str:
    if not filename or '.' not in filename:
        return ''
    return '.' + filename.rsplit('.', 1)[-1].lower().strip()


def validate_resume_bytes(raw_bytes: bytes, filename: str, max_mb: int | None = None) -> str:
    """Validate extension, size limit, and file signature for PDF/DOCX uploads."""
    ext = _get_extension(filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise ResumeValidationError('Only PDF (.pdf) and Word (.docx) files are supported.')

    if not raw_bytes:
        raise ResumeValidationError('The uploaded resume file is empty.')

    limit_mb = max_mb or getattr(settings, 'RESUME_MAX_UPLOAD_MB', 5)
    max_bytes = limit_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise ResumeValidationError(f'Resume file size must not exceed {limit_mb} MB.')

    if ext == '.pdf':
        if not raw_bytes.lstrip().startswith(b'%PDF-'):
            raise ResumeValidationError('Invalid PDF file signature. Please upload a valid PDF document.')
        return 'PDF'

    # DOCX is a ZIP container that must contain word/document.xml
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            if 'word/document.xml' not in zf.namelist():
                raise ResumeValidationError('Invalid DOCX structure. Please upload a valid Word (.docx) file.')
    except zipfile.BadZipFile as exc:
        raise ResumeValidationError('Invalid DOCX file. Please upload a valid Word (.docx) document.') from exc
    return 'DOCX'


def extract_resume_text(raw_bytes: bytes, filename: str) -> tuple[str, str]:
    """Validate and extract normalized plain text from a PDF or DOCX resume."""
    file_type = validate_resume_bytes(raw_bytes, filename)

    try:
        if file_type == 'PDF':
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw_bytes))
            if reader.is_encrypted:
                raise ResumeExtractionError('Password-protected PDFs cannot be analyzed. Please upload an unlocked PDF.')
            pages_text = [page.extract_text() or '' for page in reader.pages]
            raw_text = '\n'.join(pages_text)
        else:
            from docx import Document

            doc = Document(io.BytesIO(raw_bytes))
            chunks: list[str] = [p.text for p in doc.paragraphs if p.text and p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
                    if row_cells:
                        chunks.append(' | '.join(row_cells))
            raw_text = '\n'.join(chunks)
    except ResumeExtractionError:
        raise
    except Exception as exc:
        logger.warning('Resume text extraction failed for %s: %s', filename, exc)
        raise ResumeExtractionError(
            f'Could not read text from the {file_type} file. Please ensure it is not corrupted.'
        ) from exc

    cleaned = re.sub(r'[ \t]+', ' ', raw_text)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned).strip()

    alnum_count = len(re.findall(r'[A-Za-z0-9]', cleaned))
    if alnum_count < 25:
        raise ResumeExtractionError(
            'Very little text could be extracted from this file. '
            'If it is a scanned image PDF, please upload a text-based PDF or DOCX.'
        )

    return file_type, cleaned


def extract_skills(text: str) -> tuple[list[str], list[str]]:
    """Detect technical skills and soft skills from text using boundary-safe rules."""
    lowered = text.lower()
    tech = [name for name, pattern in TECH_SKILL_PATTERNS if re.search(pattern, lowered)]
    soft = [name for name, pattern in SOFT_SKILL_PATTERNS if re.search(pattern, lowered)]
    return tech, soft


def _parse_explicit_skills(raw_skills: list[str]) -> list[str]:
    """Normalize comma/list skill entries while preserving readable casing."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in raw_skills:
        val = item.strip()
        if not val:
            continue
        key = val.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(val)
    return cleaned


def compare_with_job(
    resume_tech: list[str],
    resume_soft: list[str],
    resume_text: str,
    target_job: Any = None,
    target_role: str = '',
    job_description: str = '',
) -> tuple[list[str], list[str], int, bool, str]:
    """Compare resume skills against a PlacePro Job or custom JD.

    Returns: (matched_skills, missing_skills, match_score, has_target_jd, target_label)
    """
    required_skills: list[str] = []
    target_label = target_role.strip()

    if target_job is not None:
        target_label = f'{target_job.title} ({target_job.company.name})'
        required_skills.extend(target_job.skills_list)
        jd_tech, jd_soft = extract_skills(f'{target_job.title}\n{target_job.description}')
        required_skills.extend(jd_tech)
        required_skills.extend(jd_soft)

    if job_description.strip():
        if not target_label:
            target_label = 'Custom Job Description'
        jd_tech, jd_soft = extract_skills(job_description)
        required_skills.extend(jd_tech)
        required_skills.extend(jd_soft)

        # If the user pasted a short comma-separated list of custom skills, include unrecognized tokens too
        if ',' in job_description and len(job_description) < 300:
            for token in job_description.split(','):
                tok = token.strip()
                if 2 <= len(tok) <= 35 and len(tok.split()) <= 4:
                    required_skills.append(tok)

    required_skills = _parse_explicit_skills(required_skills)
    has_target_jd = bool(required_skills)

    if not has_target_jd:
        # General placement readiness benchmark across core software/placement skills
        benchmark = ['Python', 'SQL', 'Git', 'DSA', 'OOP', 'Communication', 'Problem Solving', 'Teamwork']
        required_skills = benchmark
        if not target_label:
            target_label = 'General Placement Readiness'

    resume_combined = _parse_explicit_skills(resume_tech + resume_soft)
    resume_lower = {s.lower() for s in resume_combined}
    resume_text_lower = resume_text.lower()

    matched: list[str] = []
    missing: list[str] = []
    for req in required_skills:
        req_low = req.lower()
        if req_low in resume_lower or re.search(rf'(?<![a-z0-9]){re.escape(req_low)}(?![a-z0-9])', resume_text_lower):
            matched.append(req)
        else:
            missing.append(req)

    match_score = round((len(matched) / len(required_skills)) * 100) if required_skills else 0
    return matched, missing, min(100, max(0, match_score)), has_target_jd, target_label


def calculate_ats_score(
    text: str,
    tech_skills: list[str],
    soft_skills: list[str],
    job_match_score: int,
    has_target_jd: bool,
) -> tuple[int, dict[str, dict[str, Any]]]:
    """Compute a transparent 0-100 ATS score and per-criterion breakdown."""
    lowered = text.lower()
    words = re.findall(r'\b\w+\b', text)
    word_count = len(words)

    # 1. Contact Info (15 pts)
    has_email = bool(re.search(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', text))
    has_phone = bool(re.search(r'(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s-]?)?\d{6,10}', text))
    has_links = bool(re.search(r'(linkedin\.com|github\.com|portfolio|https?://)', lowered))
    contact_score = (5 if has_email else 0) + (5 if has_phone else 0) + (5 if has_links else 0)
    contact_found = [name for ok, name in ((has_email, 'Email'), (has_phone, 'Phone'), (has_links, 'LinkedIn/GitHub/Link')) if ok]

    # 2. Section Structure (25 pts)
    section_weights = {'education': 6, 'experience': 7, 'projects': 6, 'skills': 6}
    present_sections = []
    missing_sections = []
    section_score = 0
    for sec, weight in section_weights.items():
        if re.search(SECTION_PATTERNS[sec], lowered):
            section_score += weight
            present_sections.append(sec.title())
        else:
            missing_sections.append(sec.title())

    # 3. Skills Coverage (25 pts)
    tech_pts = min(18, len(tech_skills) * 2 + (2 if len(tech_skills) >= 6 else 0))
    soft_pts = min(7, len(soft_skills) * 2 + (1 if len(soft_skills) >= 3 else 0))
    skills_score = min(25, tech_pts + soft_pts)

    # 4. Impact & Action Verbs (15 pts)
    metrics = re.findall(r'\b\d+(?:\.\d+)?%|\b\d+\+|\b\d+x\b|(?:\$|₹)\s?\d+', text, flags=re.IGNORECASE)
    used_verbs = [v for v in ACTION_VERBS if re.search(rf'\b{v}\b', lowered)]
    metric_pts = min(8, len(metrics) * 2)
    verb_pts = min(7, len(used_verbs))
    impact_score = metric_pts + verb_pts

    # 5. Length & Readability (10 pts)
    if 250 <= word_count <= 900:
        length_score = 10
        length_note = f'Optimal length ({word_count} words).'
    elif 150 <= word_count < 250 or 900 < word_count <= 1200:
        length_score = 6
        length_note = f'Acceptable length ({word_count} words); ideal is 250–900 words.'
    else:
        length_score = 3
        length_note = f'Word count ({word_count}) is outside the typical 250–900 word ATS sweet spot.'

    # 6. Role Alignment (10 pts)
    alignment_score = round((job_match_score / 100) * 10)
    alignment_note = (
        f'{job_match_score}% match with target job requirements.'
        if has_target_jd
        else f'{job_match_score}% alignment with core placement skills.'
    )

    breakdown = {
        'contact_info': {
            'label': 'Contact & Links',
            'score': contact_score,
            'max': 15,
            'details': f"Detected: {', '.join(contact_found)}" if contact_found else 'Missing email, phone, and profile links.',
        },
        'section_structure': {
            'label': 'ATS Section Structure',
            'score': section_score,
            'max': 25,
            'details': (
                f"Present: {', '.join(present_sections)}."
                + (f" Missing: {', '.join(missing_sections)}." if missing_sections else '')
            ),
        },
        'skills_coverage': {
            'label': 'Technical & Soft Skills',
            'score': skills_score,
            'max': 25,
            'details': f'{len(tech_skills)} technical and {len(soft_skills)} soft skills identified.',
        },
        'impact_metrics': {
            'label': 'Action Verbs & Quantified Impact',
            'score': impact_score,
            'max': 15,
            'details': f'{len(used_verbs)} action verbs and {len(metrics)} quantified metrics found.',
        },
        'length_formatting': {
            'label': 'Resume Length & Density',
            'score': length_score,
            'max': 10,
            'details': length_note,
        },
        'role_alignment': {
            'label': 'Role & Keyword Alignment',
            'score': alignment_score,
            'max': 10,
            'details': alignment_note,
        },
    }

    total = min(100, sum(item['score'] for item in breakdown.values()))
    return total, breakdown


def build_local_feedback(
    ats_score: int,
    job_match_score: int,
    breakdown: dict[str, dict[str, Any]],
    tech_skills: list[str],
    soft_skills: list[str],
    matched_skills: list[str],
    missing_skills: list[str],
    has_target_jd: bool,
    target_label: str,
) -> tuple[str, list[str], list[str], list[str]]:
    """Deterministic local rule-based feedback generator."""
    strengths: list[str] = []
    weaknesses: list[str] = []
    suggestions: list[str] = []

    if breakdown['contact_info']['score'] >= 10:
        strengths.append('Clear contact details make it easy for recruiters and ATS parsers to reach you.')
    else:
        weaknesses.append('Contact header is incomplete (missing phone, email, or LinkedIn/GitHub link).')
        suggestions.append('Include a professional email, phone number, and clickable GitHub/LinkedIn links at the top.')

    if breakdown['section_structure']['score'] >= 19:
        strengths.append('Well-structured standard ATS sections (Education, Experience/Projects, Skills).')
    else:
        weaknesses.append(breakdown['section_structure']['details'])
        suggestions.append('Use clear, standard headings: Education, Skills, Projects, and Experience/Internships.')

    if len(tech_skills) >= 5:
        strengths.append(f"Strong technical breadth detected ({', '.join(tech_skills[:6])}).")
    else:
        weaknesses.append('Limited technical keywords detected relative to standard placement roles.')
        suggestions.append('Add a dedicated Technical Skills section listing languages, frameworks, databases, and tools.')

    if len(soft_skills) >= 2:
        strengths.append(f"Includes soft skills ({', '.join(soft_skills[:4])}) valued in interviews.")
    else:
        suggestions.append('Highlight soft skills like teamwork, leadership, and communication inside project/internship bullets.')

    if breakdown['impact_metrics']['score'] >= 10:
        strengths.append('Uses strong action verbs and measurable results to demonstrate impact.')
    else:
        weaknesses.append('Few quantified achievements (percentages, scale, or performance gains) found.')
        suggestions.append('Rewrite bullet points using the Action + Impact formula (e.g., "Reduced API latency by 30%").')

    if has_target_jd:
        if matched_skills:
            strengths.append(f"Matches {len(matched_skills)} key requirement(s) for {target_label}: {', '.join(matched_skills[:5])}.")
        if missing_skills:
            weaknesses.append(f"Missing target job keywords for {target_label}: {', '.join(missing_skills[:6])}.")
            suggestions.append(
                f"If you have hands-on experience with {', '.join(missing_skills[:4])}, feature those projects/skills prominently."
            )
    elif missing_skills:
        suggestions.append(f"Consider strengthening core placement skills: {', '.join(missing_skills[:4])}.")

    if breakdown['length_formatting']['score'] < 10:
        suggestions.append(breakdown['length_formatting']['details'])

    summary = (
        f"Your resume scored {ats_score}/100 for ATS compatibility"
        + (f" and {job_match_score}% alignment with {target_label}." if has_target_jd else f" ({target_label}).")
        + " Review the strengths, gaps, and prioritized action items below to improve shortlist readiness."
    )

    return summary, strengths[:5], weaknesses[:5], suggestions[:6]


def _clean_str_list(value: Any, limit: int = 6) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        text = str(item).strip()
        if text and text not in result:
            result.append(text[:300])
        if len(result) >= limit:
            break
    return result


def generate_gemini_feedback(
    resume_text: str,
    ats_score: int,
    job_match_score: int,
    tech_skills: list[str],
    soft_skills: list[str],
    matched_skills: list[str],
    missing_skills: list[str],
    target_label: str,
    job_description: str,
) -> dict[str, Any] | None:
    """Call Google Gemini API server-side for structured resume feedback.

    Returns parsed dict on success, or None if API key is missing or call fails.
    """
    api_key = getattr(settings, 'GEMINI_API_KEY', '') or ''
    if not api_key:
        return None

    model_name = getattr(settings, 'GEMINI_MODEL', 'gemini-2.5-flash') or 'gemini-2.5-flash'

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        prompt = f"""You are an expert ATS & campus placement resume coach.
Analyze the following student resume against the target role. Return ONLY valid JSON with these exact keys:
- "summary": concise 2-3 sentence overall evaluation (string)
- "strengths": 3-5 specific strengths grounded in the resume (array of strings)
- "weaknesses": 2-4 specific gaps or weaknesses (array of strings)
- "suggestions": 4-6 concrete, actionable improvements (array of strings)
- "additional_technical_skills": any technical skills present in the resume not yet listed (array of short skill names)
- "additional_soft_skills": any soft skills present in the resume not yet listed (array of short skill names)

Context:
- Target Role / Job: {target_label}
- Deterministic ATS Score: {ats_score}/100
- Job Skill Match Score: {job_match_score}/100
- Already detected technical skills: {', '.join(tech_skills) or 'None'}
- Already detected soft skills: {', '.join(soft_skills) or 'None'}
- Matched target skills: {', '.join(matched_skills) or 'None'}
- Missing target skills: {', '.join(missing_skills) or 'None'}
- Target Job Description excerpt:
{job_description[:1500] or 'General campus placement preparation'}

Resume text:
{resume_text[:8000]}
"""

        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type='application/json',
                temperature=0.3,
            ),
        )
        raw_json = (response.text or '').strip()
        if raw_json.startswith('```'):
            raw_json = re.sub(r'^```(?:json)?\s*|\s*```$', '', raw_json, flags=re.DOTALL).strip()

        parsed = json.loads(raw_json)
        if not isinstance(parsed, dict):
            return None

        summary = str(parsed.get('summary', '')).strip()
        strengths = _clean_str_list(parsed.get('strengths'), 5)
        weaknesses = _clean_str_list(parsed.get('weaknesses'), 5)
        suggestions = _clean_str_list(parsed.get('suggestions'), 6)
        if not summary or not suggestions:
            return None

        return {
            'model': model_name,
            'summary': summary[:1000],
            'strengths': strengths,
            'weaknesses': weaknesses,
            'suggestions': suggestions,
            'additional_technical_skills': _clean_str_list(parsed.get('additional_technical_skills'), 10),
            'additional_soft_skills': _clean_str_list(parsed.get('additional_soft_skills'), 6),
        }
    except Exception as exc:
        logger.warning('Gemini resume analysis unavailable, falling back to local analyzer: %s', exc.__class__.__name__)
        return None


def analyze_resume(
    raw_bytes: bytes,
    filename: str,
    target_job: Any = None,
    target_role: str = '',
    job_description: str = '',
) -> ResumeAnalysisResult:
    """Full end-to-end resume analysis pipeline with Gemini AI + local fallback."""
    file_type, cleaned_text = extract_resume_text(raw_bytes, filename)
    word_count = len(re.findall(r'\b\w+\b', cleaned_text))

    tech_skills, soft_skills = extract_skills(cleaned_text)

    effective_jd = job_description.strip()
    if target_job is not None and not effective_jd:
        effective_jd = f'{target_job.title}\nSkills: {target_job.skills}\n{target_job.description}'

    matched_skills, missing_skills, job_match_score, has_target_jd, target_label = compare_with_job(
        resume_tech=tech_skills,
        resume_soft=soft_skills,
        resume_text=cleaned_text,
        target_job=target_job,
        target_role=target_role,
        job_description=job_description,
    )

    ats_score, breakdown = calculate_ats_score(
        text=cleaned_text,
        tech_skills=tech_skills,
        soft_skills=soft_skills,
        job_match_score=job_match_score,
        has_target_jd=has_target_jd,
    )

    gemini_data = generate_gemini_feedback(
        resume_text=cleaned_text,
        ats_score=ats_score,
        job_match_score=job_match_score,
        tech_skills=tech_skills,
        soft_skills=soft_skills,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        target_label=target_label,
        job_description=effective_jd,
    )

    if gemini_data:
        tech_skills = _parse_explicit_skills(tech_skills + gemini_data['additional_technical_skills'])
        soft_skills = _parse_explicit_skills(soft_skills + gemini_data['additional_soft_skills'])
        return ResumeAnalysisResult(
            file_type=file_type,
            extracted_text=cleaned_text[:25000],
            word_count=word_count,
            ats_score=ats_score,
            job_match_score=job_match_score,
            ats_breakdown=breakdown,
            technical_skills=tech_skills,
            soft_skills=soft_skills,
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            strengths=gemini_data['strengths'],
            weaknesses=gemini_data['weaknesses'],
            suggestions=gemini_data['suggestions'],
            summary=gemini_data['summary'],
            analysis_source='GEMINI',
            ai_status_note=f"Analyzed with Google Gemini AI ({gemini_data['model']}).",
        )

    summary, strengths, weaknesses, suggestions = build_local_feedback(
        ats_score=ats_score,
        job_match_score=job_match_score,
        breakdown=breakdown,
        tech_skills=tech_skills,
        soft_skills=soft_skills,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        has_target_jd=has_target_jd,
        target_label=target_label,
    )

    has_key = bool(getattr(settings, 'GEMINI_API_KEY', ''))
    status_note = (
        'Google Gemini AI was unavailable; generated using reliable local rule-based ATS analysis.'
        if has_key
        else 'Gemini API key is not configured; generated using reliable local rule-based ATS analysis.'
    )

    return ResumeAnalysisResult(
        file_type=file_type,
        extracted_text=cleaned_text[:25000],
        word_count=word_count,
        ats_score=ats_score,
        job_match_score=job_match_score,
        ats_breakdown=breakdown,
        technical_skills=tech_skills,
        soft_skills=soft_skills,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        strengths=strengths,
        weaknesses=weaknesses,
        suggestions=suggestions,
        summary=summary,
        analysis_source='LOCAL',
        ai_status_note=status_note,
    )
