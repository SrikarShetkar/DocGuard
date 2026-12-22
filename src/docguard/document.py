"""Extract source lines and PDF-coordinate boxes. OCR is opt-in and local."""
from dataclasses import dataclass, asdict
from pathlib import Path
import csv, io, shutil, subprocess
import fitz

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 150
MAX_TEXT = 1_500_000

class DocumentError(ValueError):
    pass

@dataclass(frozen=True)
class Line:
    page: int
    line: int
    text: str
    bbox: tuple[float, float, float, float] | None
    method: str
    def citation(self):
        return asdict(self)

@dataclass
class Document:
    lines: list[Line]
    pages: int
    warnings: list[str]
    incomplete: bool = False

def _ocr(page, number):
    if not shutil.which("tesseract"):
        raise DocumentError("Tesseract executable not installed")
    if page.rect.width * page.rect.height * 4 > 30_000_000:
        raise DocumentError("OCR page exceeds pixel limit")
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
    res = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng", "tsv"],
        input=pix.tobytes("png"), capture_output=True, timeout=25, check=True)
    groups = {}
    for row in csv.DictReader(io.StringIO(res.stdout.decode("utf-8", errors="replace")), delimiter="\t"):
        if row.get("level") != "5" or not row.get("text", "").strip():
            continue
        key = tuple(row[k] for k in ("block_num","par_num","line_num"))
        x,y,w,h = [int(row[k]) for k in ("left","top","width","height")]
        groups.setdefault(key, []).append((row["text"], x,y,x+w,y+h))
    result=[]
    for i, words in enumerate(groups.values(), 1):
        box = (min(w[1] for w in words)/2, min(w[2] for w in words)/2, max(w[3] for w in words)/2, max(w[4] for w in words)/2)
        # OCR coordinates are rendered-page coordinates; transform back to PDF coordinates.
        rect=fitz.Rect(box) * page.derotation_matrix
        result.append(Line(number,i," ".join(w[0] for w in words),tuple(round(v,2) for v in rect),"ocr"))
    return result

def read_document(source: str | Path | bytes, *, filename: str | None=None, ocr: bool=False) -> Document:
    if isinstance(source, (str, Path)):
        p=Path(source)
        filename = filename or p.name
        if p.stat().st_size > MAX_BYTES: raise DocumentError("File exceeds 20 MiB")
        data=p.read_bytes()
    else: data=source
    if not data or len(data)>MAX_BYTES: raise DocumentError("Document must be 1 byte–20 MiB")
    filename=filename or "document.pdf"
    if not data.startswith(b"%PDF-"):
        if not filename.lower().endswith(".txt"): raise DocumentError("Only PDF and UTF-8 .txt files supported")
        try: txt=data.decode("utf-8-sig")
        except UnicodeDecodeError as e: raise DocumentError("Text file must be UTF-8") from e
        if len(txt)>MAX_TEXT: raise DocumentError("Extracted text exceeds limit")
        return Document([Line(1,i,line,None,"text") for i,line in enumerate(txt.splitlines(),1) if line.strip()],1,[])
    lines=[]; warnings=[]; incomplete=False
    try: pdf=fitz.open(stream=data,filetype="pdf")
    except Exception as e: raise DocumentError("Invalid PDF") from e
    with pdf:
        if pdf.needs_pass: raise DocumentError("Password-protected PDF not supported")
        if not 1 <= len(pdf) <= MAX_PAGES: raise DocumentError("PDF must have 1–150 pages")
        total=0
        for i,page in enumerate(pdf,1):
            found=[]
            for block in page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES, sort=True)["blocks"]:
                for ln in block.get("lines",[]):
                    txt="".join(s["text"] for s in ln["spans"]).strip()
                    if txt: found.append(Line(i,len(found)+1,txt,tuple(round(v,2) for v in ln["bbox"]),"pdf_text"))
            if not found and ocr:
                try: found=_ocr(page,i)
                except (DocumentError,subprocess.SubprocessError,ValueError,KeyError) as e: warnings.append(f"Page {i}: OCR unavailable or failed ({type(e).__name__}).")
            if not found:
                incomplete=True; warnings.append(f"Page {i}: no readable text. Enable OCR for scans.")
            if found and found[0].method=="ocr": warnings.append(f"Page {i}: OCR text; verify against original image.")
            lines.extend(found)
            total+=sum(len(l.text) for l in found)
            if total>MAX_TEXT: raise DocumentError("Extracted text exceeds limit")
        return Document(lines,len(pdf),warnings,incomplete)
