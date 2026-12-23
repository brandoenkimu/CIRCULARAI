"""Reads an uploaded CV and says whether it looks like a real CV, how well it fits the job, and why.

This is a transparent rule-based checker (no outside service, nothing leaves the server). It scores
what a recruiter would look for first: is it readable, is it about this person, does it have the usual
sections, dates and contact details, and does it mention what the job asks for. It never rejects anyone
on its own: HR always makes the final decision.
"""

import hashlib
import io
import re

MAX_BYTES = 5 * 1024 * 1024
ALLOWED = {'.pdf': 'PDF', '.docx': 'Word', '.txt': 'text'}

STOP = set(
    '''a an and are as at be but by for from has have in into is it its of on or our that the their this to we will with you your
    who what when where which while within without such than then they them these those about above after also any can could do does
    each more most must need not only other over per should so some than their there up use used using very was were work working
    able ability etc including strong good excellent knowledge experience years year role team skills required requirements
    responsibilities candidate position job apply'''.split()
)

SECTIONS = {
    'education': r'\b(education|academic|qualifications?|degree|diploma|bachelor|master|certificate|university|college|school)\b',
    'experience': r'\b(experience|employment|work history|internship|attachment|professional background|career)\b',
    'skills': r'\b(skills|competenc(?:e|ies)|technologies|tools|proficien(?:t|cy)|languages)\b',
    'profile': r'\b(profile|summary|objective|about me|projects?|references?|referees|achievements)\b',
}
PHONE = re.compile(r'(?:\+?254|0)[\s\-]?[17]\d{2}[\s\-]?\d{3}[\s\-]?\d{3}|\+?\d[\d\s\-()]{8,14}\d')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
YEAR = re.compile(r'\b(19[89]\d|20[0-3]\d)\b')


def extract_text(upload):
    """(text, problem). Checks the file's real type from its first bytes, not just its name."""
    name = (getattr(upload, 'name', '') or '').lower()
    ext = '.' + name.rpartition('.')[2] if '.' in name else ''
    if ext not in ALLOWED:
        return '', 'Upload a PDF, Word (.docx) or text file.'
    if upload.size > MAX_BYTES:
        return '', 'The file is larger than 5 MB.'
    upload.seek(0)
    raw = upload.read()
    upload.seek(0)
    try:
        if ext == '.pdf':
            if not raw.startswith(b'%PDF'):
                return '', 'This file is not a real PDF.'
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                return '', 'This PDF is password protected.'
            return '\n'.join((p.extract_text() or '') for p in reader.pages[:15]), ''
        if ext == '.docx':
            if not raw.startswith(b'PK'):
                return '', 'This file is not a real Word document.'
            from docx import Document

            d = Document(io.BytesIO(raw))
            parts = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    parts.extend(c.text for c in row.cells)
            return '\n'.join(parts), ''
        return raw.decode('utf-8', 'ignore'), ''
    except Exception:
        return '', 'We could not read this file. Save it again as a PDF or .docx and retry.'


def keywords(*texts, limit=25):
    freq = {}
    for t in texts:
        for w in re.findall(r"[a-zA-Z][a-zA-Z+#.\-]{2,}", (t or '').lower()):
            w = w.strip('.-')
            if len(w) > 2 and w not in STOP:
                freq[w] = freq.get(w, 0) + 1
    return [w for w, _ in sorted(freq.items(), key=lambda x: (-x[1], x[0]))[:limit]]


def analyse(text, *, name='', email='', job=None, problem=''):
    """Returns {'score','verdict','checks','flags','matched','missing','preview','words'}."""
    t = (text or '').strip()
    low = t.lower()
    words = re.findall(r"[A-Za-z']+", t)
    n = len(words)
    checks, flags = [], []

    def add(label, got, full, note=''):
        checks.append({'label': label, 'got': int(round(got)), 'max': full, 'note': note})

    if problem:
        return {'score': 0, 'verdict': 'invalid', 'checks': [], 'flags': [problem], 'matched': [], 'missing': [], 'preview': '', 'words': 0, 'hash': ''}

    # 1. readable and long enough
    if n < 40:
        flags.append('Almost no readable text. It may be a scan or a photo; ask for a text-based PDF or Word file.')
    add('Readable text', min(n / 150, 1) * 15, 15, f'{n} words')

    # 2. contact details and name
    mails = EMAIL.findall(t)
    add('Email address', 5 if mails else 0, 5)
    add('Phone number', 5 if PHONE.search(t) else 0, 5)
    parts = [p for p in re.findall(r'[a-z]{3,}', (name or '').lower())]
    hit = [p for p in parts if p in low]
    add('Name matches the applicant', 10 if parts and len(hit) >= min(2, len(parts)) else (5 if hit else 0), 10)
    if parts and not hit and n >= 40:
        flags.append('The applicant name does not appear in the CV. It may belong to someone else.')
    if mails and email and email.lower() not in [m.lower() for m in mails]:
        flags.append('The email in the CV is different from the one used to apply.')

    # 3. sections
    found = [k for k, rx in SECTIONS.items() if re.search(rx, low)]
    add('CV sections (education, experience, skills, profile)', len(found) / 4 * 25, 25, ', '.join(found) or 'none found')

    # 4. dates
    years = YEAR.findall(t)
    add('Dates and timeline', min(len(set(years)) / 4, 1) * 10, 10, f'{len(set(years))} different years')

    # 5. looks like normal writing, not filler
    alpha = sum(len(w) for w in words)
    avg = alpha / n if n else 0
    sane = n >= 40 and 3.2 <= avg <= 8 and len(set(w.lower() for w in words)) / n > 0.25
    add('Normal writing', 5 if sane else 0, 5)
    if 'lorem ipsum' in low or (n >= 40 and not sane):
        flags.append('The text looks like filler or is not normal writing.')

    # 6. fit with the job
    matched, missing = [], []
    if job is not None:
        kws = keywords(job.title, job.requirements, job.requirements, job.description, limit=20)
        matched = [k for k in kws if re.search(r'(?<![a-z])' + re.escape(k) + r'(?![a-z])', low)]
        missing = [k for k in kws if k not in matched]
        add('Fit with the job requirements', (len(matched) / len(kws) if kws else 0) * 25, 25, f'{len(matched)} of {len(kws)} key words')
    else:
        add('Fit with the job requirements', 0, 25)

    score = sum(c['got'] for c in checks)
    structure = (len(found) >= 3 and n >= 60) or (len(found) >= 2 and n >= 80)
    if score >= 60 and structure:
        verdict = 'valid'
    elif score >= 35 and n >= 40:
        verdict = 'review'
    else:
        verdict = 'invalid'
    if verdict == 'valid' and any(not f.startswith('The email in the CV') for f in flags):
        verdict = 'review'  # a different email alone is normal; anything else deserves a human look
    return {
        'score': int(round(min(score, 100))),
        'verdict': verdict,
        'checks': checks,
        'flags': flags,
        'matched': matched,
        'missing': missing[:12],
        'preview': re.sub(r'\n{3,}', '\n\n', t)[:2500],
        'words': n,
        'hash': hashlib.sha256(re.sub(r'\W+', '', low).encode()).hexdigest() if n >= 40 else '',
    }
