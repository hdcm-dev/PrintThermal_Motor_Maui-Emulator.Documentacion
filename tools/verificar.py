#!/usr/bin/env python3
"""Verificador mínimo del complementario público.

Controla: cada enlace relativo de los .md resuelve dentro del repositorio (en línea, con <…>, con
título y de referencia; no las notas al pie ni lo que está en bloques de código); no hay patrones
de credencial; no hay IPv4 fuera de los rangos de documentación (RFC 5737: 192.0.2.0/24,
198.51.100.0/24, 203.0.113.0/24), de loopback, sin especificar, reservadas o multicast, que no
identifican infraestructura (tampoco cuenta una versión de cuatro partes precedida de «Version» o «v»);
los .json son válidos y UTF-8.
Lectura: un archivo que no es UTF-8 se lee con reemplazo; uno con BOM UTF-16 se decodifica; en un
binario (bytes nulos) sólo se buscan credenciales; un .md, .markdown, .json, .yml, .yaml o .txt con
bytes nulos y sin BOM UTF-16 es un error.
Se informa la clase, nunca el valor: un destino de enlace con credencial o IPv4 se omite.
Uso: python3 tools/verificar.py [raíz]   |   python3 tools/verificar.py --autotest
Sólo biblioteca estándar.
"""
import codecs
import ipaddress
import json
import pathlib
import re
import sys
import tempfile
import urllib.parse

ENLACE = re.compile(r"\]\(\s*(?:<([^>\n]+)>|((?:[^()\s<]|\([^()\s]*\))+))"
                    r"(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^()]*\)))?\s*\)")
REFERENCIA = re.compile(r"^\s{0,3}\[(?!\^)[^\]]+\]:\s*(?:<([^>\n]+)>|(\S+))")
CREDENCIAL = re.compile(
    r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gh[ousr]_[A-Za-z0-9]{20,}"
    r"|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
IPV4 = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?!\.?\d)")
VERSION = re.compile(r"(?:(?<![^\W_])(?i:versi[oó]n)|(?<=[a-z0-9_])Version)[\s\\\"'=:(<>]{0,4}$|\b[vV]$")
VALLA = re.compile(r"^ {0,3}(`{3,}|~{3,})")
VALLA_LISTA = re.compile(r"^\s*(`{3,}|~{3,})")
LISTA = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
EJEMPLO = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]
TEXTO = (".md", ".markdown", ".json", ".yml", ".yaml", ".txt")


def ip_prohibida(texto):
    try:
        ip = ipaddress.ip_address(texto)
    except ValueError:
        return False
    return not (ip.is_loopback or ip.is_unspecified or ip.is_reserved or ip.is_multicast
                or any(ip in red for red in EJEMPLO))


def ips_prohibidas(linea):
    return [m.group(1) for m in IPV4.finditer(linea)
            if ip_prohibida(m.group(1)) and not VERSION.search(linea[:m.start()])]


def visible(destino):
    return "destino omitido" if CREDENCIAL.search(destino) or ips_prohibidas(destino) else destino


def leer(datos):
    """Devuelve (texto, utf8, binario)."""
    if datos[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        return datos.decode("utf-16", errors="replace"), False, False
    if b"\0" in datos:
        return datos.decode("latin-1"), False, True
    try:
        return datos.decode("utf-8"), True, False
    except UnicodeDecodeError:
        return datos.decode("utf-8", errors="replace"), False, False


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
        texto, utf8, binario = leer(datos)
        sufijo = f.suffix.lower()
        if binario:
            if sufijo in TEXTO:
                errores.append(f"{rel}: bytes nulos en un archivo de texto (sin BOM UTF-16)")
            if CREDENCIAL.search(texto):
                errores.append(f"{rel}: patrón de credencial (binario)")
            continue
        if sufijo == ".json":
            if not utf8:
                errores.append(f"{rel}: el JSON no es UTF-8")
            else:
                try:
                    json.loads(texto)
                except ValueError as e:
                    errores.append(f"{rel}: JSON inválido (línea {e.lineno}, columna {e.colno})")
        valla, anterior_en_blanco, en_codigo, en_lista = "", True, False, False
        for i, linea in enumerate(texto.splitlines(), 1):
            if CREDENCIAL.search(linea):
                errores.append(f"{rel}:{i}: patrón de credencial")
            if ips_prohibidas(linea):
                errores.append(f"{rel}:{i}: IPv4 fuera de los rangos de ejemplo")
            if sufijo not in (".md", ".markdown"):
                continue
            m = (VALLA_LISTA if en_lista else VALLA).match(linea)
            if valla:
                if m and m.group(1)[0] == valla[0] and len(m.group(1)) >= len(valla) and not linea[m.end():].strip():
                    valla = ""
                continue
            if m:
                valla = m.group(1)
                continue
            en_blanco = not linea.strip()
            sangria = len(linea.expandtabs(4)) - len(linea.expandtabs(4).lstrip())
            if en_blanco:
                anterior_en_blanco = True
                continue
            if sangria >= 4 and not en_lista and (anterior_en_blanco or en_codigo):
                en_codigo, anterior_en_blanco = True, False
                continue
            en_codigo = False
            if sangria < 4:
                en_lista = bool(LISTA.match(linea)) or (en_lista and not anterior_en_blanco)
            anterior_en_blanco = False
            sin_codigo = re.sub(r"`[^`]*`", "", linea)
            destinos = [x or y for x, y in ENLACE.findall(sin_codigo)]
            destinos += [x or y for x, y in REFERENCIA.findall(sin_codigo)]
            for destino in destinos:
                if re.match(r"^[a-z][a-z0-9+.-]*:", destino, re.I) or destino.startswith("#"):
                    continue
                ruta = urllib.parse.unquote(destino.split("#")[0].split("?")[0])
                if not ruta:
                    continue
                base = raiz if ruta.startswith("/") else f.parent
                try:
                    destino_abs = (base / ruta.lstrip("/")).resolve()
                    fuera, existe = not destino_abs.is_relative_to(raiz), destino_abs.exists()
                except (ValueError, OSError):
                    fuera, existe = False, False
                if fuera:
                    errores.append(f"{rel}:{i}: enlace fuera del repositorio ({visible(destino)})")
                elif not existe:
                    errores.append(f"{rel}:{i}: enlace roto ({visible(destino)})")
    return errores


def autotest():
    tok = "ghp_" + "C" * 36
    with tempfile.TemporaryDirectory() as d:
        raiz = pathlib.Path(d) / "repo"
        raiz.mkdir()
        (pathlib.Path(d) / "fuera.md").write_text("existe fuera del repositorio\n", encoding="utf-8")
        (raiz / "a.md").write_text(
            "[b](b.md) [web](https://x.org) [ancla](#t) `[c](no.md)` [e](<b c.md>) [p](u(1).md) [t](b.md 'titulo')\n"
            "IP 192.0.2.7. Versión 1.2.3.4.5 AssemblyVersion(\"1.0.0.0\") Version 2.1.0.3 v3.0.0.1 máscara 255.255.255.0\n"
            "[r]: ./b.md\n[r2]: <b c.md>\n[^1]: Una nota al pie.\n"
            "~~~\n[z](no2.md)\n~~~\n\n    [z](no3.md)\n\n- lista\n\n    [b](b.md) sigue en la lista\n",
            encoding="utf-8")
        for nombre in ("b.md", "b c.md", "u(1).md"):
            (raiz / nombre).write_text("ok\n", encoding="utf-8")
        (raiz / "bin.dat").write_bytes(b"\0" + b"10.9" + b".8.7")
        (raiz / "d.json").write_text('{"a": 1}', encoding="utf-8")
        (raiz / "m.md").write_text(
            "mDNS " + "224.0" + ".0.251, la versión 8.0.12.0 y FileVersion 1.0.0.0\n\n"
            "1. Paso:\n\n    ```js\n    handlers[k](ev)\n    ```\n", encoding="utf-8")
        assert verificar(raiz) == [], verificar(raiz)
        (raiz / "a.md").write_text(
            "[roto](falta.md) [r2](<falta 2.md>)\n[ref]: ./falta3.md\nEl host es " + "10.1" + ".2.3"
            + ".\nclave " + "github_pat_" + "B" * 30 + "\n[t](falta5.md 'titulo') [i](//" + "10.7" + ".2.3/a) [k](" + tok + ")\n"
            "[y](/../fuera.md) [w](../fuera.md)\n", encoding="utf-8")
        (raiz / "d.json").write_text('{"a": ', encoding="utf-8")
        (raiz / "e.txt").write_bytes(("ñ clave " + tok + " ip=" + "10.4" + ".5.6.\n").encode("latin-1"))
        (raiz / "f.MD").write_text("[roto](falta4.md)\n", encoding="utf-8")
        (raiz / "g.txt").write_bytes(("clave " + tok + " ip " + "10.8" + ".1.1\n").encode("utf-16"))
        (raiz / "h.md").write_bytes(b"texto\0con nulo\n")
        (raiz / "i.json").write_bytes('{"a": "ñ"}'.encode("latin-1"))
        (raiz / "j.md").write_bytes("ñ [roto](falta6.md)\n".encode("latin-1"))
        (raiz / "k.bin").write_bytes(b"\0" + tok.encode())
        (raiz / "l.md").write_text(
            "[t](faltaT.md (titulo))\n```\nx\n```\n[r](faltaV.md)\n\n    codigo\n\ntexto\n"
            "    [r](faltaC.md) sigue el párrafo\n\n- lista\n\n    [r](faltaL.md) sigue en la lista\n"
            "servidor subversion " + "10.3" + ".2.1\n", encoding="utf-8")
        (raiz / "n.md").write_text("[x](a%00b.md)\n", encoding="utf-8")
        (raiz / "o.txt").write_bytes(b"texto\0con nulo\n")
        errores = verificar(raiz)
        for esperado in ("a.md:1: enlace roto (falta.md)", "a.md:1: enlace roto (falta 2.md)", "a.md:2: enlace roto",
                         "a.md:3: IPv4", "a.md:4: patrón de credencial", "a.md:5: enlace roto (falta5.md)",
                         "a.md:5: enlace roto (destino omitido)", "a.md:5: patrón de credencial", "a.md:5: IPv4",
                         "a.md:6: enlace fuera del repositorio (/../fuera.md)",
                         "a.md:6: enlace fuera del repositorio (../fuera.md)", "d.json: JSON inválido",
                         "e.txt:1: patrón de credencial", "e.txt:1: IPv4", "f.MD:1: enlace roto",
                         "g.txt:1: patrón de credencial", "g.txt:1: IPv4", "h.md: bytes nulos",
                         "i.json: el JSON no es UTF-8", "j.md:1: enlace roto (falta6.md)", "k.bin: patrón de credencial",
                         "l.md:1: enlace roto (faltaT.md)", "l.md:5: enlace roto (faltaV.md)",
                         "l.md:10: enlace roto (faltaC.md)", "l.md:14: enlace roto (faltaL.md)", "l.md:15: IPv4",
                         "n.md:1: enlace roto", "o.txt: bytes nulos"):
            assert any(e.startswith(esperado) for e in errores), (esperado, errores)
        assert sum(e.startswith("a.md:5: enlace roto (destino omitido)") for e in errores) == 2, errores
        assert not any(x in e for e in errores for x in ("10.", "ghp_", "github_pat_")), errores
        print(f"autotest: el caso malo falla como debe ({len(errores)} errores):")
        print("\n".join("  " + e for e in errores))
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--autotest"]:
        sys.exit(autotest())
    errores = verificar(sys.argv[1] if len(sys.argv) > 1 else ".")
    print("\n".join(errores) if errores else "verificar: sin errores")
    sys.exit(1 if errores else 0)
