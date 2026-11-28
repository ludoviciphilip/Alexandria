#!/usr/bin/env python3
"""Gera o site estático da Alexandria em _site/.

Varre as pastas de autores na raiz do repositório, agrupa os arquivos de cada
livro (EPUB, PDF, DOCX), extrai a capa (do EPUB ou, na falta dele, da 1ª página
do PDF; ou de site/capas/<id>.jpg, se existir), conta as páginas do PDF e mescla tudo com os dados editoriais de
site/livros.json. Livros novos aparecem sozinhos; livros.json só refina.

Uso:  python site/gerar.py            (gera _site/)
      python site/gerar.py --servir   (gera e serve em http://localhost:8000)
"""
from __future__ import annotations

import io
import json
import re
import shutil
import sys
import unicodedata
import zipfile
from pathlib import Path
from posixpath import dirname, join, normpath
from urllib.parse import quote

import pymupdf
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
SITE = RAIZ / "site"
SAIDA = RAIZ / "_site"
FORMATOS = {".epub": "EPUB", ".pdf": "PDF", ".docx": "DOCX"}
ORDEM_FORMATOS = ["EPUB", "PDF", "DOCX"]
IGNORAR = {"site", "_site", ".git", ".github"}
LARGURA_CAPA = 520


def slug(txt: str) -> str:
    t = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def chave_livro(stem: str) -> str:
    """Nome-base que une as versões de um mesmo livro (ignora sufixos como _final)."""
    s = re.sub(r"[_ ](final|revisado|v\d+)$", "", stem, flags=re.I)
    return s.strip()


# ---------------------------------------------------------------- EPUB
def ler_epub(caminho: Path) -> tuple[dict, bytes | None]:
    meta: dict = {}
    capa = None
    with zipfile.ZipFile(caminho) as z:
        cont = z.read("META-INF/container.xml").decode("utf-8", "replace")
        opf_path = re.search(r'full-path="([^"]+)"', cont).group(1)
        opf = z.read(opf_path).decode("utf-8", "replace")
        base = dirname(opf_path)

        def tag(nome):
            m = re.search(rf"<dc:{nome}[^>]*>(.*?)</dc:{nome}>", opf, re.S)
            return re.sub(r"\s+", " ", m.group(1)).strip() if m else None

        meta = {k: tag(k) for k in ("title", "creator", "description", "language", "publisher")}

        itens = {}
        for m in re.finditer(r"<item\b[^>]*>", opf):
            el = m.group(0)
            at = dict(re.findall(r'([\w:-]+)="([^"]*)"', el))
            if "id" in at and "href" in at:
                itens[at["id"]] = at
        href = None
        for at in itens.values():  # EPUB 3
            if "cover-image" in at.get("properties", ""):
                href = at["href"]
        if not href:  # EPUB 2
            m = re.search(r'<meta[^>]*name="cover"[^>]*content="([^"]+)"', opf) or re.search(
                r'<meta[^>]*content="([^"]+)"[^>]*name="cover"', opf)
            if m and m.group(1) in itens:
                href = itens[m.group(1)]["href"]
        if not href:  # qualquer imagem com "cover"/"capa" no nome
            for at in itens.values():
                if at.get("media-type", "").startswith("image/") and re.search(r"cover|capa", at["href"], re.I):
                    href = at["href"]
                    break
        if href:
            try:
                capa = z.read(normpath(join(base, href)))
            except KeyError:
                capa = None
    return meta, capa


# ---------------------------------------------------------------- PDF
def ler_pdf(caminho: Path, renderizar_capa: bool) -> tuple[int, bytes | None]:
    with pymupdf.open(caminho) as doc:
        paginas = doc.page_count
        capa = None
        if renderizar_capa and paginas:
            pg = doc[0]
            zoom = (LARGURA_CAPA * 1.5) / pg.rect.width
            capa = pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
    return paginas, capa


def salvar_capa(dados: bytes, destino: Path) -> tuple[int, int]:
    img = Image.open(io.BytesIO(dados)).convert("RGB")
    if img.width > LARGURA_CAPA:
        img = img.resize((LARGURA_CAPA, round(img.height * LARGURA_CAPA / img.width)), Image.LANCZOS)
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "JPEG", quality=84, optimize=True, progressive=True)
    return img.width, img.height


def tamanho_legivel(n: int) -> str:
    return f"{n / 1_048_576:.1f} MB".replace(".", ",") if n >= 1_048_576 else f"{round(n / 1024)} KB"


def limpar_titulo(t: str | None, autor: str) -> str | None:
    if not t:
        return None
    t = re.sub(r"\s+[—–-]\s+" + re.escape(autor) + r".*$", "", t)
    return re.sub(r"\s*\((tradução|traducao)\)\s*$", "", t).strip()


# ---------------------------------------------------------------- principal
def gerar() -> list[dict]:
    editorial = json.loads((SITE / "livros.json").read_text("utf-8"))
    if SAIDA.exists():
        shutil.rmtree(SAIDA)
    (SAIDA / "capas").mkdir(parents=True)

    # Agrupa por livro: mesmo nome-base, ou o mesmo "id" declarado em livros.json
    # (para unir arquivos de nomes diferentes).
    grupos: dict[str, dict] = {}
    usados = set()
    for pasta in sorted(p for p in RAIZ.iterdir() if p.is_dir() and p.name not in IGNORAR and not p.name.startswith(".")):
        for arq in sorted(pasta.iterdir()):
            if arq.suffix.lower() not in FORMATOS:
                continue
            chave = chave_livro(arq.stem)
            id_ed = f"{pasta.name}/{chave}"
            usados.add(id_ed)
            ed = editorial.get(id_ed, {})
            ident = ed.get("id") or slug(chave)
            g = grupos.setdefault(ident, {"pasta": pasta.name, "chave": chave, "ed": {}, "arquivos": []})
            g["ed"].update(ed)
            g["arquivos"].append(arq)

    livros = []
    for ident, g in grupos.items():
        pasta, chave, ed, arquivos = g["pasta"], g["chave"], g["ed"], g["arquivos"]
        if ed.get("oculto"):
            continue

        meta_epub, capa = {}, None
        epub = next((a for a in arquivos if a.suffix.lower() == ".epub"), None)
        if epub:
            meta_epub, capa = ler_epub(epub)
        paginas = None
        pdf = next((a for a in arquivos if a.suffix.lower() == ".pdf"), None)
        if pdf:
            paginas, capa_pdf = ler_pdf(pdf, renderizar_capa=capa is None)
            capa = capa or capa_pdf

        autor = ed.get("autor") or pasta
        downloads = []
        for arq in arquivos:
            fmt = FORMATOS[arq.suffix.lower()]
            destino = SAIDA / "acervo" / pasta / arq.name
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(arq, destino)
            downloads.append({
                "formato": fmt,
                "arquivo": arq.name,
                "url": "acervo/" + quote(pasta) + "/" + quote(arq.name),
                "bytes": arq.stat().st_size,
                "tamanho": tamanho_legivel(arq.stat().st_size),
            })
        downloads.sort(key=lambda d: ORDEM_FORMATOS.index(d["formato"]))

        # Capa manual em site/capas/<id>.jpg|png|webp tem prioridade sobre a extraída.
        manual = next((p for p in (SITE / "capas").glob(f"{ident}.*")), None) if (SITE / "capas").is_dir() else None
        if manual:
            capa = manual.read_bytes()
        capa_url, proporcao = None, None
        if capa:
            w, h = salvar_capa(capa, SAIDA / "capas" / f"{ident}.jpg")
            capa_url, proporcao = f"capas/{ident}.jpg", round(w / h, 4)

        livros.append({
            "id": ident,
            "titulo": ed.get("titulo") or limpar_titulo(meta_epub.get("title"), autor) or chave,
            "subtitulo": ed.get("subtitulo"),
            "autor": autor,
            "original": ed.get("original"),
            "ano": ed.get("ano"),
            "idioma_original": ed.get("idioma_original"),
            "edicao": ed.get("edicao"),
            "descricao": ed.get("descricao") or meta_epub.get("description"),
            "temas": ed.get("temas", []),
            "serie": ed.get("serie"),
            "paginas": paginas,
            "capa": capa_url,
            "proporcao": proporcao,
            "downloads": downloads,
            "repo": f"https://github.com/ludoviciphilip/Alexandria/tree/main/{quote(pasta)}",
        })

    for sobra in sorted(set(editorial) - usados):
        if not sobra.startswith("_"):
            print(f"aviso: '{sobra}' em livros.json não corresponde a nenhum arquivo", file=sys.stderr)

    livros.sort(key=lambda l: (sobrenome(l["autor"]), l.get("ano") or 9999, l["titulo"]))
    for nome in ("index.html", "estilo.css", "app.js", "favicon.svg"):
        shutil.copy2(SITE / nome, SAIDA / nome)
    (SAIDA / ".nojekyll").touch()
    (SAIDA / "catalogo.json").write_text(json.dumps({"autores": editorial.get("_autores", {}), "livros": livros}, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(livros)} livros, {sum(len(l['downloads']) for l in livros)} arquivos → {SAIDA}")
    return livros


def sobrenome(autor: str) -> str:
    partes = autor.replace(".", " ").split()
    return slug(partes[-1] if partes else autor)


if __name__ == "__main__":
    gerar()
    if "--servir" in sys.argv:
        import functools
        import http.server
        h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SAIDA))
        print("http://localhost:8000")
        http.server.ThreadingHTTPServer(("", 8000), h).serve_forever()
