from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


def process_pdf_file(pdf_path: Path, reports_dir: Path, max_pages: int = 10) -> Dict[str, Any]:
    """Lit un PDF en toute sécurité, extrait les métadonnées et un aperçu texte."""
    if not pdf_path.exists() or not pdf_path.is_file():
        return {"error": f"Fichier PDF introuvable : {pdf_path}"}
    if pdf_path.suffix.lower() != ".pdf":
        return {"error": f"Extension non PDF : {pdf_path.name}"}
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        total_pages = len(reader.pages)
        meta = reader.metadata or {}
        extracted_chunks: List[str] = []
        pages_to_read = min(total_pages, max(1, int(max_pages)))
        for idx in range(pages_to_read):
            text = reader.pages[idx].extract_text() or ""
            if text.strip():
                extracted_chunks.append(f"--- Page {idx + 1} ---\n{text.strip()}")
    except Exception as exc:  # PDF corrompu / protégé
        return {"error": f"Impossible de lire le PDF : {exc}"}

    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = reports_dir / f"pdf_extract_{pdf_path.stem}_{stamp}.txt"
    report_path.write_text("\n\n".join(extracted_chunks) or "(Aucun texte extractible)", encoding="utf-8")
    return {
        "file": str(pdf_path),
        "pages_total": total_pages,
        "pages_extracted": pages_to_read,
        "title": str(meta.get("/Title", "") or ""),
        "author": str(meta.get("/Author", "") or ""),
        "preview": "\n".join(extracted_chunks)[:500],
        "report_path": str(report_path),
    }


def process_excel_file(xlsx_path: Path, reports_dir: Path, sample_rows: int = 5) -> Dict[str, Any]:
    """Analyse un classeur Excel (.xlsx/.xlsm) en lecture seule et génère un rapport."""
    if not xlsx_path.exists() or not xlsx_path.is_file():
        return {"error": f"Fichier Excel introuvable : {xlsx_path}"}
    if xlsx_path.suffix.lower() not in {".xlsx", ".xlsm"}:
        return {"error": f"Format non supporté (attendu .xlsx/.xlsm) : {xlsx_path.name}"}
    try:
        from openpyxl import load_workbook

        wb = load_workbook(filename=str(xlsx_path), read_only=True, data_only=True)
    except Exception as exc:
        return {"error": f"Impossible d'ouvrir le classeur : {exc}"}

    sheets_summary: List[Dict[str, Any]] = []
    try:
        for name in wb.sheetnames:
            ws = wb[name]
            headers: List[str] = []
            row_count = 0
            for idx, row in enumerate(ws.iter_rows(values_only=True)):
                row_count += 1
                if idx == 0:
                    headers = [str(cell) if cell is not None else "" for cell in row]
                if idx >= sample_rows and ws.max_row is not None:
                    row_count = ws.max_row
                    break
            sheets_summary.append(
                {
                    "sheet": name,
                    "rows": row_count,
                    "columns": len(headers),
                    "headers": headers[:20],
                }
            )
    finally:
        wb.close()

    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = reports_dir / f"excel_report_{xlsx_path.stem}_{stamp}.md"
    lines = [
        f"# Analyse Excel — `{xlsx_path.name}`",
        "",
        f"- **Feuilles :** {len(sheets_summary)}",
        "",
    ]
    for s in sheets_summary:
        lines.append(f"## Feuille `{s['sheet']}`")
        lines.append(f"- Lignes estimées : {s['rows']} | Colonnes : {s['columns']}")
        if s["headers"]:
            lines.append(f"- En-têtes : {', '.join(h for h in s['headers'] if h)}")
        lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "file": str(xlsx_path),
        "sheets_count": len(sheets_summary),
        "sheets": sheets_summary,
        "report_path": str(report_path),
    }
