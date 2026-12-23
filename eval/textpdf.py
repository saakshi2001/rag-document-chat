"""Tiny text-to-PDF writer, so the evaluation can exercise PDF uploads without another dependency."""
import textwrap


def text_to_pdf(text: str, width: int = 90, lines_per_page: int = 50) -> bytes:
    lines = [part for para in text.splitlines() for part in (textwrap.wrap(para, width) or [""])]
    pages = [lines[i:i + lines_per_page] for i in range(0, len(lines), lines_per_page)]
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(len(pages)))}] >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, page in enumerate(pages):
        body = "".join("({}) Tj T*\n".format(l.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")) for l in page)
        stream = f"BT /F1 10 Tf 14 TL 50 780 Td\n{body}ET"
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {5 + 2 * i} 0 R "
                       "/Resources << /Font << /F1 3 0 R >> >> >>")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for n, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{obj}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
