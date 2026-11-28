import base64, json, mimetypes, os, secrets, sqlite3
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BASE_DIR = Path(__file__).resolve().parent
BASE_SHARE_URL = "https://dbfrnk.github.io/art-gallery"
DB_PATH = BASE_DIR.parent / "GreetingCardApp02" / "creative_hub.db"
TEMPLATE_PATH = BASE_DIR / "src/gallery_template.html"
OUT_DIR = BASE_DIR / "docs/exhibitions"

# Track any mediums encountered that lack a defined guide
missing_mediums = set()
DEFAULT_GUIDE = "A traditional artistic medium valued for its unique texture, historical significance, and expressive qualities."

MEDIUM_GUIDES = {
    "watercolour": (
        "Watercolour suspends finely ground pigments in a water-soluble gum arabic binder, "
        "allowing the white of the paper to shine through translucent washes. Rooted in East Asian "
        "ink-wash traditions and Renaissance manuscript illumination, it blossomed into an expressive "
        "standalone art form during the 18th- and 19th-century British landscape movement."
    ),
    "oil on canvas": (
        "Oil paint binds pigment in slow-drying oils such as linseed or walnut, enabling rich tonal "
        "transitions, luminous glazes, and tactile impasto. Perfected in 15th-century Northern Europe, "
        "it remains valued for its depth of colour and unhurried working time."
    ),
    "acrylics": (
        "Acrylic paint uses pigment suspended in an acrylic polymer emulsion. Developed as an "
        "artists' medium in the 20th century, it became popular for its quick drying time and "
        "versatility: it can be applied in thin washes or opaque, textured layers."
    ),
    "chalk": (
        "Chalk drawing uses a dry stick or powder to build marks, tone, and soft transitions on a "
        "support such as paper. Artists have used natural chalks and related earth-based drawing "
        "materials for centuries; modern chalks and pastels may combine pigment with a binder."
    ),
    "chalk & conte": (
        "Chalk and Conté crayons combine soft, tonal marks with the firmer, more controlled line of "
        "a compressed drawing stick. Nicolas-Jacques Conté developed the Conté crayon in the late "
        "18th century; its compact form made it practical for both precise drawing and broad shading."
    ),
    "screenprint": (
        "Screenprinting transfers ink through open areas of a mesh stencil onto paper or another "
        "surface. Each colour is usually printed from a separate stencil, allowing crisp shapes and "
        "layered colour. The process has roots in older stencil-printing traditions and became a "
        "widely used fine-art technique in the 20th century."
    ),
    "etching": (
        "Etching is an intaglio printmaking process. The artist draws through a protective ground "
        "on a metal plate, then uses acid to bite the exposed lines into the plate. Ink held in those "
        "recesses is transferred to damp paper under pressure; the technique has been used in Europe "
        "since the 16th century."
    ),
    "pasted paper": (
        "Pasted-paper work builds an image by arranging and adhering pieces of paper to a support. "
        "Differences in colour, texture, edge, and overlap become part of the composition. This "
        "approach is associated with collage and papiers collés, which artists developed as major "
        "modern-art techniques in the early 20th century."
    ),
    "digital": (
        "Digital art is made or developed with electronic tools such as computers, drawing tablets, "
        "and creative software. Artists can emulate traditional materials or use editable layers, "
        "colour adjustments, and other software-based techniques. It grew alongside computer graphics "
        "and personal computing in the late 20th century and can be presented on screen or as a print."
    ),
    "chalk & crayon": (
        "Chalk and crayon drawings pair dry, powdery tonal shading with firmer, waxy or oil-based "
        "marks on paper. Combining both materials lets an artist contrast soft atmospheric transitions "
        "with crisp linear detail and richer surface texture. Artists have paired dry and greasy "
        "drawing sticks for centuries to expand tonal range within a single sheet."
    ),
    "chalk, conte & collage": (
        "This mixed-media approach combines dry chalk and firm Conté crayon drawing with adhered paper "
        "elements on a single support. Drawn marks establish tone, line, and shadow while cut or torn "
        "collage pieces introduce distinct edges, textures, and layered depth. It brings together "
        "classical drawing materials with 20th-century collage techniques."
    ),
    "collotype": (
        "Collotype is a fine-art photomechanical printing process that uses a light-sensitive gelatin "
        "plate to reproduce continuous-tone images without a visible halftone screen. Invented by "
        "Alphonse Poitevin in 1855, the hardened gelatin reticulation holds ink in subtle gradations "
        "of density. It became prized for faithful art reproductions and fine photography editions."
    ),
    "oil crayon & acrylic": (
        "Oil crayon and acrylic combine fast-drying water-based acrylic paint with rich, pigment-dense "
        "oil-and-wax drawing sticks. Artists typically lay down fluid washes or opaque acrylic layers "
        "first, then draw over the dry surface with oil crayon for bold line, texture, and resist "
        "effects. This pairing became widely used in modern and contemporary mixed-media painting."
    ),
    "photo-etching": (
        "Photo-etching transfers a photographic image onto a light-sensitive metal plate, which is "
        "then etched in acid and inked like a traditional intaglio print. Developed in the 19th "
        "century alongside early photography, it merges photographic detail with the velvety ink "
        "depth and plate mark of hand-pulled etching."
    ),
}

MEDIUM_ALIASES = {
    "acrylic": "acrylics",
    "acrylic paint": "acrylics",
    "watercolor": "watercolour",
    "chalk & conti": "chalk & conte",
    "chalk and conti": "chalk & conte",
    "chalk and conte": "chalk & conte",
    "chalk & conté": "chalk & conte",
    "chalkk and conte": "chalk & conte",
    "chalk & conte crayon": "chalk & conte",
    "chalk and conte crayon": "chalk & conte",
    "chalk and crayon": "chalk & crayon",
    "chalk conte and collage": "chalk, conte & collage",
    "copper plate etching": "etching",
    "screen print": "screenprint",
    "screen printing": "screenprint",
    "pasted papers": "pasted paper",
    "digital art": "digital",
    "digital painting": "digital",
    "digital print": "digital",
    "oil crayon and acrylic": "oil crayon & acrylic",
    "photo etching": "photo-etching",
    "phoyo etching": "photo-etching",
}

def read_multiline(prompt):
    print(f"{prompt} (enter END on its own line to finish):")
    lines = []
    while True:
        line = input()
        if line == "END":
            return "\n".join(lines).strip()
        lines.append(line)


def get_existing_notes(conn, img_path):
    row = conn.execute(
        "SELECT notes FROM artworks WHERE file_path = ? ORDER BY rowid DESC LIMIT 1",
        (os.path.abspath(img_path),),
    ).fetchone()
    return row[0] if row and row[0] else ""


def collect_notes(existing_notes):
    if not existing_notes:
        return read_multiline("Personal notes")

    print("\nPreviously saved personal notes:\n")
    print(existing_notes)
    while True:
        choice = input(
            "\n[K]eep, [R]eplace, or [A]ppend these personal notes? (default K): "
        ).strip().casefold() or "k"
        if choice == "k":
            return existing_notes
        if choice == "r":
            return read_multiline("Replacement personal notes")
        if choice == "a":
            addition = read_multiline("Additional personal notes")
            return f"{existing_notes.rstrip()}\n\n{addition.lstrip()}" if addition else existing_notes
        print("Please enter K, R, or A.")


def init_db(conn):
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'artworks'"
    ).fetchone() is None:
        raise sqlite3.OperationalError(
            "The database does not contain an artworks table. "
            "Initialize it with the companion app before building an exhibition."
        )

    conn.execute("""
        CREATE TABLE IF NOT EXISTS exhibitions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            notes TEXT,
            slug TEXT UNIQUE NOT NULL,
            enc_key TEXT NOT NULL,
            share_url TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    existing = {r[1] for r in conn.execute("PRAGMA table_info(artworks)")}
    for col, col_type in [("medium", "TEXT"), ("dimensions", "TEXT"), ("year", "TEXT"), ("exhibition_slug", "TEXT")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE artworks ADD COLUMN {col} {col_type}")
    conn.commit()

def img_to_data_uri(path):
    mime, _ = mimetypes.guess_type(path)
    mime = mime or "image/png"
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _json_for_template_literal(value):
    encoded = json.dumps(value).replace("<", "\\u003c")
    return encoded.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")


def build_wrapper(title, iv_b64, ct_b64):
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <style>
    body {{ margin:0; min-height:100vh; display:grid; place-items:center; background:#121413; color:#c7cfc9; font-family:system-ui,sans-serif; text-align:center; padding:24px; }}
  </style>
</head>
<body>
  <p id="msg">Unlocking exhibition...</p>
  <script>
    (async () => {{
      const msg = document.getElementById('msg');
      try {{
        const raw = location.hash.slice(1).trim();
        if (!raw) {{ msg.textContent = 'Please use your personal invitation link.'; return; }}
        const b64 = s => Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')), c => c.charCodeAt(0));
        const key = await crypto.subtle.importKey('raw', b64(raw), 'AES-GCM', false, ['decrypt']);
        const plain = await crypto.subtle.decrypt({{ name: 'AES-GCM', iv: b64('{iv_b64}') }}, key, b64('{ct_b64}'));
        const html = new TextDecoder().decode(plain);
        document.open(); document.write(html); document.close();
      }} catch (e) {{
        msg.textContent = 'Unable to unlock exhibition. Please check your link.';
      }}
    }})();
  </script>
</body>
</html>"""

def main():
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Artwork database not found: {DB_PATH}")

    missing_mediums.clear()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    ex_title = input("Exhibition title: ").strip() or "Private Exhibition"
    ex_notes = input("Exhibition intro / statement (optional): ").strip()
    slug = secrets.token_hex(6)
    now = datetime.now(timezone.utc).isoformat()

    exts = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
    found = sorted(
        os.path.join(r, f)
        for r, _, fs in os.walk(BASE_DIR / "src/images")
        for f in fs
        if os.path.splitext(f)[1].lower() in exts
    )

    items = []
    print(f"\nFound {len(found)} image(s) inside src/images/.")
    for img_path in found:
        print(f"\nImage: {img_path}")
        if input("  Include in this exhibition? (Y/n): ").strip().lower() == "n":
            continue

        default_title = os.path.splitext(os.path.basename(img_path))[0].replace("_", " ").replace("-", " ")
        title = input(f"  Artwork title [{default_title}]: ").strip() or default_title
        medium = input("  Medium (e.g. Oil on canvas): ").strip()
        dimensions = input("  Dimensions (e.g. 60 x 80 cm): ").strip()
        year = input("  Year: ").strip()
        notes = collect_notes(get_existing_notes(conn, img_path))

        raw_medium = medium.strip()
        normalized_medium = " ".join(raw_medium.casefold().split()).rstrip(".,;:")
        canonical_medium = MEDIUM_ALIASES.get(normalized_medium, normalized_medium)
        medium_guide = MEDIUM_GUIDES.get(canonical_medium)
        if medium_guide is None:
            if raw_medium:
                missing_mediums.add(raw_medium)
                medium_guide = DEFAULT_GUIDE
            else:
                medium_guide = ""

        items.append({
            "title": title,
            "medium": medium,
            "medium_guide": medium_guide,
            "dimensions": dimensions,
            "year": year,
            "notes": notes,
            "image": img_to_data_uri(img_path)
        })

        conn.execute("""
            INSERT INTO artworks (title, file_path, notes, created_at, medium, dimensions, year, exhibition_slug)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (title, os.path.abspath(img_path), notes, now, medium, dimensions, year, slug))

    if missing_mediums:
        log_filename = BASE_DIR / "missing_mediums.log"
        with open(log_filename, "w", encoding="utf-8") as log_file:
            log_file.write("Missing Medium Guides Log\n")
            log_file.write("=========================\n\n")
            for medium in sorted(missing_mediums):
                log_file.write(f"- {medium}\n")

        print("\n--- Build Warning ---")
        print(f"Found {len(missing_mediums)} missing medium(s). Saved to '{log_filename}'.")
    else:
        print("\n--- Build Complete: All mediums successfully matched! ---")
    
    
    if not items:
        print("No artworks added. Exiting.")
        conn.close()
        return

    with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
        html = f.read()

    html = (html
        .replace("{{EXHIBITION_TITLE}}", escape(ex_title))
        .replace("{{EXHIBITION_NOTES}}", escape(ex_notes))
        .replace("{{ARTWORKS_JSON}}", _json_for_template_literal(items)))

    key = AESGCM.generate_key(bit_length=256)
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, html.encode("utf-8"), None)

    key_b64 = base64.urlsafe_b64encode(key).decode("ascii").rstrip("=")
    iv_b64 = base64.urlsafe_b64encode(iv).decode("ascii")
    ct_b64 = base64.urlsafe_b64encode(ct).decode("ascii")

    out_path = OUT_DIR / f"{slug}.html"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(build_wrapper(ex_title, iv_b64, ct_b64))

    share_url = f"{BASE_SHARE_URL.rstrip('/')}/exhibitions/{slug}.html#{key_b64}"
    conn.execute("""
        INSERT INTO exhibitions (title, notes, slug, enc_key, share_url, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (ex_title, ex_notes, slug, key_b64, share_url, now))
    conn.commit()
    conn.close()

    print(f"\nSaved encrypted exhibition: {out_path}")
    print(f"Shareable one-click link:\n{share_url}\n")

if __name__ == "__main__":
    main()
