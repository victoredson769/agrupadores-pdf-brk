"""Envia os PDFs de saida/AAAA-MM-DD/agrupador_N/ para o site (Conferencia 3 Etapas).

Uso:
  python enviar_para_site.py --simular                 # so analisa a pasta de hoje, nao envia nada
  python enviar_para_site.py --dia 2026-11-18          # envia um dia
  python enviar_para_site.py --todos                   # envia todos os dias de saida/
  python enviar_para_site.py --dia 2026-11-18 --agrupador 8732

Variaveis de ambiente (nada de senha no codigo):
  AGRUPADORES_UPLOAD_TOKEN  token cadastrado no Lovable (obrigatorio para enviar)
  AGRUPADORES_UPLOAD_URL    endereco do endpoint (padrao: preview do Lovable)

So sobem os 3 PDFs. A pasta .perfil/ nunca e lida. Reenviar e seguro: o site responde "ja_existe".
"""
import argparse
import datetime
import os
import re
import sys
import uuid
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent / "saida"
URL_PADRAO = ("https://project--a5ec5a85-ca4a-4629-bc47-b5776747cf97-dev.lovable.app"
              "/api/public/agrupadores/upload")
TIPOS = ("mapa_impressao", "mapa_fabricacao", "pedido_producao_v2")
# Nomes alternativos que ja apareceram na pasta (ex.: baixado manualmente).
ALIAS = {"pedido de producao ver 2": "pedido_producao_v2"}


def _norm(txt):
    import unicodedata
    s = unicodedata.normalize("NFD", txt)
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def achar_pdfs(pasta):
    """Devolve {tipo: Path} dos PDFs reconhecidos dentro da pasta do agrupador."""
    achados = {}
    for f in pasta.glob("*.pdf"):
        base = _norm(f.stem)
        tipo = base if base in TIPOS else ALIAS.get(base)
        if tipo and f.stat().st_size > 0:
            achados[tipo] = f
    return achados


def enviar(url, token, dia, agrupador, tipo, caminho):
    limite = uuid.uuid4().hex
    corpo = bytearray()

    def campo(nome, valor):
        corpo.extend(f'--{limite}\r\nContent-Disposition: form-data; name="{nome}"\r\n\r\n{valor}\r\n'.encode())

    campo("dia", dia)
    campo("agrupador", agrupador)
    campo("tipo", tipo)
    corpo.extend(f'--{limite}\r\nContent-Disposition: form-data; name="arquivo"; '
                 f'filename="{tipo}.pdf"\r\nContent-Type: application/pdf\r\n\r\n'.encode())
    corpo.extend(caminho.read_bytes())
    corpo.extend(f"\r\n--{limite}--\r\n".encode())
    req = urllib.request.Request(url, data=bytes(corpo), method="POST", headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": f"multipart/form-data; boundary={limite}",
    })
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dia", help="AAAA-MM-DD (padrao: hoje)")
    ap.add_argument("--todos", action="store_true", help="todos os dias de saida/")
    ap.add_argument("--agrupador", help="so este numero")
    ap.add_argument("--simular", action="store_true", help="so analisa, nao envia")
    a = ap.parse_args()

    if a.todos:
        dias = sorted(p.name for p in RAIZ.iterdir() if p.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name))
    else:
        dias = [a.dia or datetime.date.today().isoformat()]

    url = os.environ.get("AGRUPADORES_UPLOAD_URL", URL_PADRAO)
    token = os.environ.get("AGRUPADORES_UPLOAD_TOKEN", "")
    if not a.simular and not token:
        sys.exit("Defina AGRUPADORES_UPLOAD_TOKEN (ou use --simular).")

    total = {"enviados": 0, "ja_existe": 0, "falhas": 0, "incompletos": 0}
    for dia in dias:
        pasta_dia = RAIZ / dia
        if not pasta_dia.is_dir():
            print(f"[{dia}] pasta nao existe")
            continue
        for pasta in sorted(pasta_dia.glob("agrupador_*")):
            num = pasta.name.split("_", 1)[1]
            if not num.isdigit() or (a.agrupador and num != a.agrupador):
                continue
            pdfs = achar_pdfs(pasta)
            faltam = [t for t in TIPOS if t not in pdfs]
            if faltam:
                total["incompletos"] += 1
                print(f"[{dia}] {num}: INCOMPLETO, falta {', '.join(faltam)}")
            if a.simular:
                if not faltam:
                    print(f"[{dia}] {num}: completo (3 PDFs)")
                continue
            for tipo, caminho in pdfs.items():
                status, resp = enviar(url, token, dia, num, tipo, caminho)
                if status in (200, 201):
                    chave = "ja_existe" if "ja_existe" in resp else "enviados"
                    total[chave] += 1
                    print(f"[{dia}] {num} {tipo}: {status} {resp[:80]}")
                else:
                    total["falhas"] += 1
                    print(f"[{dia}] {num} {tipo}: ERRO {status} {resp[:200]}")
    print("Resumo:", total)
    if total["falhas"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
