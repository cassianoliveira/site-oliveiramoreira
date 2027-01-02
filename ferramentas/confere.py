#!/usr/bin/env python3
"""Confere as páginas do site. Uso: python3 ferramentas/confere.py"""
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

RAIZ = Path(__file__).resolve().parent.parent
SITE = "https://oliveiramoreira.com.br"
WHATSAPP = "5585991360712"
PROIBIDOS = ["—", "Estudo de Viabilidade"]


class Pagina(HTMLParser):
    def __init__(self, texto):
        super().__init__()
        self.titulos = self.h1 = 0
        self.descricao = self.canonica = ""
        self.ids, self.links, self.dados = [], [], []
        self.sem_alt = 0
        self._json = False
        self.feed(texto)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.titulos += tag == "title"
        self.h1 += tag == "h1"
        if a.get("id"):
            self.ids.append(a["id"])
        if tag == "meta" and a.get("name") == "description":
            self.descricao = a.get("content") or ""
        if tag == "link" and a.get("rel") == "canonical":
            self.canonica = a.get("href") or ""
        elif tag != "link" or a.get("rel") == "stylesheet":
            self.links += [a[k] for k in ("href", "src") if a.get(k)]
        if tag == "img" and "alt" not in a:
            self.sem_alt += 1
        if tag == "script" and a.get("type") == "application/ld+json":
            self._json = True
            self.dados.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._json = False

    def handle_data(self, data):
        if self._json:
            self.dados[-1] += data


def confere(raiz):
    erros = []
    arquivos = sorted(p for p in raiz.rglob("*.html") if ".git" not in p.parts)
    textos = {p: p.read_text(encoding="utf-8") for p in arquivos}
    paginas = {p: Pagina(t) for p, t in textos.items()}
    enderecos = set()

    for p, pg in paginas.items():
        nome = p.relative_to(raiz).as_posix()
        erro = lambda m: erros.append(f"{nome}: {m}")
        endereco = f"{SITE}/{nome.removesuffix('index.html')}"
        if nome != "404.html":
            enderecos.add(endereco)
            if pg.canonica != endereco:
                erro(f"canonical deveria ser {endereco}")
        if pg.titulos != 1 or pg.h1 != 1:
            erro(f"precisa de um title e um h1 (tem {pg.titulos} e {pg.h1})")
        if not pg.descricao:
            erro("sem meta description")
        if pg.sem_alt:
            erro(f"{pg.sem_alt} imagem sem alt")
        for i in {i for i in pg.ids if pg.ids.count(i) > 1}:
            erro(f"id repetido: {i}")
        for bloco in pg.dados:
            try:
                json.loads(bloco)
            except ValueError as e:
                erro(f"JSON-LD inválido: {e}")
        for link in pg.links:
            u = urlsplit(link)
            if u.netloc and f"{u.scheme}://{u.netloc}" != SITE or u.scheme in ("mailto", "tel", "data"):
                continue
            caminho = unquote(u.path)
            alvo = p if not caminho else (raiz / caminho.lstrip("/") if caminho[0] == "/" or u.netloc else p.parent / caminho)
            if alvo.is_dir():
                alvo = alvo / "index.html"
            alvo = alvo.resolve()
            if not alvo.is_file():
                erro(f"link quebrado: {link}")
            elif u.fragment and alvo in paginas and u.fragment not in paginas[alvo].ids:
                erro(f"âncora não existe: {link}")
        for numero in set(re.findall(r"wa\.me/(\d+)", textos[p])) - {WHATSAPP}:
            erro(f"WhatsApp diferente do oficial: {numero}")

    textos[raiz / "llms.txt"] = (raiz / "llms.txt").read_text(encoding="utf-8")
    for p, t in textos.items():
        for termo in PROIBIDOS:
            if termo.lower() in t.lower():
                erros.append(f"{p.relative_to(raiz)}: não use {termo!r}")

    mapa = set(re.findall(r"<loc>(.*?)</loc>", (raiz / "sitemap.xml").read_text(encoding="utf-8")))
    for e in sorted(mapa ^ enderecos):
        erros.append(f"sitemap.xml: {e} " + ("não existe no site" if e in mapa else "está faltando"))
    if (raiz / "CNAME").read_text().strip() != SITE.removeprefix("https://"):
        erros.append("CNAME: domínio alterado")
    return len(arquivos), erros


if __name__ == "__main__":
    total, erros = confere(RAIZ)
    print("\n".join(erros) if erros else f"OK: {total} páginas conferidas")
    sys.exit(bool(erros))
