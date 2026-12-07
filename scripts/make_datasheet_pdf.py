"""Write knowledge_base/vl-14-datasheet-2026.1.pdf with no extra libraries (proves PDF ingestion). Owner: M3."""
from pathlib import Path

LINES = [
    ("F2", 16, "VL-14 Datasheet and Setup Guide"),
    ("F1", 10, "Vertex Business Laptop 14, SKU VL-14. Version 2026.1."),
    ("F2", 12, "1. Specifications"),
    ("F1", 10, "Processor: Intel Core i5 with 12 cores. Memory: 16 GB RAM. Storage: 512 GB SSD."),
    ("F1", 10, "Display: 14-inch Full HD anti-glare. Weight: 1.35 kg. Battery: up to 12 hours."),
    ("F1", 10, "Ports: 2 x USB-C with charging, 2 x USB-A, HDMI. Works with the DockPro USB-C Dock (DK-C1)."),
    ("F2", 12, "2. First-time setup"),
    ("F1", 10, "Connect the charger, press the power button and follow the setup screens."),
    ("F1", 10, "Sign in with your work account. Updates install automatically on first start, about 20 minutes."),
    ("F2", 12, "3. Warranty and support"),
    ("F1", 10, "The VL-14 has a 3-year on-site warranty. An engineer visits the delivery site within 2 working days."),
    ("F1", 10, "Raise warranty claims through your account manager with the serial number on the base label."),
]


def build(path: Path):
    y, ops = 790, ["BT"]
    for font, size, text in LINES:
        y -= size + (12 if font == "F2" else 6)
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        ops.append(f"/{font} {size} Tf 1 0 0 1 50 {y} Tm ({safe}) Tj")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> "
        b"/Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    path.write_bytes(bytes(out))


if __name__ == "__main__":
    target = Path(__file__).resolve().parent.parent / "knowledge_base" / "vl-14-datasheet-2026.1.pdf"
    build(target)
    print(f"wrote {target}")
