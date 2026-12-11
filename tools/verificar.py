#!/usr/bin/env python3
"""Verificador mínimo del complementario público.

Controla: cada enlace relativo de los .md resuelve (en línea, con <…> y de referencia); no hay
patrones de credencial; no hay IPv4
fuera de los rangos de documentación (RFC 5737: 192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24)
ni de loopback o sin especificar (127.0.0.0/8, 0.0.0.0), que no identifican infraestructura;
los .json son válidos. Un archivo que no es UTF-8 se lee con reemplazo para buscar credenciales e
IPv4 (sólo se saltean el JSON y los enlaces); un archivo con bytes nulos es binario y no se lee.
Se informa la clase, nunca el valor.
Uso: python3 tools/verificar.py [raíz]   |   python3 tools/verificar.py --autotest
Sólo biblioteca estándar.
"""
import ipaddress
import json
import pathlib
import re
import sys
import tempfile
import urllib.parse

ENLACE = re.compile(r"\]\(\s*(?:<([^>\n]+)>|([^)\s<]+))(?:\s+\"[^\"]*\")?\s*\)")
REFERENCIA = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?([^\s>]+)>?")
CREDENCIAL = re.compile(
    r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gh[ousr]_[A-Za-z0-9]{20,}"
    r"|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
IPV4 = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?!\.?\d)")
EJEMPLO = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]


def ip_prohibida(texto):
    try:
        ip = ipaddress.ip_address(texto)
    except ValueError:
        return False
    return not (ip.is_loopback or ip.is_unspecified or any(ip in red for red in EJEMPLO))


def verificar(raiz):
    raiz = pathlib.Path(raiz).resolve()
    errores = []
    for f in sorted(raiz.rglob("*")):
        rel = f.relative_to(raiz)
        if ".git" in rel.parts or not f.is_file():
            continue
        try:
            datos = f.read_bytes()
        except OSError as e:
            errores.append(f"{rel}: no se pudo leer ({type(e).__name__})")
            continue
        if b"\0" in datos:
            continue
        try:
            texto, utf8 = datos.decode("utf-8"), True
        except UnicodeDecodeError:
            texto, utf8 = datos.decode("utf-8", errors="replace"), False
        sufijo = f.suffix.lower()
        if sufijo == ".json" and utf8:
            try:
                json.loads(texto)
            except ValueError as e:
                errores.append(f"{rel}: JSON inválido ({e})")
        en_bloque = False
        for i, linea in enumerate(texto.splitlines(), 1):
            if CREDENCIAL.search(linea):
                errores.append(f"{rel}:{i}: patrón de credencial")
            for ip in IPV4.findall(linea):
                if ip_prohibida(ip):
                    errores.append(f"{rel}:{i}: IPv4 fuera de los rangos de ejemplo")
            if sufijo not in (".md", ".markdown") or not utf8:
                continue
            if linea.lstrip().startswith("```"):
                en_bloque = not en_bloque
            if en_bloque:
                continue
            sin_codigo = re.sub(r"`[^`]*`", "", linea)
            destinos = [x or y for x, y in ENLACE.findall(sin_codigo)] + REFERENCIA.findall(sin_codigo)
            for destino in destinos:
                if re.match(r"^[a-z][a-z0-9+.-]*:", destino, re.I) or destino.startswith("#"):
                    continue
                ruta = urllib.parse.unquote(destino.split("#")[0].split("?")[0])
                base = raiz if ruta.startswith("/") else f.parent
                if ruta and not (base / ruta.lstrip("/")).exists():
                    errores.append(f"{rel}:{i}: enlace roto ({destino})")
    return errores


def autotest():
    with tempfile.TemporaryDirectory() as d:
        raiz = pathlib.Path(d)
        (raiz / "a.md").write_text("[b](b.md) [web](https://x.org) [ancla](#t) `[c](no.md)` [e](<b c.md>)\n"
                                   "IP 192.0.2.7. Versión 1.2.3.4.5\n[r]: ./b.md\n", encoding="utf-8")
        (raiz / "b.md").write_text("ok\n", encoding="utf-8")
        (raiz / "b c.md").write_text("ok\n", encoding="utf-8")
        (raiz / "bin.dat").write_bytes(b"\0" + b"10.9" + b".8.7")
        (raiz / "d.json").write_text('{"a": 1}', encoding="utf-8")
        assert verificar(raiz) == [], verificar(raiz)
        (raiz / "a.md").write_text("[roto](falta.md) [r2](<falta 2.md>)\n[ref]: ./falta3.md\nEl host es " + "10.1" + ".2.3"
                                   + ".\nclave " + "github_pat_" + "B" * 30 + "\n", encoding="utf-8")
        (raiz / "d.json").write_text('{"a": ', encoding="utf-8")
        (raiz / "e.txt").write_bytes(("ñ clave " + "ghp_" + "C" * 36 + " ip=" + "10.4" + ".5.6.\n").encode("latin-1"))
        (raiz / "f.MD").write_text("[roto](falta4.md)\n", encoding="utf-8")
        errores = verificar(raiz)
        for esperado in ("a.md:1: enlace roto (falta.md)", "a.md:1: enlace roto (falta 2.md)", "a.md:2: enlace roto",
                         "a.md:3: IPv4", "a.md:4: patrón de credencial", "d.json: JSON inválido",
                         "e.txt:1: patrón de credencial", "e.txt:1: IPv4", "f.MD:1: enlace roto"):
            assert any(e.startswith(esperado) for e in errores), (esperado, errores)
        assert not any("10.1" in e or "10.4" in e for e in errores), errores
        print(f"autotest: el caso malo falla como debe ({len(errores)} errores):")
        print("\n".join("  " + e for e in errores))
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--autotest"]:
        sys.exit(autotest())
    errores = verificar(sys.argv[1] if len(sys.argv) > 1 else ".")
    print("\n".join(errores) if errores else "verificar: sin errores")
    sys.exit(1 if errores else 0)
