"""Public drawing notes, with project reference citations kept in the CAD history."""
import re

TIME = r'(?:\d{1,2}:){0,2}\d{1,3}(?:[.,]\d+)?'
CUE = re.compile(r'(?<![\w.])' + TIME + r'\s*(?:–|—|-|to)\s*' + TIME + r'\s*(?:s(?:ec(?:onds?)?)?)?\s*:\s*', re.I)
PROJECT_MEDIA = re.compile(r'(?:https?://[^/\s]+)?/p/[\w.-]+/(?:media|reference)/[^\s,;)]+', re.I)
SOURCE = re.compile(r'\b(?:spoken (?:brief|reference)|video(?: transcript)?|transcript|recording|project upload|media (?:reference|source))(?:\s+(?:excerpt|source|timecodes?))?\b', re.I)


def public_notes(db, project, notes):
    refs = db.execute("SELECT id,content FROM entry WHERE project=? AND kind='media'", (project,))
    private = sorted({word for row in refs for word in row if word}, key=len, reverse=True)
    identity = re.compile(r'(?<![\w])(?:'+'|'.join(re.escape(word) for word in private)+r')(?![\w])', re.I) if private else None
    result = []
    for note in notes:
        private_match = identity and identity.search(note)
        if not (private_match or PROJECT_MEDIA.search(note) or SOURCE.search(note) and CUE.search(note)):
            result.append(note)
            continue
        # A source introduction before the first timestamp is project provenance.
        # Preserve subsequent instructions, including dimensions and actual process dwell times.
        first = CUE.search(note)
        if first:
            intro = note[:first.start()]
            # A complete engineering sentence preceding the private citation still belongs on the sheet.
            start = next((p for p in (identity.search(intro) if identity else None,
                                      PROJECT_MEDIA.search(intro), SOURCE.search(intro)) if p), None)
            if start:
                boundary = re.search(r'[.!?]\s+(?=[^.?!]*$)', intro[:start.start()])
                intro = intro[:boundary.end()] if boundary else ''
            note = intro + CUE.sub('', note[first.start():])
        note = PROJECT_MEDIA.sub('', note)
        if identity:
            note = identity.sub('', note)
        note = re.sub(r'\(\s*\)|\[\s*\]', '', note)
        note = re.sub(r'\b(?:per|from|see)\s+(?:the\s+)?(?:video|transcript|upload|recording)\b[\s,:-]*', '', note, flags=re.I)
        note = re.sub(r'^\s*(?:source|(?:project )?(?:upload|reference|video|transcript))\s*:\s*', '', note, flags=re.I)
        note = re.sub(r'\b(?:see|per|from)\s*(?=[.,;]|$)[.,;]?', '', note, flags=re.I)
        note = re.sub(r'\s+([.,;])', r'\1', note)
        note = re.sub(r'[ \t]{2,}', ' ', note).strip(' ,;:-')
        if any(c.isalnum() for c in note):
            result.append(note)
    return result
